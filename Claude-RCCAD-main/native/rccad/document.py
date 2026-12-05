"""Immutable model revisions, atomic project files and undo/redo."""
from __future__ import annotations
from dataclasses import dataclass, field, replace
import json
import os
from pathlib import Path
import re
import tempfile
import uuid
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
import cadquery as cq
import numpy as np
from .kernel import CadError, DisplayMesh, Frame, display_mesh, heavy, mesh_deferred, valid
from . import kernel
from .perfcache import LRU


def _mesh(shape):
    """Siatka nowej bryły - albo None w bloku kernel.deferred_mesh (uzupełni ją Document.meshed). Duża bryła dostaje najpierw
    zgrubną siatkę (widać ją od razu), a okno dolicza dokładną w tle (StudioWindow._refine_meshes)."""
    if mesh_deferred():
        return None
    from . import workers
    # zgrubna siatka tylko wtedy, gdy dokładną policzy osobny proces - inaczej liczyłaby się w oknie i je zacinała
    # (w samym procesie liczącym: zgrubna, bo dokładną dolicza potem okno w tle)
    return display_mesh(shape, coarse=(workers.ready() or workers.IN_WORKER) and heavy(shape))


def parse_color(value):
    """Kolor (R, G, B) w zakresie 0..1 albo None (brak / nieprawidłowy zapis)."""
    try:
        if value is None or len(value) != 3:
            return None
        rgb = tuple(min(1.0, max(0.0, float(c))) for c in value)
        return rgb
    except (TypeError, ValueError):
        return None


SOURCES = ('step', 'stl', 'svg', 'dxf')


def source_of(path):
    """Rodzaj importowanego pliku dla listy Obiekty: STEP (także BREP), STL, SVG albo DXF."""
    suffix = Path(str(path)).suffix.lower()
    return {'.step': 'step', '.stp': 'step', '.brep': 'step', '.brp': 'step', '.stl': 'stl', '.svg': 'svg', '.dxf': 'dxf'}.get(suffix, '')


@dataclass(frozen=True)
class Body:
    name: str
    shape: cq.Shape = field(compare=False, repr=False)
    kind: str = "solid"
    plane: object = "XY"   # 'XY' / 'XZ' / 'YZ' albo kernel.Frame (szkic na ścianie)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    visible: bool = True
    mesh: DisplayMesh | None = field(default=None, compare=False, repr=False)
    meta: dict | None = field(default=None, compare=False, repr=False)   # parametry szkicu (narzędzie, punkty, liczba boków) do edycji wymiarów
    group: str = field(default='', compare=False)       # wspólna grupa (np. szyk „jako jeden element”): zaznaczanie, wyciąganie i przenoszenie razem
    folder: str = field(default='', compare=False)      # grupa (folder) na liście obiektów - tylko porządek na liście, nie zmienia geometrii
    threads: tuple = field(default=(), compare=False)   # gwinty kosmetyczne (opisy z rccad.threads) - przesuwają się razem z bryłą
    color: tuple | None = field(default=None, compare=False)   # własny kolor bryły (R, G, B 0..1); None - kolor domyślny projektu
    source: str = field(default='', compare=False)      # skąd pochodzi obiekt: 'step' / 'stl' / 'svg' / 'dxf' (import) - osobne pozycje na liście Obiekty

    def prepared(self):
        return replace(self, mesh=_mesh(self.shape))

    def placed(self, shape, matrix):
        """Bryła po sztywnym przesunięciu / obrocie (macierz 3x4): blacha przenosi swój przepis razem z kształtem
        i dalej daje się rozkładać i zginać (zwykła zmiana kształtu - changed() - oznacza ją jako edytowaną)."""
        if self.kind == 'image' and (self.meta or {}).get('image'):
            from .imagebg import placed_body            # obraz-podkład: środek i osie przesuwają się razem z kształtem
            return placed_body(self, shape, matrix)
        if self.threads:
            from .threads import transformed
            m = np.eye(4)
            m[:3, :4] = np.asarray(matrix, float)[:3, :4]
            self = replace(self, threads=tuple(transformed(t, m) for t in self.threads))
        if self.kind == 'solid' and self.meta and self.meta.get('sheet'):
            from .sheetedit import placed_state
            self = replace(self, meta=dict(self.meta, sheet=placed_state(self.meta['sheet'], matrix)))
            if not (self.meta.get('ply') or {}):
                return replace(self, shape=shape, mesh=self._placed_mesh(shape, matrix))
        ply_meta = (self.meta or {}).get('ply') or {} if self.kind == 'solid' else {}
        if ply_meta.get('fold') or (ply_meta.get('tab') or {}).get('unfold'):
            from .plywood import fold_placed        # płyta pamięta rozłożenie / złożenie także po przesunięciu
            ply = dict(ply_meta)
            if ply.get('fold'):
                ply['fold'] = fold_placed(ply['fold'], matrix)
            if (ply.get('tab') or {}).get('unfold'):
                ply['tab'] = dict(ply['tab'], unfold=fold_placed(ply['tab']['unfold'], matrix))
            return replace(self, shape=shape, mesh=self._placed_mesh(shape, matrix), meta=dict(self.meta, ply=ply))
        if self.kind == 'solid' and self.meta and self.meta.get('sheet'):
            return replace(self, shape=shape, mesh=self._placed_mesh(shape, matrix))      # ruch nie jest edycją blachy
        moved = self.changed(shape, mesh=self._placed_mesh(shape, matrix))
        if self.kind == 'solid' and self.meta and self.meta.get('gear'):
            # przesunięte koło zębate - te same zęby; położenie względem koła z generatora (oś Z w początku układu) złożone
            # z kolejnych ruchów, żeby po edycji parametrów nowe koło stanęło w tym samym miejscu
            old = np.eye(4)
            if self.meta.get('gear_place'):
                old[:3, :4] = np.asarray(self.meta['gear_place'], float)
            m = np.eye(4)
            m[:3, :4] = np.asarray(matrix, float)[:3, :4]
            place = (m @ old)[:3, :4]
            try:                                      # prostopadłościan przesuniętego koła ze wzoru (szybko, dokładnie)
                from .gears import GearParams
                from .gears.occ import remember_box
                remember_box(shape, GearParams.from_dict(self.meta['gear']), place)
            except Exception:
                pass
            moved = replace(moved, meta=dict(moved.meta or {}, gear=self.meta['gear'], gear_place=[[float(c) for c in row] for row in place],
                                             **({'gear_pair': self.meta['gear_pair']} if self.meta.get('gear_pair') else {})))
        if self.kind == 'solid' and self.meta and self.meta.get('twist'):
            moved = replace(moved, meta=dict(moved.meta or {}, twist=_twist_placed(self.meta['twist'], matrix)))
        return moved

    def _placed_mesh(self, shape, matrix):
        """Siatka po sztywnym ruchu: gotowa siatka przesunięta macierzą (bez liczenia od nowa)."""
        if self.mesh is None or mesh_deferred():
            return _mesh(shape)          # w bloku deferred_mesh (przeliczanie historii): bez siatek, jak przy innych krokach
        from .kernel import placed_mesh
        return placed_mesh(self.mesh, matrix)

    def changed(self, shape, mesh=False):
        """Ta sama bryła z nowym kształtem. mesh: gotowa siatka (np. policzona w procesie liczącym); domyślnie liczona tutaj."""
        meta = None
        if self.kind == 'image' and self.meta:
            meta = dict(self.meta)           # obraz zachowuje opis (skrót danych, tryb, położenie)
        if self.kind == 'sketch' and self.meta and self.meta.get('surface'):
            meta = dict(self.meta)
        if self.kind == 'solid' and self.meta and self.meta.get('sheet'):
            meta = {'sheet': dict(self.meta['sheet'], dirty=True)}
        if self.kind == 'solid' and self.meta and self.meta.get('ply'):
            meta = dict(meta or {}, ply=dict(self.meta['ply']))      # płyta ze sklejki zostaje płytą (grubość, metoda, połączenia)
        if self.meta and self.meta.get('link'):
            meta = dict(meta or {}, link=self.meta['link'])          # połączenie z innymi obiektami zostaje po zmianie kształtu
        if self.meta and self.meta.get('step_assembly'):
            meta = dict(meta or {}, step_assembly=self.meta['step_assembly'])
        return replace(self, shape=shape, mesh=_mesh(shape) if mesh is False or (mesh is None and not mesh_deferred()) else mesh, meta=meta)


def _twist_placed(twist, matrix):
    """Dane skręcenia (meta['twist']) po sztywnym ruchu bryły: kształt źródłowy, punkt i kierunek osi przesunięte razem
    z nią; oś zapisana wprost (2 punkty), bo oś globalna / lokalna liczona od nowa nie pasowałaby do obróconej bryły."""
    from . import history as hist
    from .kernel import transformed
    m = np.asarray(matrix, float)[:3, :4]
    rotation, translation = m[:, :3], m[:, 3]
    origin = rotation @ np.asarray(twist['origin'], float) + translation
    direction = rotation @ np.asarray(twist['direction'], float)
    source = transformed(hist.twist_source_shape(twist['source']), rotation, translation)
    stack = []
    for entry in twist.get('stack') or ():                         # wcześniejsze skręcenia tego źródła - ta sama prosta, przeniesiona
        o = rotation @ np.asarray(entry['origin'], float) + translation
        d = rotation @ np.asarray(entry['direction'], float)
        stack.append(dict(entry, origin=[float(c) for c in o], direction=[float(c) for c in d],
                          axis=dict(kind='points', axis='Z', reverse=False, p=[float(c) for c in o], d=[float(c) for c in d])))
    return dict(twist, origin=[float(c) for c in origin], direction=[float(c) for c in direction],
                axis=dict(kind='points', axis=twist['axis'].get('axis', 'Z'), reverse=False,
                          p=[float(c) for c in origin], d=[float(c) for c in direction]),
                source=hist.twist_source(source), stack=stack)


def _remap(value, mapping):
    if isinstance(value, str):
        if value in mapping:
            return mapping[value]
        for new, old in mapping.items():          # identyfikator w środku nazwy grupy (np. „sheet-<id>”)
            if len(new) >= 16 and new in value:
                value = value.replace(new, old)
        return value
    if isinstance(value, dict):
        return {k: _remap(v, mapping) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return type(value)(_remap(v, mapping) for v in value)
    return value


def _same_ids(old_op, bodies, info):
    """Krok zastąpiony w edycji kroku: nowe obiekty dostają identyfikatory obiektów ze starego kroku (te same ściany,
    kopie, części...), więc dalsze kroki, które się do nich odwołują, dalej je znajdują."""
    new_op = info.get('op')
    if not old_op or not new_op or old_op.get('type') != new_op.get('type'):
        return bodies, info
    mapping = {}
    for key in ('out', 'group', 'key'):
        a, b = old_op.get(key), new_op.get(key)
        if isinstance(a, str) and isinstance(b, str) and a != b:
            mapping[b] = a
        elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
            mapping.update({y: x for x, y in zip(a, b) if isinstance(x, str) and isinstance(y, str) and x != y})
    if new_op.get('type') == 'split' and isinstance(old_op.get('out'), str) and isinstance(new_op.get('out'), str):
        # części przecięcia mają identyfikatory wyliczane z 'out': po podmianie 'out' także one wracają do starych
        from .history import stable_id
        a, b = old_op['out'], new_op['out']
        mapping.update({stable_id(f'{b}:split', n): stable_id(f'{a}:split', n) for n in range(1, 64)})
    if new_op.get('type') == 'text' and old_op.get('out') and new_op.get('out'):
        # napis po zmianie treści ma inną liczbę liter: litery dostają grupę starego napisu, więc wycięcie / wyciągnięcie
        # zrobione z całego napisu dalej go znajduje (identyfikator litery = grupa + numer)
        from .history import text_group_of
        old_group, new_group = text_group_of(old_op['out'][0]), text_group_of(new_op['out'][0])
        if old_group and new_group and old_group != new_group:
            mapping = {new_group: old_group}
    if not mapping:
        return bodies, info
    bodies = tuple(replace(b, id=_remap(b.id, mapping), group=_remap(b.group, mapping) if b.group else b.group,
                           meta=_remap(b.meta, mapping) if b.meta else b.meta) for b in bodies)
    return bodies, dict(info, op=_remap(new_op, mapping))


class Document:
    def __init__(self):
        self.bodies: tuple[Body, ...] = ()
        self._undo = []      # (bryły, rewizja, etykieta) stanów PRZED bieżącym
        self._redo = []
        self.info = {'label': 'Początek', 'icon': 'start'}
        self.constraints = []   # więzy wymiarów między szkicami: {a, ai, b, bi, k} - wymiar bi szkicu b = k * wymiar ai szkicu a
        self.path: Path | None = None
        self._revision = 0
        self._saved_revision = 0
        self._next_revision = 1
        self.pending_label = None
        self.pending_icon = None
        self.pending_op = None
        self._brep_cache = {}      # id(kształt) -> (kształt, bajty BREP): kolejne zapisy i autozapisy nie eksportują ponownie niezmienionej geometrii
        self._mesh_cache = LRU(256 * 1024 * 1024, max_entries=2000)
        self.keep_future = False   # po przeskoku w historii nowa operacja wstawia się w środek, a późniejsze kroki są przeliczane
        self.deferred = None       # (stan sprzed wstawienia, późniejsze kroki) do przeliczenia w tle
        self.reproject = set()      # szkice na powierzchni z nieaktualnym obrazem (wygaszone - liczone dopiero przy pokazaniu)
        self.replace_next = False  # edycja kroku narzędziem: następne zatwierdzenie zastępuje krok stojący za bieżącym stanem
        self._merge = None         # edycja szkicu z kroku: zmiany wchodzą do bieżącego kroku (bez nowych kroków), potem przeliczenie dalszych
        self.dropped = 0           # ile najstarszych kroków wypadło z historii (limit MAX_UNDO)
        self.default_color = None  # kolor brył bez własnego koloru (R, G, B 0..1); None - jasnoszary programu
        self.hold = False          # zmiany w historii czekają na „Zatwierdź zmianę” (dalsze kroki przeliczane dopiero wtedy)
        self.pending = None        # {'from': pierwszy nieprzeliczony krok, 'base': stary stan przed nim} albo None
        self.held = False          # ostatnie zatwierdzenie kroku zostało wstrzymane (okno pokazuje komunikat)
        self.view_state = {}       # stan listy Obiekty zapisywany z projektem: ukryte, zablokowane, pokazane wygaszone
        self._view_dirty = False
        self._edits = []           # zmiany historii (edycja / usunięcie / przestawienie kroku): oś czasu sprzed zmiany - Cofnij ją przywraca
        self._edits_redo = []      # cofnięte zmiany historii - Ponów je przywraca
        self._edit_live = None     # trwająca zmiana historii (jej wynik może jeszcze dojść z przeliczenia w tle)
        self._session = None       # ostatnie wejście do historii: {'first': stan przed pierwszą zmianą, 'last': ostatnia zmiana, 'dirty': ...}
        self._home = None          # krok, na którym użytkownik stał przed wejściem w historię (tam wraca „Anuluj”)

    def set_default_color(self, color):
        """Kolor domyślny projektu (nie jest krokiem historii, ale zmienia projekt - trzeba go zapisać)."""
        color = parse_color(color)
        if color == self.default_color:
            return
        self.default_color = color
        self._revision = self._next_revision
        self._next_revision += 1

    MAX_UNDO = 999          # tyle kroków wstecz pamięta historia
    WARN_UNDO = 950         # od tylu kroków okno ostrzega, że najstarsze kroki zaczną znikać

    @property
    def history_length(self):
        return len(self._undo)

    @property
    def _saved_revision(self):
        return self.__dict__.get('_saved_rev', 0)

    @_saved_revision.setter
    def _saved_revision(self, value):
        """Projekt oznaczony jako zapisany: także stan listy Obiekty (ukryte / zablokowane) jest zapisany."""
        self.__dict__['_saved_rev'] = value
        self.__dict__['_view_dirty'] = False

    @property
    def dirty(self):
        return self._revision != self._saved_revision or self._view_dirty

    def set_view_state(self, hidden=(), locked=(), revealed=(), mark=True):
        """Ukryte / zablokowane obiekty z listy Obiekty - zapisują się z projektem (bez kroku historii)."""
        state = {k: sorted(v) for k, v in (('hidden', hidden), ('locked', locked), ('revealed', revealed)) if v}
        if state != self.view_state:
            self.view_state = state
            self._view_dirty = self._view_dirty or mark

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    def get(self, body_id):
        return next((b for b in self.bodies if b.id == body_id), None)

    @property
    def label(self):
        return self.info.get('label', '')

    @staticmethod
    def _auto_label(before, after):
        old, new = {b.id: b for b in before}, {b.id: b for b in after}
        added = [b for i, b in new.items() if i not in old]
        removed = [b for i, b in old.items() if i not in new]
        changed = [b for i, b in new.items() if i in old and (old[i].shape is not b.shape or old[i].visible != b.visible or old[i].name != b.name)]
        more = lambda xs: f' (+{len(xs) - 1})' if len(xs) > 1 else ''
        if added and not removed:
            return f'Dodano: {added[0].name}' + more(added), ('sketch' if added[0].kind == 'sketch' else 'file')
        if removed and not added:
            return f'Usunięto: {removed[0].name}' + more(removed), 'trash'
        if changed:
            return f'Zmieniono: {changed[0].name}' + more(changed), 'sketch' if changed[0].kind == 'sketch' else 'move'
        return 'Zmiana', 'move'

    def commit(self, bodies, label=None, icon=None, op=None):
        if self._merge is not None:
            return self._merge_commit(bodies, op or self.pending_op)
        bodies = tuple(bodies)
        if len({b.id for b in bodies}) != len(bodies):
            raise CadError("Powtórzony identyfikator obiektu.")
        previous = {b.id: b for b in self.bodies}
        current = {b.id: b for b in bodies}
        projected = []
        for body in bodies:
            surface = (body.meta or {}).get('surface') if body.kind == 'sketch' else None
            target = current.get(surface['target']) if surface else None
            old = previous.get(body.id)
            old_target = previous.get(surface['target']) if surface else None
            if target is not None and (body.mesh is None or (old is not None and old.shape is not body.shape)
                                       or (old_target is not None and old_target.shape is not target.shape)):
                if body.visible or body.mesh is None:
                    body = self._projected(body, target)
                    self.reproject.discard(body.id)
                else:          # szkic wygaszony (np. po wyciągnięciu): obraz na powierzchni liczy się dopiero, gdy będzie widoczny
                    self.reproject.add(body.id)
            projected.append(body)
        bodies = tuple(projected)
        auto_label, auto_icon = self._auto_label(self.bodies, bodies)
        info = {'label': label or self.pending_label or auto_label, 'icon': icon or self.pending_icon or (auto_icon if not (label or self.pending_label) else 'move')}
        op = op or self.pending_op
        if op:
            info['op'] = op
        replaced = None
        if self.keep_future and self._redo:
            if self._edit_live is None:       # nowa operacja wstawiona w środek historii: też do cofnięcia jako całość
                self.begin_edit()
        else:
            self._edit_live = None            # zwykły nowy krok na końcu: zmiana historii zakończona
            self._edits_redo.clear()
            if self._session is not None:
                self._session['dirty'] = True   # dalsza praca bezpośrednio w projekcie: „Anuluj” czeka, aż Cofnij wróci do tego miejsca
        if self.replace_next and self.keep_future and self._redo:      # edycja kroku: nowy wynik zastępuje stary krok
            replaced = self._redo.pop()
            for key in ('note', 'group'):
                if replaced[2].get(key):
                    info[key] = replaced[2][key]
            bodies, info = _same_ids(replaced[2].get('op'), bodies, info)
        self.replace_next = False
        self._undo.append((self.bodies, self._revision, self.info))
        if len(self._undo) > self.MAX_UNDO:
            self.dropped += len(self._undo) - self.MAX_UNDO      # najstarsze kroki wypadają z historii (okno informuje o tym)
        self._undo = self._undo[-self.MAX_UNDO:]
        held = False
        if self.keep_future and self._redo:
            base = replaced[0] if replaced is not None else self.bodies
            if self.hold:            # dalsze kroki zostają (nieprzeliczone) - przeliczą się po „Zatwierdź zmianę”
                self._mark_pending(len(self._undo) + 1, base, inserted=replaced is None)
                held = True
            else:
                self.deferred = (base, [(e[0], e[2]) for e in reversed(self._redo)])
        elif self.pending is not None and not self._redo:
            self._undo.pop()
            self.replace_next = False
            raise CadError('Najpierw kliknij „Zatwierdź zmianę” na pasku historii - dalsze kroki czekają na przeliczenie.')
        self.keep_future = False
        if not held:
            self._redo.clear()
        self.held = held
        self.info = info
        self.pending_label = self.pending_icon = self.pending_op = None
        self.bodies = bodies
        self._revision = self._next_revision
        self._next_revision += 1
        self._edit_touch()

    # ---------- edycja szkicu z kroku historii (zmiany wchodzą do tego kroku) ----------
    def begin_merge(self):
        """Zmiany szkicu (wymiary, uchwyty, nowe kształty) trafiają do bieżącego kroku zamiast tworzyć nowe kroki."""
        self._merge = dict(old=self.bodies, future=[(e[0], e[2]) for e in reversed(self._redo)], changed=False)

    def _merge_commit(self, bodies, op):
        bodies = self.meshed(tuple(bodies)) if any(b.mesh is None for b in bodies) else tuple(bodies)
        info = dict(self.info)
        old_op = info.get('op')
        if old_op is not None and op is not None and old_op.get('type') == op.get('type') == 'sketchmeta' and old_op.get('id') == op.get('id'):
            info['op'] = op          # krok zmiany wymiarów: nowy przepis
        elif old_op is not None:
            info.pop('op', None)     # inny rodzaj zmiany: krok zapamiętuje sam wynik (bez przepisu)
        info.pop('stale', None)
        info.pop('why', None)
        self.info = info
        self.bodies = bodies
        self._merge['changed'] = True
        self.pending_label = self.pending_icon = self.pending_op = None
        self._revision = self._next_revision
        self._next_revision += 1
        self._edit_touch()

    def finish_merge(self):
        """Koniec edycji szkicu z kroku: dalsze kroki przeliczają się na zmienionym szkicu (True - jest co przeliczać)."""
        merge, self._merge = self._merge, None
        if merge is None or not merge['changed']:
            return False
        self.keep_future = False
        if merge['future'] and self.hold:
            self._mark_pending(len(self._undo) + 1, merge['old'])
            self.held = True
            self._edit_touch()
            return False
        self._redo.clear()
        if merge['future']:
            self.deferred = (merge['old'], merge['future'])
        self._edit_touch()
        return True

    # ---------- zmiany w historii czekające na „Zatwierdź zmianę” ----------
    def _mark_pending(self, first, base, inserted=False):
        """Krok `first` i dalsze nie są przeliczone; `base` - stan, na którym krok `first` był policzony (jego dawne wejście).
        Kilka zmian przed zatwierdzeniem: każdy krok pamięta swoje dawne wejście (wstawienie kroku przesuwa numery dalszych)."""
        bases = dict(self.pending['bases']) if self.pending is not None else {}
        if inserted:
            bases = {(k + 1 if k >= first - 1 else k): v for k, v in bases.items()}
        bases.setdefault(first, base)
        self.pending = {'from': min(bases), 'bases': bases}

    def pending_index(self):
        return None if self.pending is None else self.pending['from']

    def pending_job(self):
        """(stany do pierwszego nieprzeliczonego kroku, stan wejściowy, kroki do przeliczenia) dla „Zatwierdź zmianę”."""
        states = self.states()
        f = self.pending['from']
        if f >= len(states):
            return states, None, []
        bases = self.pending['bases']
        steps = [(bases.get(j, states[j - 1][0]), states[j][0], states[j][1]) for j in range(f, len(states))]
        return states[:f], states[f - 1][0], steps

    @property
    def merging(self):
        return self._merge is not None

    @staticmethod
    def _projected(body, target):
        planar = display_mesh(body.shape)
        return replace(body, mesh=kernel.project_surface_mesh(planar, target.shape, body.meta['surface']['normal'], origin=kernel.plane_origin(body.plane)))

    def reprojected(self, ids):
        """Szkice na powierzchni, które właśnie się pokazują, a ich obraz na bryle jest nieaktualny: liczony teraz (bez kroku historii)."""
        ids = set(ids) & self.reproject
        if not ids:
            return False
        current = {b.id: b for b in self.bodies}
        out = []
        for b in self.bodies:
            if b.id in ids:
                target = current.get(b.meta['surface']['target'])
                if target is not None:
                    try:
                        b = self._projected(b, target)
                    except Exception:
                        pass
                self.reproject.discard(b.id)
            out.append(b)
        self.bodies = tuple(out)
        return True

    def meshed(self, bodies):
        """Bryły z uzupełnionymi siatkami (stany historii wczytane z pliku nie mają siatek, dopóki nie zostaną pokazane)."""
        if all(b.mesh is not None for b in bodies):
            return tuple(bodies)
        todo, visible_meshes = {}, {}
        for b in bodies:
            if b.mesh is None:
                key = id(b.shape)
                hit = self._mesh_cache.get(key)
                if hit is None or hit[0] is not b.shape:
                    todo.setdefault(key, b)
                else:
                    visible_meshes[key] = hit[1]
        if todo:
            # kilka brył naraz liczy się w procesach liczących (każda na innym rdzeniu), pojedyncza - tutaj
            from . import workers
            items = list(todo.values())
            for b, (mesh, error) in zip(items, workers.mesh_many([(b.shape, b.kind == 'solid') for b in items], coarse=True)):
                if error is not None:       # kształt z drobnym błędem: i tak się pokazuje (przeskok w historii nie może się zatrzymać)
                    try:
                        mesh = display_mesh(b.shape)
                    except Exception:
                        mesh = None
                key = id(b.shape)
                self._mesh_cache[key] = (b.shape, mesh)
                visible_meshes[key] = mesh
        out = []
        by_id = {b.id: b for b in bodies}
        for b in bodies:
            if b.mesh is None:
                mesh = visible_meshes.get(id(b.shape))
                if mesh is None:
                    out.append(b)
                    continue
                b = replace(b, mesh=mesh)
                surface = (b.meta or {}).get('surface') if b.kind == 'sketch' else None
                target = by_id.get(surface['target']) if surface else None
                if target is not None and not b.visible:
                    self.reproject.add(b.id)          # wygaszony: obraz na powierzchni dopiero przy pokazaniu
                elif target is not None:
                    b = replace(b, mesh=kernel.project_surface_mesh(b.mesh, target.shape, surface['normal'], origin=kernel.plane_origin(b.plane)))
            out.append(b)
        return tuple(out)

    def unmeshed(self, bodies):
        """Czy któraś bryła nie ma siatki ani gotowej w pamięci (trzeba ją policzyć, zanim stan się pokaże)."""
        for b in bodies:
            if b.mesh is None:
                hit = self._mesh_cache.get(id(b.shape))
                if hit is None or hit[0] is not b.shape:
                    return True
        return False

    def warm_meshes(self, budget=40, alive=lambda: True):
        """W tle: siatki brył z innych kroków historii (najbliższe bieżącemu najpierw), żeby przeskok był natychmiastowy.
        Zwraca True, gdy zostało jeszcze coś do policzenia."""
        if len(self._mesh_cache) >= 2000:
            return False                 # pamięć siatek pełna - koniec (wcześniej pętla liczyła wciąż te same bryły bez końca)
        tried = self.__dict__.setdefault('_warm_tried', {})
        states = self.states()
        current = len(self._undo)
        order = sorted(range(len(states)), key=lambda i: abs(i - current))
        todo = {}
        for i in order:
            for b in states[i][0]:
                key = id(b.shape)
                if b.mesh is None and key not in todo and tried.get(key) is not b.shape:
                    hit = self._mesh_cache.get(key)
                    if hit is None or hit[0] is not b.shape:
                        todo[key] = b
            if len(todo) >= budget:
                break
        if not todo or not alive():
            return False
        from . import workers
        items = list(todo.values())
        if len(tried) > 20000:
            tried.clear()
        for b, (mesh, error) in zip(items, workers.mesh_many([(b.shape, b.kind == 'solid') for b in items], coarse=True, local=False, alive=alive)):
            if error is not None and 'Brak wolnego' in str(error):
                continue                 # procesy zajęte: spróbuje później (bez liczenia w wątku okna)
            tried[id(b.shape)] = b.shape     # każdy kształt próbowany raz - błąd siatki nie wraca w kółko
            if error is None and len(self._mesh_cache) < 2000:
                self._mesh_cache[id(b.shape)] = (b.shape, mesh)
        return True

    def refined(self, shape, mesh):
        """Dokładna siatka policzona w tle zastępuje zgrubną: w bieżącym stanie i w pamięci siatek (bez nowego kroku historii)."""
        self._mesh_cache[id(shape)] = (shape, mesh)
        if any(b.shape is shape for b in self.bodies):
            self.bodies = tuple(replace(b, mesh=mesh) if b.shape is shape else b for b in self.bodies)
            return True
        return False

    def fine_mesh(self, shape):
        """Dokładna siatka z pamięci albo None."""
        hit = self._mesh_cache.get(id(shape))
        return hit[1] if hit is not None and hit[0] is shape and hit[1] is not None and hit[1].fine else None

    def append_states(self, tail):
        """Dokleja przeliczone późniejsze kroki za bieżący i ustawia widok na ostatnim."""
        states = self.states() + list(tail)
        self._set_states(states, len(states) - 1)

    # ---------- Cofnij / Ponów dla zmian historii ----------
    MAX_EDITS = 30

    def begin_edit(self, current=None):
        """Początek zmiany historii: zapamiętuje całą oś czasu (bryły są niezmienne, więc to tylko odwołania).
        `current` - krok, na którym stał użytkownik przed zmianą (tam wraca Cofnij)."""
        snap = dict(states=self.states(), current=len(self._undo) if current is None else current,
                    constraints=list(self.constraints), after=None, pending=self.pending)
        snap['home'] = self._home if self._home is not None else snap['current']
        if self._session is not None and not self._session['dirty']:
            self._session['last'] = snap        # kolejna zmiana w tym samym wejściu do historii
        else:
            self._session = dict(first=snap, last=snap, dirty=False)
        self._edits = [e for e in self._edits if e['after'] is not None][-(self.MAX_EDITS - 1):] + [snap]
        self._edits_redo.clear()
        self._edit_live = snap
        return snap

    def _edit_touch(self):
        if self._edit_live is not None:
            self._edit_live['after'] = self._revision

    def end_edit(self):
        self._edit_live = None

    def _edit_top(self):
        while self._edits and self._edits[-1]['after'] is None and self._edits[-1] is not self._edit_live:
            self._edits.pop()
        top = self._edits[-1] if self._edits else None
        return top if top is not None and top['after'] == self._revision else None

    @property
    def can_undo_edit(self):
        return self._edit_top() is not None

    @property
    def can_redo_edit(self):
        return bool(self._edits_redo) and self._edits_redo[-1]['before'] == self._revision

    @property
    def can_cancel_history(self):
        """„Anuluj” w historii: model stoi dokładnie na wyniku ostatniego wejścia do historii (po późniejszych zmianach wprost w
        projekcie przycisk wygasa, a Cofnij do tego miejsca włącza go znowu)."""
        s = self._session
        return s is not None and s['last']['after'] is not None and s['last']['after'] == self._revision

    def cancel_history(self):
        """Cofa wszystkie zmiany ostatniego wejścia do historii: oś czasu i miejsce, w którym stał projekt przed wejściem."""
        if not self.can_cancel_history:
            return False
        first = self._session['first']
        snap = dict(first, current=first.get('home', first['current']))
        self._restore(snap)
        self._edits, self._edits_redo, self._edit_live = [], [], None
        self._session, self._home = None, None
        self.keep_future, self.deferred, self.replace_next = False, None, False
        return True

    def _snapshot(self):
        return dict(states=self.states(), current=len(self._undo), constraints=list(self.constraints), pending=self.pending)

    def _restore(self, snap):
        self.constraints = list(snap['constraints'])
        states = snap['states']
        self._set_states(states, max(0, min(snap['current'], len(states) - 1)))
        self.pending = snap.get('pending')

    def undo_edit(self):
        """Cofa ostatnią zmianę historii (edycję kroku, usunięcie, przestawienie...), gdy model stoi na jej wyniku."""
        top = self._edit_top()
        if top is None:
            return False
        self._edits.pop()
        self._edit_live = None
        now = self._snapshot()
        self._restore(top)
        now['before'] = self._revision
        self._edits_redo.append(now)
        return True

    def redo_edit(self):
        if not self.can_redo_edit:
            return False
        snap = self._edits_redo.pop()
        self._edit_live = None
        back = self._snapshot()
        self._restore(snap)
        back['after'] = self._revision
        self._edits.append(back)
        return True

    def undo(self, mesh=True):
        self.keep_future = False
        if self._undo:
            self._redo.append((self.bodies, self._revision, self.info))
            self.bodies, self._revision, self.info = self._undo.pop()
            if mesh:
                self.bodies = self.meshed(self.bodies)

    def redo(self, mesh=True):
        self.keep_future = False
        if self._redo:
            self._undo.append((self.bodies, self._revision, self.info))
            self.bodies, self._revision, self.info = self._redo.pop()
            if mesh:
                self.bodies = self.meshed(self.bodies)

    # ---------- historia: oś czasu stanów (niezmienne bryły, więc przeskok jest natychmiastowy) ----------
    def timeline(self):
        """(etykiety, indeks bieżącego): stany od najstarszego do najnowszego, razem z cofniętymi (redo)."""
        from .history import step_label
        infos, current = self.infos()
        return [step_label(i) for i in infos], current

    def infos(self):
        return [e[2] for e in self._undo] + [self.info] + [e[2] for e in reversed(self._redo)], len(self._undo)

    def states(self):
        """Pełna oś czasu: lista (bryły, info) od pierwszego kroku."""
        return [(e[0], e[2]) for e in self._undo] + [(self.bodies, self.info)] + [(e[0], e[2]) for e in reversed(self._redo)]

    def rewrite(self, states, current, constraints=None):
        """Podmienia całą oś czasu (po edycji kroku i przeliczeniu następnych)."""
        if constraints is not None:
            self.constraints = list(constraints)
        self._set_states(states, current)

    def set_info(self, index, **values):
        """Podpis / grupa kroku (bez zmiany geometrii i bez kopii zapasowej)."""
        states = self.states()
        bodies, info = states[index]
        info = dict(info)
        for key, value in values.items():
            if value:
                info[key] = value
            else:
                info.pop(key, None)
        states[index] = (bodies, info)
        self._set_states(states, len(self._undo))

    def clear_all(self):
        """Czyści całą pracę łącznie z historią (bez możliwości cofnięcia): pusta oś czasu, bez więzów, zmiennych i wariantów. Ścieżka pliku zostaje."""
        self.bodies = ()
        self._undo, self._redo = [], []
        self.info = {'label': 'Początek', 'icon': 'start'}
        self.constraints = []
        self.pending_label = self.pending_icon = self.pending_op = None
        self.keep_future, self.deferred = False, None
        self.replace_next, self._merge = False, None
        self.pending = None
        self._edits, self._edits_redo, self._edit_live = [], [], None
        self._session, self._home = None, None
        self._mesh_cache.clear()
        self._revision = self._next_revision
        self._next_revision += 1


    def _set_states(self, states, current):
        revisions = list(range(self._next_revision, self._next_revision + len(states)))
        self._next_revision += len(states)
        self._undo = [(b, revisions[i], inf) for i, (b, inf) in enumerate(states[:current])]
        self.bodies, self.info = states[current]
        self.bodies = self.meshed(self.bodies)
        self._redo = [(b, revisions[i], inf) for i, (b, inf) in reversed(list(enumerate(states))[current + 1:])]
        self._revision = revisions[current]
        self.keep_future, self.deferred = False, None
        self.pending = None
        self._edit_touch()

    def goto(self, index, mesh=True):
        self._edit_live = None
        labels, current = self.timeline()
        index = max(0, min(index, len(labels) - 1))
        if index < current == len(labels) - 1 and self._home is None:
            self._home = current              # wejście w historię z końca projektu: tu wraca „Anuluj”
        elif index == len(labels) - 1:
            self._home = None
        while current > index:
            self.undo(False); current -= 1      # stany pośrednie nie są siatkowane: tylko docelowy
        while current < index:
            self.redo(False); current += 1
        if mesh:
            self.bodies = self.meshed(self.bodies)
        self.keep_future = index < len(labels) - 1

    @staticmethod
    def _entry(body, shape_index):
        entry = dict(id=body.id, name=body.name, kind=body.kind, plane=body.plane, visible=body.visible, shape=shape_index)
        if body.group:
            entry['group'] = body.group
        if body.folder:
            entry['folder'] = body.folder
        if body.source:
            entry['source'] = body.source
        if body.threads:
            entry['threads'] = [dict(t) for t in body.threads]
        if body.color:
            entry['color'] = [round(float(c), 4) for c in body.color]
        if body.meta:
            entry['meta'] = body.meta
        if isinstance(body.plane, Frame):
            entry['plane'] = 'CUSTOM'
            entry['frame'] = body.plane.to_dict()
        return entry

    def _brep_bytes(self, shape, scratch):
        hit = self._brep_cache.get(id(shape))
        if hit is not None and hit[0] is shape:
            return hit[1]
        # BREP bez siatki trójkątów: zapis działa w tle, a okno w tym czasie buduje i zmienia siatkę tych samych kształtów - zapis
        # z siatką (domyślny eksport cadquery) blokował okno nawet na kilka sekund i mógł zakończyć program bez komunikatu
        from . import kernel
        data = kernel._brep_bytes(shape)
        if len(self._brep_cache) > 3000:
            self._brep_cache.clear()
        self._brep_cache[id(shape)] = (shape, data)
        return data

    # Plik projektu (wersja 3): cała geometria w jednej paczce shapes.pack (BREP jeden za drugim, położenie w manifest['shapes']),
    # a w opisie kroków każdy obiekt (wpis) i każde dane blachy / szkicu (meta) zapisane raz - kroki tylko się do nich odwołują.
    # Dzięki temu długa historia nie tworzy tysięcy plików ani wielkiego manifestu. Wersje 1 i 2 nadal się wczytują.
    KEYFRAME = 10            # zapis kompaktowy: pełna geometria co tyle kroków (oraz bieżący krok i kroki bez przepisu)
    MAX_STATES = 1100
    MAX_SHAPES = 1_000_000
    MAX_MANIFEST = 200_000_000
    MAX_TOTAL = 4_000_000_000

    def _virtual_shapes(self, states, current):
        """Zapis kompaktowy: geometria kroków, które da się odtworzyć z przepisu, nie trafia do pliku (poza co KEYFRAME-tym
        krokiem, bieżącym i krokami bez przepisu). Zwraca id kształtów pomijanych."""
        from .history import RUNNERS
        must, introduced = set(), {}
        previous = set()
        for i, (bodies, info) in enumerate(states):
            ids = {id(b.shape) for b in bodies}
            op = info.get('op') or {}
            replayable = (i > 0 and i != current and i % self.KEYFRAME and op.get('type') in RUNNERS
                          and not info.get('off') and not info.get('stale'))
            if replayable:
                for key in ids - previous:
                    introduced.setdefault(key, i)
            else:
                must |= ids
            previous = ids
        return {key for key in introduced if key not in must}

    def save(self, path, mark=True, compact=False, snapshot=None):
        """Zapisuje cały projekt razem z historią i wariantami. compact=True: lżejszy plik - część geometrii historii
        jest odtwarzana z przepisów przy otwieraniu (otwieranie trwa dłużej). snapshot: (stany, bieżący krok) pobrane
        wcześniej w wątku okna - zapis w tle nie czyta historii, którą w tym czasie zmienia praca w oknie."""
        path = Path(path)
        if snapshot is not None:
            states, current = snapshot
        else:
            states = self.states()
            current = len(self._undo)
        virtual = self._virtual_shapes(states, current) if compact else set()
        shapes, index, vindex = [], {}, {}
        metas, meta_index, entries, entry_index = [], {}, [], {}
        image_shas = set()
        manifest = {"app": "RCCAD_DESKTOP", "version": 3, "units": "mm", "pack": "shapes.pack", "shapes": [], "metas": metas,
                    "entries": entries, "states": [], "current": current, "constraints": self.constraints}
        if self.default_color:
            manifest["default_color"] = [round(float(c), 4) for c in self.default_color]
        if self.view_state:
            manifest["objects"] = self.view_state
        temp_path = None
        try:
            fd, temp_path = tempfile.mkstemp(prefix=".rccad-", suffix=".tmp", dir=path.parent)
            os.close(fd)
            with tempfile.TemporaryDirectory(prefix="rccad-brep-") as work, ZipFile(temp_path, "w", ZIP_DEFLATED, allowZip64=True) as archive:
                with archive.open("shapes.pack", "w", force_zip64=True) as pack:
                    offset = 0

                    def shape_ref(shape, allow_virtual):
                        nonlocal offset
                        key = id(shape)
                        if allow_virtual and key in virtual:
                            if key not in vindex:
                                vindex[key] = len(vindex)
                            return -1 - vindex[key]
                        if key not in index:
                            index[key] = len(shapes)
                            shapes.append(shape)
                            data = self._brep_bytes(shape, Path(work) / "s.brep")
                            pack.write(data)
                            manifest['shapes'].append([offset, len(data)])
                            offset += len(data)
                        return index[key]

                    def emit(timeline, allow_virtual):
                        out = []
                        for i, (bodies, info) in enumerate(timeline):
                            refs, replay = [], False
                            for body in bodies:
                                ref = shape_ref(body.shape, allow_virtual)
                                replay = replay or ref < 0
                                entry = self._entry(body, ref)
                                if body.kind == 'image' and (body.meta or {}).get('image', {}).get('sha'):
                                    image_shas.add(body.meta['image']['sha'])
                                if body.meta:
                                    text = json.dumps(body.meta, sort_keys=True, ensure_ascii=False)
                                    if text not in meta_index:
                                        meta_index[text] = len(metas)
                                        metas.append(body.meta)
                                    entry['meta'] = meta_index[text]
                                text = json.dumps(entry, sort_keys=True, ensure_ascii=False)
                                if text not in entry_index:
                                    entry_index[text] = len(entries)
                                    entries.append(entry)
                                refs.append(entry_index[text])
                            state = dict(label=info.get('label', ''), icon=info.get('icon', 'move'), op=info.get('op'), stale=bool(info.get('stale')),
                                         off=bool(info.get('off')), note=info.get('note'), group=info.get('group'), why=info.get('why'), bodies=refs)
                            if replay:
                                state['replay'] = True
                            out.append(state)
                        return out
                    manifest['states'] = emit(states, True)
                    manifest['virtual'] = len(vindex)
                text = json.dumps(manifest, ensure_ascii=False)
                if len(text.encode('utf-8')) > self.MAX_MANIFEST or len(shapes) > self.MAX_SHAPES or offset > self.MAX_TOTAL:
                    raise CadError("Projekt przekracza dopuszczalny rozmiar (za długa historia). Usuń stare kroki historii.")
                archive.writestr("manifest.json", text)
                from .imagebg import store as image_store
                for sha in sorted(image_shas):             # piksele obrazów-podkładów (raz na obraz, bez względu na liczbę kroków historii)
                    if sha in image_store:
                        archive.writestr(f"images/{sha}.png", image_store[sha], compress_type=ZIP_STORED)
            os.replace(temp_path, path)
            if mark:      # autozapis (mark=False) nie zmienia ścieżki projektu ani stanu „zapisany”
                self.path = path
                self._saved_revision = self._revision
                self._view_dirty = False
        finally:
            if temp_path and Path(temp_path).exists():
                Path(temp_path).unlink()

    @staticmethod
    def _parse_body(item, shape, mesh):
        identifier = str(item['id'])
        if not re.fullmatch('[0-9a-f]{32}', identifier):
            raise CadError("Nieprawidłowa struktura projektu.")
        kind = item.get('kind', 'solid')
        plane = item.get('plane', 'XY')
        if plane == 'CUSTOM' and kind in ('sketch', 'image', 'plane'):
            plane = Frame.from_dict(item['frame'])
        if kind not in ('solid', 'mesh', 'sketch', 'cline', 'encl', 'image', 'plane') or not (isinstance(plane, Frame) or plane in ('XY', 'XZ', 'YZ')):
            raise CadError("Nieprawidłowy typ obiektu lub płaszczyzna.")
        meta = item.get('meta')
        group = item.get('group', '')
        group = group if isinstance(group, str) and re.fullmatch('[0-9a-f]{1,40}', group) else ''
        folder = item.get('folder', '')
        folder = folder.strip()[:60] if isinstance(folder, str) else ''
        threads = tuple(t for t in item.get('threads', ()) if isinstance(t, dict) and {'origin', 'axis', 'radius', 'start', 'end', 'pitch'} <= set(t))
        return Body(str(item['name']), shape, kind, plane, identifier, bool(item.get('visible', True)), mesh=mesh,
                    meta=meta if isinstance(meta, dict) else None, group=group, folder=folder, threads=threads,
                    color=parse_color(item.get('color')),
                    source=item.get('source') if item.get('source') in SOURCES else '')

    @classmethod
    def load(cls, path):
        result = cls()
        try:
            with ZipFile(path) as archive, tempfile.TemporaryDirectory(prefix="rccad-open-") as work:
                infos = archive.infolist()
                if sum(i.file_size for i in infos) > cls.MAX_TOTAL + cls.MAX_MANIFEST:
                    raise CadError("Projekt jest zbyt duży.")
                if archive.getinfo("manifest.json").file_size > cls.MAX_MANIFEST:
                    raise CadError("Nieprawidłowy manifest projektu.")
                manifest = json.loads(archive.read("manifest.json"))
                from . import imagebg
                for info in infos:                          # obrazy-podkłady: piksele wracają do magazynu (nazwa pliku = skrót SHA-1 zawartości)
                    name = info.filename
                    if name.startswith('images/') and name.endswith('.png') and imagebg.SHA.fullmatch(name[7:-4]) and 0 < info.file_size <= imagebg.MAX_BYTES:
                        data = archive.read(name)
                        if imagebg.put(data) != name[7:-4]:
                            imagebg.store.pop(imagebg.put(data), None)
                if manifest.get('app') != 'RCCAD_DESKTOP' or manifest.get('version') not in (1, 2, 3):
                    raise CadError("To nie jest obsługiwany projekt RCCAD Desktop.")
                if manifest['version'] in (1, 2) and len(infos) > 3001:
                    raise CadError("Projekt jest zbyt duży.")
                if manifest['version'] == 1:
                    if not isinstance(manifest.get('bodies'), list):
                        raise CadError("To nie jest obsługiwany projekt RCCAD Desktop.")
                    bodies, ids = [], set()
                    for item in manifest['bodies']:
                        identifier = str(item['id'])
                        if not re.fullmatch('[0-9a-f]{32}', identifier) or identifier in ids or item['file'] != f'bodies/{identifier}.brep':
                            raise CadError("Nieprawidłowa struktura projektu.")
                        ids.add(identifier)
                        source = Path(work) / (identifier + '.brep')
                        source.write_bytes(archive.read(item['file']))
                        shape = cq.importers.importBrep(str(source)).val()
                        valid(shape, item.get('kind', 'solid') == 'solid')
                        bodies.append(cls._parse_body(item, shape, None).prepared())
                    result.bodies = tuple(bodies)
                    result.path = Path(path)
                    return result
                version = manifest['version']
                files, states = manifest.get('shapes'), manifest.get('states')
                current = manifest.get('current')
                if not isinstance(files, list) or not isinstance(states, list) or not states or len(states) > cls.MAX_STATES or not isinstance(current, int) or not 0 <= current < len(states):
                    raise CadError("Nieprawidłowa struktura projektu.")
                pack = archive.read(manifest.get('pack', 'shapes.pack')) if version >= 3 else None
                metas = manifest.get('metas') or [] if version >= 3 else []
                table = manifest.get('entries') or [] if version >= 3 else []
                if version >= 3 and (not isinstance(metas, list) or not isinstance(table, list)):
                    raise CadError("Nieprawidłowa struktura projektu.")
                cache = {}      # numer geometrii -> (kształt, siatka): wczytywane i siatkowane raz, współdzielone przez wszystkie kroki

                def brep_bytes(number):
                    if version >= 3:
                        offset, size = files[number]
                        if not (isinstance(offset, int) and isinstance(size, int) and 0 <= offset and 0 < size and offset + size <= len(pack)):
                            raise CadError("Nieprawidłowa struktura projektu.")
                        return pack[offset:offset + size]
                    if files[number] != f'shapes/{number}.brep':
                        raise CadError("Nieprawidłowa struktura projektu.")
                    return archive.read(files[number])

                def geometry(number, kind):
                    if not isinstance(number, int) or not 0 <= number < len(files):
                        raise CadError("Nieprawidłowa struktura projektu.")
                    if number not in cache:
                        source = Path(work) / f'{number}.brep'
                        source.write_bytes(brep_bytes(number))
                        shape = cq.importers.importBrep(str(source)).val()
                        if shape is None or shape.wrapped.IsNull() or (kind == 'solid' and not shape.Solids()):      # pełna walidacja (isValid) przy pierwszym pokazaniu stanu
                            raise CadError("Nieprawidłowa geometria w projekcie.")
                        cache[number] = (shape, None)
                    return cache[number]

                def item_of(ref):
                    if version < 3:
                        return ref
                    if not isinstance(ref, int) or not 0 <= ref < len(table):
                        raise CadError("Nieprawidłowa struktura projektu.")
                    item = dict(table[ref])
                    if 'meta' in item:
                        m = item['meta']
                        if not isinstance(m, int) or not 0 <= m < len(metas):
                            raise CadError("Nieprawidłowa struktura projektu.")
                        item['meta'] = metas[m]
                    return item

                virtual = {}       # zapis kompaktowy: numer -> kształt odtworzony z przepisu kroku

                def replayed(state, previous, items):
                    """Kształty kroku zapisanego bez geometrii - wykonanie jego przepisu na poprzednim stanie."""
                    from .history import run_recipe
                    from .kernel import deferred_mesh
                    try:
                        with deferred_mesh():          # potrzebne same kształty
                            result = {b.id: b for b in run_recipe(previous, state['op'], {})}
                    except Exception:
                        result = {}
                    old = {b.id: b for b in previous}
                    missing = False
                    for item in items:
                        ref = item['shape']
                        if isinstance(ref, int) and ref < 0 and ref not in virtual:
                            body = result.get(str(item['id'])) or old.get(str(item['id']))
                            missing = missing or str(item['id']) not in result
                            if body is None:
                                raise CadError("Nie można odtworzyć historii projektu.")
                            virtual[ref] = (body.shape, None)
                    return missing

                def parse(state_list):
                  built = []
                  for state in state_list:
                      ids, bodies = set(), []
                      items = [item_of(ref) for ref in state['bodies']]
                      stale = False
                      if any(isinstance(item.get('shape'), int) and item['shape'] < 0 and item['shape'] not in virtual for item in items):
                          if not built or not isinstance(state.get('op'), dict):
                              raise CadError("Nieprawidłowa struktura projektu.")
                          stale = replayed(state, built[-1][0], items)
                      for item in items:
                          ref = item.get('shape')
                          shape, mesh = virtual[ref] if isinstance(ref, int) and ref < 0 else geometry(ref, item.get('kind', 'solid'))
                          body = cls._parse_body(item, shape, mesh)
                          if body.id in ids:
                              raise CadError("Nieprawidłowa struktura projektu.")
                          ids.add(body.id)
                          bodies.append(body)
                      info = {'label': str(state.get('label', 'Zmiana')), 'icon': str(state.get('icon', 'move'))}
                      if stale:
                          state = dict(state, stale=True, why='Nie udało się odtworzyć tego kroku z przepisu (zapis kompaktowy).')
                      if isinstance(state.get('op'), dict):
                          info['op'] = state['op']
                      if state.get('stale'):
                          info['stale'] = True
                      if state.get('off'):
                          info['off'] = True
                      for key in ('note', 'group', 'why'):
                          if isinstance(state.get(key), str) and state[key]:
                              info[key] = state[key][:80]
                      built.append((tuple(bodies), info))
                  return built

                built = parse(states)
                def parse_constraints(cons):
                    return [dict(b=str(c['b']), bi=int(c['bi']), expr=str(c['expr'])) if 'expr' in c else
                            dict(a=str(c['a']), ai=int(c['ai']), b=str(c['b']), bi=int(c['bi']), k=float(c.get('k', 1.0))) for c in cons if isinstance(c, dict)] if isinstance(cons, list) else []

                result.constraints = parse_constraints(manifest.get('constraints', []))
                variables = manifest.get('variables')
                if isinstance(variables, dict) and variables:       # starsze projekty ze zmiennymi: wyrażenia w krokach zamieniane na liczby
                    from .history import has_expr, resolve, variable_values
                    try:
                        values = variable_values({str(k): str(v) for k, v in variables.items()})
                        built = [(b, dict(inf, op=resolve(inf['op'], values)) if has_expr(inf.get('op')) else inf) for b, inf in built]
                    except Exception:
                        pass
                result._next_revision = 1
                revisions = list(range(1, len(built) + 1))
                result._next_revision = len(built) + 1
                result._undo = [(b, revisions[i], inf) for i, (b, inf) in enumerate(built[:current])]
                result.bodies, result.info = built[current]
                result.bodies = result.meshed(result.bodies)
                result.default_color = parse_color(manifest.get('default_color'))
                objects = manifest.get('objects')
                if isinstance(objects, dict):
                    result.view_state = {k: [str(i) for i in objects.get(k) or ()] for k in ('hidden', 'locked', 'revealed') if objects.get(k)}
                result._revision = result._saved_revision = revisions[current]
                result._redo = [(b, revisions[i], inf) for i, (b, inf) in reversed(list(enumerate(built))[current + 1:])]
                result.path = Path(path)
                return result
        except CadError:
            raise
        except Exception as exc:
            raise CadError("Nie można otworzyć projektu. Plik może być uszkodzony lub mieć inny format.") from exc
