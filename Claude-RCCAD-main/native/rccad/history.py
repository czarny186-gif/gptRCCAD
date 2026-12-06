"""Historia parametryczna: przepisy operacji (JSON), ich ponowne wykonanie na zmienionym stanie i przeliczanie następnych kroków.
Czysta logika bez Qt: studio podaje stany (listy Body), a tu wyliczane są nowe stany po edycji któregoś kroku."""
from __future__ import annotations
from functools import partial
import ast
import json
import re
import math
import operator
import uuid
from dataclasses import replace
import numpy as np
import cadquery as cq
from . import kernel
from . import sketchmeta as sm
from . import sheetmetal as shm
from . import sheetedit as she
from .document import Body
from .perfcache import LRU
import threading
import weakref

# klucz ikony kroku -> ikona paska narzędzi (icons.pixmap('t_' + nazwa)); wartości wspólne dla wszystkich kroków historii
ICONS = {'start': 'history', 'web': 'web', 'sketch': 'sketch', 'extrude': 'extrude', 'cut': 'cut', 'intersect': 'bool', 'bool': 'bool', 'mod': 'mod', 'web': 'web', 'coil': 'coil', 'fastener': 'fastener', 'jar': 'jar', 'offplane': 'offplane',
         'mirror': 'mirror', 'split': 'split', 'pattern': 'pattern', 'move': 'move', 'rotate': 'rotate', 'trash': 'trash', 'file': 'file', 'text': 'text', 'revolve': 'revolve', 'shell': 'shell', 'sweep': 'sweep', 'loft': 'loft', 'sheet': 'sheet', 'flange': 'flange', 'sheetbuild': 'flange', 'sheetmode':'unfold_sheet', 'unfold_sheet':'unfold_sheet', 'fold_sheet':'fold_sheet', 'sheet_sync':'sheet_sync', 'thread': 'thread',
         'ply': 'ply', 'ply_wall': 'ply_wall', 'ply_between': 'ply_between', 'ply_joints': 'ply_joints', 'ply_unfold': 'ply_unfold', 'ply_fold': 'ply_fold', 'tabwall': 'tabwall', 'scale': 'scale', 'color': 'color', 'matchsize': 'matchsize', 'tilt': 'tilt', 'gear': 'gear', 'gear_pair': 'gearpair', 'gear_system': 'gearsys', 'sketch_fillet': 's_sfillet', 'sketch_join': 's_sjoin', 'sketch_mirror': 's_smirror', 'reblend': 'mod', 'enclosure': 'enclosure', 'enc_hole': 'enchole', 'enc_vent': 'encvent', 'enc_rib': 'encrib', 'enc_ext': 'encext', 'enc_part': 'encpart', 'enc_panel': 'encpanel', 'enc_cable': 'enccable', 'enc_opt': 'encopt', 'enc_fit': 'encfit', 'vent': 'vent', 'tex': 'tex', 'enc_regen': 'enclosure', 'enc_mode': 'enclosure', 'enc_convert': 'enclosure', 'twist': 'twist', 'link': 'link'}
# etykieta operacji uruchamianej przez run_operation -> klucz ikony
LABEL_ICONS = {'Tworzenie szkicu': 'sketch', 'Nożyczki': 'sketch', 'Zmiana wymiarów szkicu': 'sketch', 'Wyciągnięcie': 'extrude',
               'Wyciągnięcie (dodaj)': 'extrude', 'Obrót': 'revolve', 'Przeciągnięcie': 'sweep', 'Przeciągnięcie (dodaj)': 'sweep', 'Przeciągnięcie (wytnij)': 'cut', 'Przeciągnięcie (część wspólna)': 'intersect', 'Wyciągnięcie złożone': 'loft', 'Wyciągnięcie złożone (dodaj)': 'loft', 'Wyciągnięcie złożone (wytnij)': 'cut', 'Wyciągnięcie złożone (część wspólna)': 'intersect', 'Obrót (dodaj)': 'revolve', 'Obrót (wytnij)': 'cut', 'Obrót (część wspólna)': 'intersect', 'Wycięcie': 'cut', 'Część wspólna': 'intersect', 'Operacja na bryłach': 'bool',
               'Zaokrąglanie': 'mod', 'Skorupa': 'shell', 'Fazowanie': 'mod', 'Odbicie lustrzane': 'mirror', 'Przecięcie': 'split', 'Szyk': 'pattern', 'Przekształcenie': 'move', 'Dopasowanie': 'mate', 'Wyrównanie': 'align',
               'Wklejanie': 'file', 'Importowanie SVG': 'file', 'Importowanie modelu': 'file', 'Koło zębate': 'gear', 'Układ przekładni': 'gearsys', 'Śruby i nakrętki': 'fastener', 'Pojemnik z gwintem': 'jar', 'Para kół zębatych': 'gearpair',
               'Zaokrąglenie szkicu': 's_sfillet', 'Fazowanie szkicu': 's_sfillet', 'Skręcenie (TWIST)': 'twist',
               'Połączenie szkiców': 's_sjoin', 'Lustro szkicu': 's_smirror', 'Wymiar szkicu': 's_sdim',
               'Zmiana zaokrąglenia': 'mod', 'Zmiana fazy': 'mod', 'Usunięcie zaokrąglenia': 'mod', 'Usunięcie fazy': 'mod', 'Definicja obudowy': 'enclosure', 'Obudowa prostokątna': 'enclosure', 'Obudowa z pokrywą': 'enclosure', 'Obudowa (kształt)': 'enclosure', 'Otwór na element': 'enchole', 'Wentylacja': 'encvent', 'Żebra wzmacniające': 'encrib', 'Mocowania zewnętrzne': 'encext', 'Przegrody wewnętrzne': 'encpart', 'Panel sterowania': 'encpanel', 'Prowadzenie przewodów': 'enccable', 'Optymalizacja obudowy': 'encopt', 'Dopasowanie przestrzenne 3D': 'encfit', 'Wentylacja': 'vent', 'Tekstury geometryczne': 'tex', 'Aktualizacja obudowy': 'enclosure', 'Tryb obudowy': 'enclosure', 'Konwersja obudowy do brył': 'enclosure'}


def _num(value, unit=''):
    try:
        text = f'{float(value):.3f}'.rstrip('0').rstrip('.').replace('.', ',')
    except (TypeError, ValueError):
        return ''
    return text + unit


def step_label(info):
    """Opis kroku do paska historii: podstawowa nazwa i najważniejsze wartości z przepisu (liczone na bieżąco, więc po
    edycji kroku opis od razu pokazuje nowe wartości). Przykłady: „Kołnierz 20 mm, 90°”, „Przesunięcie X +15 mm”."""
    label = str(info.get('label', ''))
    op = info.get('op') if isinstance(info.get('op'), dict) else None
    if not op:
        return label
    kind = op.get('type')
    if kind == 'multi' and op.get('steps'):
        return f"{step_label(dict(info, op=op['steps'][0]))} ×{len(op['steps'])}"
    try:
        if kind == 'extrude' and isinstance(op.get('d1'), (int, float)):
            extra = {'symmetric': ' symetrycznie', 'two': f" + {_num(op.get('d2'), ' mm')}", 'ends': ' (oba końce)'}.get(op.get('dir'), '')
            return f"{label} {_num(op['d1'], ' mm')}{extra}"
        if kind == 'revolve' and isinstance(op.get('angle'), (int, float)):
            return f"{label} {_num(op['angle'], '°')}"
        if kind == 'shell' and isinstance(op.get('thickness'), (int, float)):
            return f"{label} {_num(op['thickness'], ' mm')}"
        if kind == 'mod' and isinstance(op.get('size'), (int, float)):
            return f"{label} {'R ' if op.get('kind') == 'fillet' else ''}{_num(op['size'], ' mm')}"
        if kind == 'sheet' and isinstance(op.get('t'), (int, float)):
            return f"{label} {_num(op['t'], ' mm')}"
        if kind == 'sheetbuild' and op.get('flanges') and label in ('Kołnierz', 'Zawinięcie'):
            last = op['flanges'][-1]
            if last.get('hem'):
                return f"Zawinięcie {_num(last['hem'].get('ret'), ' mm')}"
            return f"Kołnierz {_num(last.get('length'), ' mm')}, {_num(last.get('angle'), '°')}"
        if kind == 'transform' and isinstance(op.get('v'), list):
            parts = [f"{axis} {'+' if v > 0 else ''}{_num(v, ' mm' if op.get('mode') == 'move' else '°')}"
                     for axis, v in zip('XYZ', op['v']) if abs(float(v)) > 1e-9]
            return ('Przesunięcie ' if op.get('mode') == 'move' else 'Obrót ') + (', '.join(parts) or '0')
        if kind == 'split':
            how = {'plane': f"płaszczyzną {op.get('plane', '')}".rstrip(), 'face': 'równolegle do ściany', 'sketch': 'szkicem', 'body': 'bryłą'}.get(op.get('method'), '')
            off = op.get('offset')
            extra = f" {'+' if off > 0 else ''}{_num(off, ' mm')}" if isinstance(off, (int, float)) and abs(off) > 1e-9 and op.get('method') in ('plane', 'face') else ''
            return f"{label} {how}{extra}".strip()
        if kind == 'ply_panel' and isinstance(op.get('t'), (int, float)):
            return f"{label} {_num(op['t'], ' mm')}"
        if kind == 'ply_wall' and isinstance(op.get('h'), (int, float)):
            many = f" ×{len(op.get('edges') or [])}" if len(op.get('edges') or []) > 1 else ''
            return f"{label}{many} {_num(op['h'], ' mm')}"
        if kind == 'ply_between' and int(op.get('count', 1)) > 1:
            return f"{label} ×{int(op['count'])}"
        if kind == 'pattern' and isinstance(op.get('out'), list):
            return f"{label} ×{len(op['out']) + 1}"          # liczba elementów razem z oryginałem
    except Exception:
        return label
    return label


def plane_to_json(plane):
    return plane if isinstance(plane, str) else plane.to_dict()


def plane_from_json(value):
    return value if isinstance(value, str) else kernel.Frame.from_dict(value)


def plane_key(plane):
    """Klucz geometrycznej płaszczyzny (normalna + odsunięcie), niezależny od nazwy ('XY' / ramka), kierunku osi U i zwrotu normalnej:
    szkice w tej samej płaszczyźnie (np. po Dopasowaniu z obrotem) mają ten sam klucz, więc narzędzia szkicu widzą je razem."""
    fr = kernel.frame_of(plane)
    n = np.array(fr.normal, float)
    n = n / (np.linalg.norm(n) or 1.0)
    if n[int(np.argmax(np.abs(n) > np.abs(n).max() - 1e-9))] < 0:
        n = -n
    d = float(n @ np.array(fr.origin, float))
    r = lambda x, k: round(float(x), k) + 0.0
    return ('P', r(n[0], 6), r(n[1], 6), r(n[2], 6), r(d, 4))


def sketch_groups(bodies):
    """Widoczne szkice (bez konstrukcji i punktów) pogrupowane według rzeczywistej płaszczyzny: klucz -> (płaszczyzna, [bryły])."""
    groups = {}
    for b in bodies:
        if b.kind == 'sketch' and b.visible and not b.name.startswith(('Konstrukcja', 'Punkt')):
            plane = kernel.actual_frame(b.shape, b.plane)
            groups.setdefault(plane_key(plane), (plane, []))[1].append(b)
    return groups


def _unit(v):
    v = np.array(v, float)
    return v / np.linalg.norm(v)


def _edge_neighbours(shape):
    """Szybka mapa krawędź -> przylegające ściany (zamiast przeglądania wszystkich ścian dla każdej krawędzi)."""
    return kernel._edge_faces(shape)


def _adjacent_normals(shape, edge=None, vertex_point=None, neighbours=None):
    """Posortowane normalne ścian przylegających do krawędzi (lub wierzchołka): „podpis” elementu niezależny od rozmiaru bryły."""
    out = []
    if edge is not None and neighbours is not None:
        from OCP.TopoDS import TopoDS
        key = neighbours.FindIndex(edge.wrapped)
        faces = []
        for f in (neighbours.FindFromIndex(key) if key else []):
            face = cq.Face(TopoDS.Face_s(f))
            if not any(face.wrapped.IsSame(g.wrapped) for g in faces):
                faces.append(face)
        for face in faces:
            try:
                out.append([round(float(c), 3) for c in face.normalAt(edge.positionAt(.5)).toTuple()])
            except Exception:
                continue
        return sorted(out)
    for face in shape.Faces():
        try:
            if edge is not None:
                if not any(e.isSame(edge) for e in face.Edges()):
                    continue
                n = face.normalAt(edge.positionAt(.5)).toTuple()
            else:
                if not any(float(np.linalg.norm(np.array(v.toTuple()) - vertex_point)) < 1e-6 for v in face.Vertices()):
                    continue
                n = face.normalAt(cq.Vector(*[float(c) for c in vertex_point])).toTuple()
            out.append([round(float(c), 3) for c in n])
        except Exception:
            continue
    return sorted(out)


def _same_normals(a, b, tol=0.05):
    return len(a) == len(b) and all(float(np.linalg.norm(np.array(x) - np.array(y))) < tol for x, y in zip(sorted(a), sorted(b)))


def _scale(shape):
    box = kernel.bounds(shape)
    return max(box.xlen, box.ylen, box.zlen, 1e-6)


def _extent_along(shape, n):
    """(min, max) rzutu wierzchołków bryły na kierunek n."""
    values = [float(np.array(v.toTuple(), float) @ n) for v in shape.Vertices()]
    return (min(values), max(values)) if values else (0.0, 0.0)


def _extreme(shape, face, n):
    """'max' / 'min', gdy ściana leży na skraju bryły w kierunku normalnej (np. górna ściana), inaczej None."""
    if shape is None:
        return None
    lo, hi = _extent_along(shape, n)
    offset = float(np.array(face.Center().toTuple(), float) @ n)
    tol = 1e-6 * max(_scale(shape), 1.0)
    return 'max' if abs(offset - hi) < tol else 'min' if abs(offset - lo) < tol else None


def face_ref(face, normal, point, shape=None):
    c = np.array(face.Center().toTuple(), float)
    n = _unit(normal)
    ref = dict(normal=[float(x) for x in n], point=[float(x) for x in point], centroid=[float(x) for x in c], area=float(face.Area()))
    extreme = _extreme(shape, face, n)
    if extreme:
        ref['extreme'] = extreme      # ściana na skraju bryły (górna / dolna) zostaje na skraju po zmianie rozmiarów
    return ref


def match_face(shape, ref):
    """Płaska ściana bryły odpowiadająca zapisanej: najpierw ta, która nadal zawiera punkt; inaczej najlepiej pasująca
    (ta sama normalna, położenie płaszczyzny, środek i pole), więc krok przeżywa zmianę rozmiaru bryły."""
    n0 = _unit(ref['normal'])
    try:
        return kernel.face_at(shape, n0, ref['point'], curved=True)
    except kernel.CadError:
        pass
    c0, a0, scale = np.array(ref.get('centroid', ref['point']), float), float(ref.get('area', 0.0)), _scale(shape)
    lo, hi = _extent_along(shape, n0)
    want = ref.get('extreme')
    best = None
    for face in shape.Faces():
        if not kernel.is_planar_face(face):
            continue
        fn = np.array(face.normalAt().toTuple(), float)
        if float(fn @ n0) < .999:
            continue
        c = np.array(face.Center().toTuple(), float)
        d = c - c0
        off = abs(float(d @ n0))
        inplane = float(np.linalg.norm(d - float(d @ n0) * n0))
        area = float(face.Area())
        offset = float(c @ n0)
        at = 'max' if abs(offset - hi) < 1e-6 * max(scale, 1.0) else 'min' if abs(offset - lo) < 1e-6 * max(scale, 1.0) else None
        if want:
            # ściana była skrajna: skrajna ściana w tym samym kierunku wygrywa mimo zmiany położenia, nieskrajne dostają karę
            off = 0.0 if at == want else off + scale
        score = off + .25 * inplane + .5 * scale * abs(area - a0) / max(area, a0, 1e-9)
        if best is None or score < best[0]:
            best = (score, face, fn)
    if best is None or best[0] > 1.5 * scale:
        raise kernel.CadError('Ściana użyta w tym kroku już nie istnieje.')
    return best[1], best[2]


_NS = uuid.UUID('6f1c1a52-8b3e-4b77-9d6a-2c1f5e0a7b11')


def stable_id(seed, index):
    """Powtarzalny identyfikator (32 znaki hex) wynikający z ziarna kroku i numeru elementu - przeliczenie historii daje te same id."""
    return uuid.uuid5(_NS, f'{seed}:{index}').hex


def pad_ids(ids, count, seed):
    """Uzupełnia listę identyfikatorów wyników kroku do `count`: z ziarna, jeśli jest (powtarzalnie), inaczej losowo."""
    ids = list(ids)
    return ids + [stable_id(seed, i) if seed else uuid.uuid4().hex for i in range(len(ids), count)]


def new_text_group():
    """Znacznik grupy liter jednego napisu: 24 znaki hex, na pozycji 12 zawsze 'f' (zwykłe identyfikatory uuid4 mają tam '4')."""
    raw = uuid.uuid4().hex[:24]
    return raw[:12] + 'f' + raw[13:]


def text_ids(group, count):
    return [f'{group}{i:08x}' for i in range(count)]


def text_group_of(identifier):
    """Grupa napisu, do której należy szkic o danym identyfikatorze (albo None dla zwykłego szkicu)."""
    return identifier[:24] if isinstance(identifier, str) and len(identifier) == 32 and identifier[12] == 'f' else None


def prepare_sketch_regions(bodies):
    """Prepare regions and exact, unsplit pattern-member references in a worker."""
    prepared=[]
    for key,(plane,members) in sketch_groups(bodies).items():
        faces=_group_regions(plane,members,bodies);wires={}
        for body in members:
            if body.group and isinstance(body.shape,cq.Wire):
                edges=body.shape.Edges();signature=tuple(sorted(e.hashCode() for e in edges))
                wires.setdefault(signature,[]).append((body,edges))
        fast=[]
        for face in faces:
            if face.innerWires():continue
            edges=face.outerWire().Edges();signature=tuple(sorted(e.hashCode() for e in edges))
            owners=[body for body,original in wires.get(signature,()) if all(any(e.isSame(old) for old in original) for e in edges)]
            if len(owners)==1:fast.append((owners[0].group,owners[0].id,face))
        prepared.append((key,plane,[b.id for b in members],faces,fast))
    return prepared


def _group_regions(plane, members, bodies=None):
    """Obszary szkiców w płaszczyźnie. Pojedynczy kształt (np. jeden okrąg) nie przechodzi przez General Fuse - wtedy obszarem jest ściana z jego konturu
    (tak samo jak przy wskazywaniu obszaru w oknie), inaczej przeliczenie historii gubiłoby takie kroki.
    bodies: gdy podane, obszary dzieli też obrys ścian brył leżących w tej płaszczyźnie (szkic wychodzący poza ścianę)."""
    try:
        faces = kernel.regions(plane, [e for b in members for e in b.shape.Edges()], [w for b in members for w in kernel.closed_wires(b.shape)])
    except Exception:
        faces = []
    if not faces:
        for b in members:
            try:
                faces += kernel.profile_faces(b.shape)
            except Exception:
                continue
    if bodies is not None and faces:
        faces = split_on_solids(plane, faces, bodies)
    return faces


def split_on_solids(plane, faces, bodies):
    solids = [b.shape for b in bodies if b.kind == 'solid' and b.visible]
    try:
        return kernel.split_by_faces(faces, kernel.coplanar_faces(plane, solids))
    except Exception:
        return faces


def _inner_point(face):
    """Use an exact interior centroid when possible; mesh only rings/concave faces."""
    if face.geomType()=='PLANE':
        from OCP.BRepClass import BRepClass_FaceClassifier
        from OCP.TopAbs import TopAbs_IN
        from OCP.gp import gp_Pnt
        center=face.Center().toTuple()
        if BRepClass_FaceClassifier(face.wrapped,gp_Pnt(*center),1e-7).State()==TopAbs_IN:
            return np.asarray(center,float)
    vertices,triangles=face.tessellate(.05,.2)
    if not triangles:return np.asarray(face.Center().toTuple(),float)
    return np.mean([np.asarray(vertices[i].toTuple(),float) for i in triangles[0]],axis=0)


_MATERIAL = {}


def material_faces(sketches):
    """Jak _material_faces, z pamięcią wyników dla tych samych kształtów (przy wybieraniu profili jedno kliknięcie pytało
    o materiał każdego szkicu w grupie od nowa)."""
    sketches = list(sketches)
    key = tuple(id(b.shape) for b in sketches)
    hit = _MATERIAL.get(key)
    if hit is not None and all(a is b.shape for a, b in zip(hit[0], sketches)):
        return list(hit[1])
    out = _material_faces(sketches)
    if len(_MATERIAL) > 2048:
        _MATERIAL.clear()
    _MATERIAL[key] = (tuple(b.shape for b in sketches), tuple(out))
    return out


def _material_faces(sketches):
    """Materiał zamkniętych szkiców (np. liter): kontury zagnieżdżone naprzemiennie dodają i odejmują obszar (litera - otwór + wyspa w otworze...),
    a kontury nakładające się bez zagnieżdżenia (częste w glifach, np. k, s, t) łączą się w jedną sumę - nic nie wypada z wyciągnięcia."""
    items = []
    for b in sketches:
        for w in kernel.closed_wires(b.shape):          # szkic połączony: każdy zamknięty obrys osobno
            try:
                face = cq.Face.makeFromWires(w)
                items.append((face, [np.array(v.toTuple(), float) for v in w.Vertices()], float(face.Area())))
            except Exception:
                continue
    if not items:
        return []
    depth = []
    for i, (_, points, area) in enumerate(items):
        depth.append(sum(1 for j, (other, _, other_area) in enumerate(items)
                         if j != i and other_area > area and all(kernel.face_contains(other, p) for p in points)))
    material = None
    for level in sorted(set(depth)):
        faces = [items[i][0] for i in range(len(items)) if depth[i] == level]
        merged = faces[0] if len(faces) == 1 else faces[0].fuse(*faces[1:]).clean()
        if level % 2 == 0:
            material = merged if material is None else material.fuse(merged).clean()
        elif material is not None:
            material = material.cut(merged).clean()
    return list(material.Faces()) if material is not None else []


def material_regions(plane, members):
    """Obszary napisu będące materiałem liter (do wyciągania całego napisu)."""
    return material_faces(members)


def same_face(a, b):
    try:
        ca, cb = np.array(a.Center().toTuple(), float), np.array(b.Center().toTuple(), float)
        return abs(a.Area() - b.Area()) <= 1e-4 * max(a.Area(), 1e-9) and float(np.linalg.norm(ca - cb)) < 1e-3
    except Exception:
        return False


_VERTICES = {}


def _vertex_array(shape):
    """Wierzchołki kształtu jako tablica (N, 3) - liczone raz na kształt."""
    hit = _VERTICES.get(id(shape))
    if hit is not None and hit[0] is shape:
        return hit[1]
    pts = np.array([v.toTuple() for v in shape.Vertices()], float).reshape(-1, 3)
    if len(_VERTICES) > 2048:
        _VERTICES.clear()
    _VERTICES[id(shape)] = (shape, pts)
    return pts


_OUTLINES = {}


def _outline_point(shape):
    """Punkt wewnątrz obrysu zamkniętego szkicu - liczony raz na kształt (wskazywanie pyta o to przy każdym ruchu myszy)."""
    hit = _OUTLINES.get(id(shape))
    if hit is not None and hit[0] is shape:
        return hit[1]
    point = _inner_point(cq.Face.makeFromWires(shape) if not isinstance(shape, cq.Compound) else kernel.profile_faces(shape)[0])
    if len(_OUTLINES) > 2048:
        _OUTLINES.clear()
    _OUTLINES[id(shape)] = (shape, point)
    return point


def coplanar_sketches(face, normal, bodies):
    """Widoczne, zamknięte szkice leżące w płaszczyźnie ściany i wewnątrz niej (np. okrąg lub napis narysowany na ścianie)."""
    n = _unit(normal)
    origin = np.array(face.Center().toTuple(), float)
    out = []
    for b in bodies:
        if b.kind != 'sketch' or not b.visible:
            continue
        try:
            if not kernel.is_closed(b.shape):
                continue
            if bool((np.abs((_vertex_array(b.shape) - origin) @ n) > 1e-4).any()):
                continue
            if kernel.face_contains(face, _outline_point(b.shape)):
                out.append(b)
        except Exception:
            continue
    return out


def _frame_for(face, normal):
    n = _unit(normal)
    helper = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < .9 else np.array([0.0, 1.0, 0.0])
    xdir = _unit(np.cross(helper, n))
    return kernel.Frame(tuple(float(c) for c in face.Center().toTuple()), tuple(float(c) for c in xdir), tuple(float(c) for c in n))


def face_with_holes(face, normal, bodies):
    """Ściana bryły z otworami po zamkniętych szkicach narysowanych na niej (jak obszar wokół okręgu wewnątrz kwadratu):
    zwraca (lista obszarów ściany, szkice-otwory). Bez szkiców na ścianie wynikiem jest sama ściana."""
    sketches = coplanar_sketches(face, normal, bodies)
    if not sketches:
        return [face], []
    try:
        material = material_faces(sketches)
        if material:
            rest = face.cut(*material).clean() if len(material) > 1 else face.cut(material[0]).clean()
            kept = [f for f in rest.Faces() if f.Area() > 1e-6]
            if kept:
                return kept, sketches
    except Exception:
        pass
    return [face], []


def describe_profiles(profiles, bodies=(), merge=True, hidden=()):
    """Przepis na wybrane profile wyciągnięcia (src z Studio) -> lista słowników JSON. Obszar zapamiętuje też szkic-kotwicę
    i przesunięcie względem jego środka, więc podąża za szkicem po zmianie jego wymiarów.
    hidden: obiekty ukryte okiem na liście Obiekty - nie dzielą obszarów (ani ścian) i przepis to zapamiętuje ('ignore')."""
    hidden = sorted(set(hidden))
    if hidden:
        bodies = [b for b in bodies if b.id not in hidden]
        found = _describe(profiles, bodies, merge)
        return [dict(spec, ignore=hidden) if spec.get('k') in ('region', 'face', 'textgroup') else spec for spec in found]
    return _describe(profiles, bodies, merge)


def _describe(profiles, bodies=(), merge=True):
    out = []
    profiles = [p for p in profiles if not p.get('sibling')]      # pozostałe obszary tej samej ściany (wyspy): przepis odtwarza je razem z główną
    owners={b.id:b for b in bodies}
    groups, boxes = None, {}           # liczone raz dla wszystkich profili (przy setkach otworów z szyku to sekundy)
    for src in profiles:
        if src['kind'] == 'surfacetext':
            out.append({'k': 'surfacetext', 'group': src['group']})
        elif src['kind'] == 'surface':
            out.append({'k': 'surface', 'id': src['id']})
        elif src['kind'] == 'sketch':
            out.append({'k': 'sketch', 'id': src['id']})
        elif src['kind'] == 'region':
            center = np.array(src['center'], float)
            face = src.get('face')
            if face is not None:          # pierścień / kształt wklęsły: środek ciężkości leży poza obszarem (np. w otworze) - punkt wewnątrz
                try:
                    if not kernel.face_contains(face, center):
                        center = np.asarray(_inner_point(face), float)
                except Exception:
                    pass
            spec = {'k': 'region', 'plane': plane_to_json(src['plane']), 'center': [float(c) for c in center], 'split': 1}
            owner=owners.get(src.get('source_id'))
            if owner is not None and owner.kind=='sketch':
                box=_operation_bounds(owner.shape)
                lo=np.array([box.xmin,box.ymin,box.zmin]);hi=np.array([box.xmax,box.ymax,box.zmax])
                if np.all(center>=lo-1e-6) and np.all(center<=hi+1e-6):
                    spec['anchor']={'id':owner.id,'offset':[float(v) for v in center-(lo+hi)*.5]}
                    out.append(spec);continue
            if groups is None:
                groups = sketch_groups(bodies)
            group = groups.get(plane_key(src['plane']))
            best = None
            for b in (group[1] if group else []):
                if b.id not in boxes:
                    box = kernel.bounds(b.shape)
                    boxes[b.id] = (np.array((box.xmin, box.ymin, box.zmin)), np.array((box.xmax, box.ymax, box.zmax)))
                lo, hi = boxes[b.id]
                if np.all(center >= lo - 1e-6) and np.all(center <= hi + 1e-6):
                    size = float(np.prod(np.maximum(hi - lo, 1e-6)))
                    if best is None or size < best[0]:
                        best = (size, b.id, center - (lo + hi) / 2)
            if best is not None:
                spec['anchor'] = {'id': best[1], 'offset': [float(c) for c in best[2]]}
            out.append(spec)
        elif src['kind'] == 'cyl':      # ściana walcowa: oś, promień i punkt kliknięcia - odnajdywana po osi i promieniu
            info = src['cyl']
            out.append({'k': 'cyl', 'id': src['id'], 'origin': [float(c) for c in info['origin']], 'axis': [float(c) for c in info['axis']],
                        'radius': float(info['radius']), 'hit': [float(c) for c in src.get('hit', src['center'])], 'outward': int(info['outward'])})
        else:
            owner = next((b for b in bodies if b.id == src.get('id')), None)
            whole = src.get('whole') or src.get('face')
            ref = face_ref(whole, src['normal'], src.get('hit', src['center']), owner.shape if owner is not None else None) if whole is not None else dict(
                normal=[float(c) for c in src['normal']], point=[float(c) for c in src.get('hit', src['center'])])
            out.append(dict(ref, k='face', id=src['id'], **({'holes': True} if src.get('holes') else {})))
    return _merge_text_groups(out, profiles, bodies) if merge else out


def _merge_text_groups(out, profiles, bodies):
    """Gdy wybrano cały materiał napisu (obszary pokrywają go w całości), krok zapamiętuje „cały napis”: po zmianie treści obejmie też nowe litery."""
    picked = {}
    for n, spec in enumerate(out):
        group = text_group_of((spec.get('anchor') or {}).get('id')) if spec['k'] == 'region' else None
        if group:
            picked.setdefault((group, json.dumps(spec['plane'], sort_keys=True)), []).append(n)
    drop, extra = set(), []
    for (group, _), numbers in picked.items():
        spec = out[numbers[0]]
        try:
            plane = plane_from_json(spec['plane'])
            found = sketch_groups(bodies).get(plane_key(plane))
            members = [b for b in (found[1] if found else []) if text_group_of(b.id) == group]
            material = material_faces(members) if members else []
            total = sum(f.Area() for f in material)
            inside = [n for n in numbers if profiles[n].get('face') is not None
                      and any(kernel.face_contains(m, _inner_point(profiles[n]['face'])) for m in material)]
            covered = sum(profiles[n]['face'].Area() for n in inside)
            if material and covered >= 0.995 * total:
                drop |= set(inside)
                extra.append({'k': 'textgroup', 'group': group, 'plane': spec['plane']})
        except Exception:
            continue
    return [x for n, x in enumerate(out) if n not in drop] + extra


def match_cylinder(shape, spec):
    """Ściana walcowa bryły odpowiadająca zapisanej: ta sama oś (kierunek i położenie) i strona materiału; przy kilku -
    najbliższy promień, a potem najbliższa klikniętemu punktowi."""
    axis, origin = _unit(spec['axis']), np.array(spec['origin'], float)
    hit = np.array(spec['hit'], float)
    best = None
    for face in shape.Faces():
        if face.geomType() != 'CYLINDER':
            continue
        try:
            info = kernel.cylinder_info(face, shape)
        except Exception:
            continue
        if abs(abs(float(info['axis'] @ axis)) - 1) > 1e-6 or info['outward'] != int(spec.get('outward', info['outward'])):
            continue
        d = info['origin'] - origin
        if np.linalg.norm(d - float(d @ axis) * axis) > 1e-4 * max(1.0, _scale(shape)):
            continue
        score = (abs(info['radius'] - float(spec['radius'])), float(face.distance(cq.Vertex.makeVertex(*hit))))
        if best is None or score < best[0]:
            best = (score, face, info)
    if best is None:
        raise kernel.CadError('Ściana walcowa użyta w tym kroku już nie istnieje.')
    return best[1], best[2]


def resolve_profile(bodies, spec):
    """Odtwarza profil (wire, normal, plane, face) w podanym stanie albo rzuca CadError."""
    if spec.get('ignore'):                 # obiekty ukryte przy wyborze profilu nie dzielą obszarów ani ścian
        ignore = set(spec['ignore'])
        bodies = [b for b in bodies if b.id not in ignore]
    by_id = {b.id: b for b in bodies}
    if spec['k'] == 'surface':
        body = by_id.get(spec['id'])
        if body is None or body.kind != 'sketch' or not (body.meta or {}).get('surface'):
            raise kernel.CadError('Szkic powierzchniowy nie istnieje.')
        target = by_id.get(body.meta['surface']['target'])
        if target is None or target.kind != 'solid':
            raise kernel.CadError('Bryła pod szkicem powierzchniowym nie istnieje.')
        face = profile_face(body.shape)
        if face is None:
            raise kernel.CadError('Szkic powierzchniowy musi być zamknięty.')
        return dict(face=face, wire=face.outerWire(), normal=tuple(body.meta['surface']['normal']),
                    plane=body.plane, surface=body.meta['surface'], target_shape=target.shape)
    if spec['k'] == 'cyl':
        body = by_id.get(spec['id'])
        if body is None or body.kind != 'solid':
            raise kernel.CadError('Bryła użyta w tym kroku już nie istnieje.')
        face, info = match_cylinder(body.shape, spec)
        normal = kernel.cylinder_normal(info, spec['hit'])
        return dict(wire=None, normal=tuple(float(c) for c in normal), plane=None, face=face, cyl=info)
    if spec['k'] == 'sketch':
        body = by_id.get(spec['id'])
        if body is None or body.kind != 'sketch':
            raise kernel.CadError('Szkic użyty w tym kroku już nie istnieje.')
        frame = kernel.frame_of(body.plane)
        normal = kernel.profile_normal(body.shape, frame.normal)
        tilted = abs(float(np.dot(normal, frame.normal))) < 1 - 1e-6
        return dict(wire=body.shape, normal=tuple(float(c) for c in normal), plane=None if tilted else body.plane, face=None)
    if spec['k'] == 'region':
        plane = plane_from_json(spec['plane'])
        groups = sketch_groups(bodies)
        group = groups.get(plane_key(plane))
        anchor = spec.get('anchor')
        owner = by_id.get(anchor['id']) if anchor else None
        if owner is not None and owner.kind == 'sketch' and (group is None or not any(b.id == owner.id for b in group[1])):
            group = groups.get(plane_key(owner.plane)) or group      # szkic-kotwica przeszedł za ścianą (np. niższa bryła)
        if group is None:
            raise kernel.CadError('Brak szkiców w płaszczyźnie tego kroku.')
        plane, members = group
        faces = _group_regions(plane, members, bodies if spec.get('split') else None)   # nowe kroki: obszar podzielony obrysem ściany
        if not faces:
            raise kernel.CadError('Szkic nie tworzy już zamkniętego obszaru.')
        center = np.array(spec['center'], float)
        anchor = spec.get('anchor')
        if anchor and anchor['id'] in by_id and by_id[anchor['id']].kind == 'sketch':      # obszar podąża za szkicem-kotwicą
            box = kernel.bounds(by_id[anchor['id']].shape)
            center = np.array((box.center.toTuple()), float) + np.array(anchor['offset'], float)
        inside = [f for f in faces if kernel.face_contains(f, center)]
        face = min(inside or faces, key=lambda f: float(np.linalg.norm(np.array(f.Center().toTuple()) - center)) if not inside else float(f.Area()))
        return dict(wire=face.outerWire(), normal=tuple(kernel.frame_of(plane).normal), plane=plane, face=face)
    body = by_id.get(spec['id'])
    if body is None or body.kind != 'solid':
        raise kernel.CadError('Bryła użyta w tym kroku już nie istnieje.')
    face, normal = match_face(body.shape, spec)
    if spec.get('holes'):      # szkice narysowane na ścianie (okrąg, napis...) tworzą w niej otwory, tak jak przy obszarach szkicu
        regions, sketches = face_with_holes(face, normal, bodies)
        if sketches:
            point = spec['point']
            sub = next((r for r in regions if kernel.face_contains(r, point)), None) or max(regions, key=lambda r: r.Area())
            return dict(wire=sub.outerWire(), normal=tuple(float(c) for c in normal), plane=None, face=sub, spent=[b.id for b in sketches])
    return dict(wire=face.outerWire(), normal=tuple(float(c) for c in normal), plane=None, face=face)


def resolve_profiles(bodies, spec):
    """Lista profili dla jednej pozycji przepisu (napis = wszystkie jego obszary, reszta = jeden profil)."""
    if spec.get('ignore'):                 # obiekty ukryte przy wyborze profilu nie dzielą obszarów ani ścian
        ignore = set(spec['ignore'])
        bodies = [b for b in bodies if b.id not in ignore]
    if spec['k'] == 'surfacetext':
        members = [b for b in bodies if b.kind == 'sketch' and text_group_of(b.id) == spec['group'] and (b.meta or {}).get('surface')]
        if not members:
            raise kernel.CadError('Napis na powierzchni już nie istnieje.')
        surface = members[0].meta['surface']
        target = next((b for b in bodies if b.id == surface['target'] and b.kind == 'solid'), None)
        if target is None:
            raise kernel.CadError('Bryła pod napisem już nie istnieje.')
        faces = material_faces(members)
        if not faces:
            raise kernel.CadError('Napis nie tworzy zamkniętego obszaru.')
        return [dict(face=f, wire=f.outerWire(), normal=tuple(surface['normal']), plane=members[0].plane,
                     surface=surface, target_shape=target.shape) for f in faces]
    if spec['k'] == 'face' and spec.get('holes'):      # ściana z otworami po szkicach: cały jej materiał, także wyspy (wnętrza liter o, a, d, p...)
        body = next((b for b in bodies if b.id == spec['id']), None)
        if body is not None and body.kind == 'solid':
            face, normal = match_face(body.shape, spec)
            regions, sketches = face_with_holes(face, normal, bodies)
            if sketches:
                n = tuple(float(c) for c in normal)
                return [dict(wire=r.outerWire(), normal=n, plane=None, face=r, spent=[b.id for b in sketches]) for r in regions]
    if spec['k'] != 'textgroup':
        src = resolve_profile(bodies, spec)
        if spec['k'] == 'sketch' and isinstance(src.get('wire'), cq.Compound):     # szkic połączony z kilku kształtów: każdy obszar osobno
            faces = kernel.profile_faces(src['wire']) if kernel.is_closed(src['wire']) else []
            if not faces:
                raise kernel.CadError('Połączony szkic nie tworzy zamkniętych obszarów - zamknij wszystkie kształty.')
            return [dict(src, face=f, wire=f.outerWire()) for f in faces]
        return [src]
    plane = plane_from_json(spec['plane'])
    groups = sketch_groups(bodies)
    found = groups.get(plane_key(plane))
    members = [b for b in (found[1] if found else []) if text_group_of(b.id) == spec['group']]
    if not members:          # napis przeniesiony razem ze ścianą (np. wyższa bryła): szukany po grupie, na nowej płaszczyźnie
        for other in groups.values():
            members = [b for b in other[1] if text_group_of(b.id) == spec['group']]
            if members:
                found = other
                break
    if not members:
        raise kernel.CadError('Napis użyty w tym kroku już nie istnieje.')
    faces = material_regions(found[0], members)
    if not faces:
        raise kernel.CadError('Napis nie tworzy już zamkniętych obszarów.')
    return [dict(wire=f.outerWire(), normal=tuple(kernel.frame_of(found[0]).normal), plane=found[0], face=f) for f in faces]


def make_tool(src, d1, d2, mode, operation='join'):
    if src.get('surface'):
        return kernel.surface_stamp_tool(src['target_shape'], src['face'], src['normal'], d1, operation, origin=kernel.plane_origin(src.get('plane')))
    if src.get('cyl') is not None:          # ściana walcowa: pierścień zmieniający promień (kierunek obustronny nie ma sensu)
        return kernel.cylinder_offset_tool(src['cyl'], d1)
    face, wire, normal, plane = src['face'], src['wire'], src['normal'], src['plane']
    if face is not None:
        face = kernel.sample_face(face)          # kontury z obrazu (ciężkie splajny) jako łamane - Boolean szybki i stabilny
        return kernel.extrude_face(face, normal, d1, d2 if mode == 'two' else 0.0, mode == 'symmetric')
    if isinstance(wire, cq.Wire):
        wire = kernel.sample_wire(wire)
    if mode == 'two':
        return kernel.extrude_dir(wire, normal, d1, d2)
    if plane is not None:
        return kernel.extrude(wire, plane, d1, mode == 'symmetric')
    return kernel.extrude_dir(wire, normal, d1, 0.0, mode == 'symmetric')


def opposite_profile(bodies, src):
    """Wyciąganie „Na obu końcach”: przeciwległa płaska ściana tej samej bryły (np. spód sześcianu dla wskazanej góry).
    Szuka ściany o przeciwnej normalnej, w którą trafia prosta poprowadzona przez wnętrze profilu na wskroś bryły (najbliższa taka ściana),
    i zwraca (profil przesunięty na tę ścianę, normalna na zewnątrz przeciwległej ściany, znak: +1 gdy normalna profilu wychodzi z bryły)."""
    n = np.asarray(src['normal'], float)
    n = n / max(np.linalg.norm(n), 1e-12)
    face = src.get('face')
    if face is None:
        face = profile_face(src['wire'])
    if face is None:
        raise kernel.CadError('Profil musi być zamknięty.')
    p = _inner_point(face)
    solids = [b for b in bodies if b.kind == 'solid' and (src.get('kind') != 'face' or src.get('id') is None or b.id == src.get('id'))]
    eps = 1e-3
    best = None
    for out, sign in ((n, 1.0), (-n, -1.0)):         # szkic może mieć normalną skierowaną do wnętrza bryły
        for b in solids:
            try:
                if kernel.point_state(b.shape, p - out * eps) != 'in':
                    continue
            except Exception:
                continue
            for f in b.shape.Faces():
                try:
                    if not kernel.is_planar_face(f):
                        continue
                    fc = np.array(f.Center().toTuple(), float)
                    fn = np.array(f.normalAt(f.Center()).toTuple(), float)
                    if float(np.dot(fn, out)) > -1 + 1e-6:
                        continue
                    h = float(np.dot(p - fc, out))
                    if h <= 1e-4 or (best is not None and h >= best[0]):
                        continue
                    if not kernel.face_contains(f, p - out * h) or kernel.point_state(b.shape, p - out * (h / 2)) != 'in':
                        continue
                    best = (h, out, sign)
                except Exception:
                    continue
        if best is not None:
            break
    if best is None:
        raise kernel.CadError('Na obu końcach: nie znaleziono przeciwległej płaskiej ściany bryły dla wybranego profilu.')
    h, out, sign = best
    moved = face.translate(cq.Vector(*[float(c) for c in -out * h]))
    return moved, -out, sign


def opposite_tool(bodies, src, d1):
    """Narzędzie dla przeciwległej ściany: ta sama odległość, kierunek odbity (wyciągnięcie na zewnątrz albo wycięcie do środka)."""
    moved, normal, sign = opposite_profile(bodies, src)
    return kernel.extrude_face(moved, normal, float(d1) * sign)


def split_parts(bodies, only=None):
    """Bryła, która po wycięciu rozpadła się na części bez wspólnych styków, staje się osobnymi bryłami (największa zachowuje identyfikator,
    pozostałe dostają powtarzalne - przeliczenie historii daje te same obiekty). Dopiero Połącz skleja je z powrotem."""
    out = []
    for b in bodies:
        solids = b.shape.Solids() if (b.kind == 'solid' and (only is None or b.id in only)) else []
        if len(solids) < 2:
            out.append(b)
            continue
        for n, part in enumerate(sorted(solids, key=lambda s: -s.Volume())):
            out.append(b.changed(part) if n == 0 else Body(f'{b.name} — część {n + 1}', part, 'solid', b.plane, id=stable_id(f'{b.id}:part', n), color=b.color).prepared())
    return out


def extrusion_receivers(bodies,profiles,side,target=None):
    """Explicit endpoint scope for up-to-element unions; height is independent."""
    solids=[b for b in bodies if b.kind=='solid']
    if side=='target':
        if not any(b.id==target for b in solids):raise kernel.CadError('Wskaż bryłę docelową, z którą wyciągnięcie ma się połączyć.')
        return [target]
    chosen=set()
    for src in profiles:
        direct=next((b for b in solids if b.id==src.get('id')),None)
        if direct is not None:chosen.add(direct.id);continue
        face=src.get('face') or profile_face(src['wire'])
        point=_inner_point(face) if face is not None else np.array(src['center'],float)
        found=[b.id for b in solids if kernel.point_state(b.shape,point)!='out']
        if len(found)>1:raise kernel.CadError('Profil leży na kilku bryłach. Wskaż ścianę bryły początkowej albo wybierz połączenie z docelową.')
        chosen.update(found)
    if not chosen:raise kernel.CadError('Profil nie leży na bryle początkowej. Wybierz ścianę bryły albo połączenie z bryłą docelową.')
    return [b.id for b in solids if b.id in chosen]


def _prism_info(tool):
    """(normalna, dolny koniec, górny koniec, dolna ściana) gdy narzędzie jest prostym graniastosłupem (ściana płaska przesunięta
    wzdłuż normalnej), inaczej None."""
    try:
        volume = float(tool.Volume())
        if volume <= 1e-9:
            return None
        planar = sorted((f for f in tool.Faces() if f.geomType() == 'PLANE'), key=lambda f: -f.Area())[:3]
        points = None
        for face in planar:
            n = np.array(face.normalAt().toTuple(), float)
            n /= np.linalg.norm(n)
            if points is None:
                points = np.array([v.toTuple() for v in tool.Vertices()], float)
            heights = points @ n
            lo, hi = float(heights.min()), float(heights.max())
            if hi - lo < 1e-6 or abs(volume - float(face.Area()) * (hi - lo)) > 1e-5 * volume:
                continue
            if n[np.argmax(np.abs(n))] < 0:
                n = -n
                lo, hi = -hi, -lo
            base = [f for f in tool.Faces() if f.geomType() == 'PLANE' and abs(float(np.dot(f.Center().toTuple(), n)) - lo) < 1e-6
                    and abs(abs(np.dot(f.normalAt().toTuple(), n)) - 1) < 1e-6]
            if len(base) != 1:
                continue
            return n, lo, hi, base[0]
    except Exception:
        return None
    return None


def _precise_area(face, eps=1e-9):
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(face.wrapped, props, eps)
    return float(props.Mass())


def _precise_volume(solid, eps=1e-9):
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(solid.wrapped, props, eps)
    return float(props.Mass())


def _tool_signature(tool):
    """Odcisk bryły (objętość, środek masy, prostopadłościan otaczający) do wykrycia narzędzi zdublowanych."""
    box = tool.BoundingBox()
    c = tool.Center()
    q = lambda v: round(float(v) / 1e-5)
    return (q(tool.Volume()), q(c.x), q(c.y), q(c.z), q(box.xmin), q(box.ymin), q(box.zmin), q(box.xmax), q(box.ymax), q(box.zmax),
            len(tool.Faces()))


def _union_faces(caps):
    """Suma płaskich ścian jednej płaszczyzny jako ściany bez wewnętrznych podziałów. Krawędzie zostają dokładnie takie, jakie
    dało przecięcie (bez upraszczania krzywych - porządkowanie ścian potrafi zmienić krzywe liter): z kawałków po sumie brane są
    tylko krawędzie brzegu (należące do jednego kawałka), z nich obwody, a obwody zagnieżdżone stają się otworami."""
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    pieces = caps[0].fuse(*caps[1:])
    faces = pieces.Faces()
    if len(faces) < 2:
        return faces
    edge_faces = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(pieces.wrapped, TopAbs_EDGE, TopAbs_FACE, edge_faces)
    border = []
    for k in range(1, edge_faces.Extent() + 1):
        if edge_faces.FindFromIndex(k).Size() == 1:
            border.append(cq.Edge(edge_faces.FindKey(k)))
    if len(border) == sum(len(f.Edges()) for f in faces):
        return faces            # kawałki się nie stykają - zostają bez zmian
    wires = [w for w in cq.Wire.combine(border, tol=1e-7) if w.IsClosed()]
    if not wires:
        return None
    loops = []
    for w in wires:
        f = cq.Face.makeFromWires(w)
        loops.append((abs(float(f.Area())), w, f, np.array(w.Edges()[0].positionAt(0.5).toTuple(), float)))
    loops.sort(key=lambda x: -x[0])
    depth = [sum(1 for j in range(i) if kernel.face_contains(loops[j][2], loops[i][3])) for i in range(len(loops))]
    out = []
    for i, (area, wire, face, _) in enumerate(loops):
        if depth[i] % 2:
            continue
        holes = [loops[j][1] for j in range(i + 1, len(loops)) if depth[j] == depth[i] + 1 and kernel.face_contains(face, loops[j][3])]
        made = cq.Face.makeFromWires(wire, holes)
        if not made.isValid():
            return None
        out.append(made)
    return out


def merge_prism_tools(tools):
    """Przygotowanie wielu narzędzi do jednej operacji logicznej, bez zmiany wyniku:
    1. narzędzia zdublowane (ten sam profil wybrany dwa razy - np. obszar i cały szkic) zostają raz;
    2. narzędzia o tym samym kierunku i wysokości (profile jednego szkicu, także zagnieżdżone i nakładające się) łączą się
       najpierw płasko - suma przekrojów z niezmienionymi krawędziami - i są wyciągane jako kilka brył. Suma graniastosłupów to
       graniastosłup sumy przekrojów, więc wynik jest ten sam, a przy setkach profili nie ma porównań każdej bryły z każdą.
    Wynik płaskiej sumy jest sprawdzany (poprawność ścian, pokrycie każdego przekroju, pole); gdy coś się nie zgadza, ta grupa
    zostaje w postaci oryginalnej."""
    tools = list(tools)
    seen, unique = set(), []
    for t in tools:
        try:
            key = _tool_signature(t)
        except Exception:
            unique.append(t)
            continue
        if key in seen:
            continue
        seen.add(key)
        unique.append(t)
    tools = unique
    infos = [_prism_info(t) for t in tools]
    groups = {}
    for i, info in enumerate(infos):
        if info is None:
            continue
        n, lo, hi, _ = info
        groups.setdefault((tuple(np.round(n, 6)), round(lo, 5), round(hi, 5)), []).append(i)
    merged, drop = [], set()
    for key, members in groups.items():
        if len(members) < 2:
            continue
        n, lo, hi = np.array(key[0]), infos[members[0]][1], infos[members[0]][2]
        h = hi - lo
        caps = [infos[i][3] for i in members]
        try:
            faces = _union_faces(caps)
            if not faces or not all(f.isValid() for f in faces):
                continue
            total = sum(float(f.Area()) for f in faces)
            if total > sum(float(c.Area()) for c in caps) * (1 + 1e-6) or total < max(float(c.Area()) for c in caps) * (1 - 1e-6):
                continue
            union = faces[0] if len(faces) == 1 else cq.Compound.makeCompound(faces)
            if any(sum(float(f.Area()) for f in c.cut(union).Faces()) > 1e-6 * float(c.Area()) for c in caps):
                continue        # któryś przekrój nie jest w całości w sumie
            solids = [cq.Solid.extrudeLinear(f, cq.Vector(*[float(c) for c in n * h])) for f in faces]
            if any(not s.isValid() for s in solids):
                continue
        except Exception:
            continue
        merged += solids
        drop |= set(members)
    return [t for i, t in enumerate(tools) if i not in drop] + merged


def combine(existing, tools, op, spent=(), ids=(), name='Wyciągnięcie', skip=(), folder='', only=None):
    """Nowe bryły albo operacja logiczna narzędzi z bryłami; użyte szkice wygasają.
    skip: bryły, których operacja nie zmienia (bryła wskazana tylko jako wysokość przy wyciąganiu do elementu, bryły ukryte na liście obiektów).
    folder: grupa na liście obiektów dla kilku nowych brył naraz (napis, szyk szkiców).
    only: jawna lista odbiorców operacji (None zachowuje dotychczasowy zakres)."""
    skip = set(skip or ())
    if only is not None:
        allowed=set(only)
        skip.update(b.id for b in existing if b.id not in allowed)
    fade = lambda bodies: [replace(b, visible=False) if b.id in spent else b for b in bodies]
    if op == 'new':
        ids2 = pad_ids(ids, len(tools), list(ids)[0] if ids else None)
        group = folder if len(tools) > 1 else ''
        return fade([*existing, *prepared_many(Body(name, t, id=ids2[i], folder=group) for i, t in enumerate(tools))])
    if op in ('cut', 'join') and len(tools) >= 4:
        try:
            tools = merge_prism_tools(tools)
        except Exception:
            pass
    if op in ('cut', 'join') and len(tools) > 1:
        batched = _combine_batched(existing, tools, op, skip)
        if batched is not None:
            bodies, used, touched = batched
            if not used:
                raise kernel.CadError('Nie ma bryły, z którą można wykonać tę operację. Profil musi dotykać bryły lub ją przecinać.')
            return fade(split_parts(bodies, touched) if op != 'join' else bodies)
    bodies, used, touched, failure = list(existing), False, set(), None
    for tool in tools:
        box = kernel.bounds(tool)
        for i, b in enumerate(bodies):
            if b.kind != 'solid' or b.id in skip:
                continue
            other = kernel.bounds(b.shape)
            if not _boxes_touch(box, other):
                continue
            try:
                bodies[i] = _boolean_changed(b, {'join': 'union', 'cut': 'subtract', 'intersect': 'intersect'}[op], [tool])
                used = True
                touched.add(b.id)
            except kernel.CadError as exc:
                if op == 'cut' and _swallowed(b.shape, tool):
                    bodies[i] = None        # bryła leży w całości w wycinanym obszarze: wycięcie ją usuwa
                    used = True
                else:
                    failure = failure or exc
                continue
        bodies = [b for b in bodies if b is not None]
    if not used and failure is not None:      # narzędzie dotykało bryły, ale operacja się nie powiodła: prawdziwy powód zamiast „nie ma bryły”
        raise kernel.CadError(f'Operacji nie udało się wykonać na dotykającej bryle: {failure}')
    if not used:
        raise kernel.CadError('Nie ma bryły, z którą można wykonać tę operację. Profil musi dotykać bryły lub ją przecinać.')
    return fade(split_parts(bodies, touched) if op != 'join' else bodies)


def combine_makers(existing,makers,op,spent=(),ids=(),name='Wyciągnięcie',skip=(),folder='',only=None):
    """Build exact tools and perform one batched Boolean in the same worker.

    Send planar profiles, not hundreds of completed BREP solids, across processes.
    Every tool and the resulting solid still pass the normal CAD validation.
    """
    try:
        result = combine(existing,[make() for make in makers],op,spent,ids,name,skip,folder,only)
        error = None if op != 'cut' or _volume_changed(existing, result) else kernel.CadError('')
    except kernel.CadError as exc:
        result, error = None, exc
    if error is None:
        return result
    flipped = _flipped_makers(makers) if op == 'cut' and (not str(error) or _NO_BODY in str(error)) else None
    if flipped is not None:      # wycięcie w jedną stronę trafiło w pustkę (albo nic nie zabrało), a w drugą wchodzi w bryłę: wycinamy w stronę bryły
        try:
            second = combine(existing,[make() for make in flipped],op,spent,ids,name,skip,folder,only)
            if _volume_changed(existing, second):
                return second
        except kernel.CadError:
            pass
    if result is not None:
        return result
    raise error


def _volume_changed(before, after):
    """Czy operacja zmieniła objętość którejkolwiek bryły (wycięcie, które niczego nie zabrało, jest podejrzane)."""
    try:
        old = {b.id: b.shape.Volume() for b in before if b.kind == 'solid'}
        new = {b.id: b.shape.Volume() for b in after if b.kind == 'solid'}
        return set(old) != set(new) or any(abs(old[i] - new[i]) > 1e-6 * max(1.0, old[i]) for i in old)
    except Exception:
        return True


_NO_BODY = 'Nie ma bryły, z którą'


def _flipped_makers(makers):
    """Te same narzędzia z odwróconym kierunkiem wyciągnięcia (pierwsza odległość z przeciwnym znakiem); None, gdy się nie da."""
    out = []
    for make in makers:
        func, args = getattr(make, 'func', None), getattr(make, 'args', ())
        if func not in (kernel.extrude, kernel.extrude_face, kernel.extrude_dir) or len(args) < 3 or not isinstance(args[2], (int, float)):
            return None
        out.append(partial(func, *args[:2], -float(args[2]), *args[3:], **make.keywords))
    return out


def _remote_bodies(module, name, bodies, args, kwargs):
    """W procesie liczącym: funkcja (bryły, *args) -> lista brył. Bryły, których kształt się nie zmienił, wracają bez
    geometrii (tylko nazwa, widoczność, opis), więc przesyłane są wyłącznie nowe kształty z gotowymi siatkami."""
    import importlib
    function = getattr(importlib.import_module(module), name)
    result = function(list(bodies), *args, **kwargs)
    extra = None
    if isinstance(result, tuple):
        result, extra = result
    sources = {id(b.shape): b.id for b in bodies}
    packed = []
    for b in result:
        source = sources.get(id(b.shape))
        if source is not None:
            packed.append(('keep', source, dict(id=b.id, name=b.name, kind=b.kind, plane=b.plane, visible=b.visible, meta=b.meta, group=b.group, folder=b.folder, threads=b.threads, color=b.color, source=b.source)))
        else:
            packed.append(('body', b))
    return packed, extra


_BODY_TOKENS=LRU(max_entries=2048)
_REMOTE_SHAPES=LRU(128*1024*1024,max_entries=2048)
_TOKEN_LOCK=threading.Lock()


def _body_packet(body,include=False):
    with _TOKEN_LOCK:
        cached=_BODY_TOKENS.get(id(body.shape))
        if cached is None or cached[0]() is not body.shape:
            cached=(weakref.ref(body.shape),uuid.uuid4().hex);_BODY_TOKENS[id(body.shape)]=cached
        token=cached[1]
    fields={k:v for k,v in body.__dict__.items() if k not in ('shape','mesh')}
    return fields,token,kernel._brep_bytes(body.shape) if include else None


def _remote_cached_bodies(module,name,packets,args,kwargs):
    """Missing shapes are requested before running any operation (safe retry)."""
    bodies=[];missing=[]
    for fields,token,raw in packets:
        cached=_REMOTE_SHAPES.get(token)
        if raw is not None:
            cached=(raw,kernel._from_brep(raw));_REMOTE_SHAPES[token]=cached
        if cached is None:missing.append(token)
        else:bodies.append(Body(shape=cached[1],**fields))
    if missing:return 'missing',missing
    packed,extra=_remote_bodies(module,name,bodies,args,kwargs)
    return 'result',packed,extra


_OP_BOUNDS=LRU(max_entries=2048)


def _operation_bounds(shape):
    cached=_OP_BOUNDS.get(id(shape))
    if cached is not None and cached[0]() is shape:return cached[1]
    box=kernel.bounds(shape);_OP_BOUNDS[id(shape)]=(weakref.ref(shape),box)
    return box


def _combine_scope(existing,args,kwargs):
    """Conservative Boolean bounds filter; preserve untouched bodies in the caller."""
    import inspect
    values=inspect.signature(combine).bind(existing,*args,**kwargs);values.apply_defaults();v=values.arguments
    tools=v['tools'];skip=set(v['skip'] or ());only=None if v['only'] is None else set(v['only'])
    boxes=[_operation_bounds(t) for t in tools]
    active=[]
    if v['op']!='new':
        for body in existing:
            if body.kind!='solid' or body.id in skip or (only is not None and body.id not in only):continue
            box=_operation_bounds(body.shape)
            if any(_boxes_touch(box,other) for other in boxes):active.append(body)
    return active,set(v['spent'])


def offloaded(function, existing, *args, **kwargs):
    """Run operations with persistent worker shapes; Booleans send only possible recipients."""
    from . import workers
    existing=list(existing)
    if workers.ready():
        scoped=function is combine
        active,spent=_combine_scope(existing,args,kwargs) if scoped else (existing,set())
        packets=[_body_packet(b) for b in active]
        try:
            answer=workers.call_affine(('body-operations',),_remote_cached_bodies,function.__module__,function.__name__,packets,args,kwargs)
            if answer[0]=='missing':
                missing=set(answer[1]);packets=[_body_packet(b,packet[1] in missing) for b,packet in zip(active,packets)]
                answer=workers.call_affine(('body-operations',),_remote_cached_bodies,function.__module__,function.__name__,packets,args,kwargs)
            if answer[0]!='result':raise workers.Unavailable()
            _,packed,extra=answer
            originals={b.id:b for b in active};out=[]
            for item in packed:
                out.append(replace(originals[item[1]],**item[2]) if item[0]=='keep' else item[1])
            if scoped:
                active_ids=set(originals);groups={};tail=[];anchor=None
                for value in out:
                    if value.id in active_ids:anchor=value.id
                    if anchor is None:tail.append(value)
                    else:groups.setdefault(anchor,[]).append(value)
                result=[]
                for body in existing:
                    values=groups.get(body.id,[]) if body.id in active_ids else [body]
                    result.extend(replace(value,visible=False) if value.id in spent else value for value in values)
                out=[*result,*tail]
            return (out,extra) if extra is not None else out
        except workers.Unavailable:pass
    return function(existing,*args,**kwargs)


def shape_job(module, name, args, solid=True):
    """W procesie liczącym: funkcja kernela zwracająca kształt + siatka do wyświetlania."""
    import importlib
    shape = getattr(importlib.import_module(module), name)(*args)
    return shape, kernel.display_mesh(shape, coarse=kernel.heavy(shape))


def blend_timeout(shape):
    """Limit czasu jednego zaokrąglenia / fazy w procesie liczącym (OpenCascade potrafi się zapętlić w algorytmie
    fazy przy niektórych zestawach krawędzi): 45 s + 30 ms na krawędź bryły."""
    try:
        return 45.0 + .03 * len(shape.Edges())
    except Exception:
        return 120.0


HUNG_MESSAGE = ('OpenCascade nie zakończył obliczeń w {t:.0f} s (algorytm zaokrąglenia / fazy zapętlił się dla tego zestawu '
                'krawędzi) - obliczenia przerwano, model bez zmian. Zmień wartość albo zaznacz mniej krawędzi naraz.')


CRASH_MESSAGE = ('OpenCascade przerwał obliczenia awarią procesu liczącego dla tego zestawu krawędzi - model bez zmian, '
                 'program działa dalej. Zmień wartość albo zaznacz mniej krawędzi naraz.')


def offloaded_guarded(shape, function, *args):
    """(kształt, siatka) funkcji zaokrąglenia / fazy w procesie liczącym z limitem czasu zależnym od bryły; po
    zawieszeniu - CadError (bez liczenia w oknie). Bez procesów - tutaj."""
    from . import workers
    if workers.ready():
        t = blend_timeout(shape)
        try:
            return workers.call_guarded(None, shape_job, function.__module__, function.__name__, args, timeout=t)
        except workers.Crashed as exc:
            raise kernel.CadError(CRASH_MESSAGE) from exc
        except workers.Hung as exc:
            raise kernel.CadError(HUNG_MESSAGE.format(t=t)) from exc
        except workers.Unavailable:
            pass
    return function(*args), None


def offloaded_blend(shape, ids, size, kind):
    return offloaded_guarded(shape, kernel.blend, shape, set(ids), size, kind)


def offloaded_shape(function, *args):
    """(kształt, siatka albo None) - kształt z funkcji kernela liczony w procesie liczącym; bez procesów tutaj (siatka None)."""
    from . import workers
    if workers.ready():
        try:
            return workers.call_any(shape_job, function.__module__, function.__name__, args)
        except workers.Unavailable:
            pass
    return function(*args), None


def boolean_job(operation, base, tools, with_mesh):
    """W procesie liczącym: operacja logiczna i siatka wyniku. Zwraca (kształt, siatka albo None)."""
    shape = kernel.boolean(operation, base, tools)
    # duża bryła (np. płyta z setką otworów): zgrubna siatka od razu, dokładną dolicza w tle osobny proces
    return shape, (kernel.display_mesh(shape, coarse=kernel.heavy(shape)) if with_mesh else None)


def _boolean_changed(body, operation, tools):
    """Bryła po operacji logicznej. Przy gotowych procesach liczących operacja i siatka liczą się w procesie - wątek okna
    tylko czeka (bez blokady Pythona), więc okno się nie zacina nawet przy wycinaniu setek otworów naraz."""
    from . import workers
    if workers.ready():
        try:
            shape, mesh = workers.call_any(boolean_job, operation, body.shape, list(tools), not kernel.mesh_deferred())
            return body.changed(shape, mesh)
        except workers.Unavailable:
            pass
    return body.changed(kernel.boolean(operation, body.shape, list(tools)))


def prepared_many(bodies, lenient=False, on_batch=None):
    """Siatki wielu nowych obiektów naraz (np. szyk, wyciągnięcie wielu profili): w procesach liczących równolegle,
    bez procesów - po kolei tutaj. W bloku deferred_mesh zostają bez siatek. lenient=True (import plików): kształt, który
    nie przechodzi sprawdzenia poprawności, dostaje siatkę tak jak jest (jest widoczny), zamiast przerywać całość."""
    bodies = list(bodies)
    if kernel.mesh_deferred() or not bodies:
        return bodies
    from . import workers
    # ta sama część w wielu miejscach (np. import STEP płytki z elementami): siatka liczona raz, wystąpienia ją przesuwają
    groups = kernel.instance_groups([b.shape for b in bodies]) if len(bodies) >= 8 else [(i, [i]) for i in range(len(bodies))]
    models = [bodies[g[0]] for g in groups]
    local = [b.kind == 'mesh' and kernel.is_triangle_mesh(b.shape) for b in models]    # STL: siatka z pliku, bez procesów liczących
    out = list(bodies)
    completed = 0
    batch_size = max(32, (len(bodies) + 31) // 32)
    parts = []

    def materialize(index, mesh):
        nonlocal completed
        model, members = groups[index]
        for i in members:
            if mesh is None:
                out[i] = None
                continue
            if i == model:
                mesh_i = mesh
            else:
                relative = kernel.relative_matrix(bodies[i].shape, bodies[model].shape)
                mesh_i = kernel.placed_mesh(mesh, relative)
            out[i] = replace(bodies[i], mesh=mesh_i)
            if on_batch is not None:
                parts.append(out[i])
        completed += len(members)
        if on_batch is not None and (index == 0 or len(parts) >= batch_size or completed == len(bodies)):
            on_batch(tuple(parts), completed, len(bodies))
            parts.clear()

    def accept(result, index):
        mesh, error = result
        if error is not None:
            if not lenient:
                raise kernel.CadError(error)
            mesh = _repair_model(bodies, groups[index], models[index])
        materialize(index, mesh)

    if len(models) >= 2 and workers.ready() and not any(local):
        items = [(body.shape, body.kind == 'solid') for body in models]
        if on_batch is None:
            for i, result in enumerate(workers.mesh_many(items, coarse=lenient)):
                accept(result, i)
        else:
            indexes = iter(range(len(items)))
            workers.mesh_many(items, coarse=lenient, on_result=lambda result: accept(result, next(indexes)))
    else:
        for i, body in enumerate(models):
            try:
                mesh = body.prepared().mesh
            except Exception:
                if not lenient:
                    raise
                mesh = _repair_model(bodies, groups[i], body)
            materialize(i, mesh)
    return [body for body in out if body is not None]


def _repair_model(bodies, group, model):
    """(import) Część, która nie przeszła sprawdzenia: naprawiona - razem ze wszystkimi wystąpieniami - albo pokazana tak,
    jak jest w pliku. Zwraca siatkę wzorca."""
    fixed = kernel.repaired(model.shape) if model.kind == 'solid' else None
    if fixed is None:
        return _lenient_mesh(model.shape)
    first, members = group
    base = bodies[first].shape
    for i in members:
        relative = bodies[i].shape.wrapped.Location().Multiplied(base.wrapped.Location().Inverted())
        bodies[i] = replace(bodies[i], shape=fixed if i == first else fixed.moved(relative))
    try:
        return kernel.display_mesh(fixed)
    except Exception:
        return _lenient_mesh(fixed)


def _lenient_mesh(shape):
    try:
        return kernel.display_mesh(shape)
    except Exception:
        return None


def _boxes_touch(box, other):
    return not (box.xmin > other.xmax + 1e-3 or box.xmax < other.xmin - 1e-3 or box.ymin > other.ymax + 1e-3 or
                box.ymax < other.ymin - 1e-3 or box.zmin > other.zmax + 1e-3 or box.zmax < other.zmin - 1e-3)


def _combine_batched(existing, tools, op, skip):
    """Wycięcie / połączenie wielu narzędzi naraz (np. 144 otwory z szyku): jedna operacja logiczna na bryłę ze wszystkimi
    narzędziami, które jej dotykają, i jedna nowa siatka - zamiast osobnej operacji i siatki po każdym otworze (czas rósł
    z kwadratem liczby otworów). Wynik taki sam jak po kolei. None, gdy coś się nie uda - wtedy liczy się po kolei."""
    try:
        boxes = [kernel.bounds(t) for t in tools]
        bodies, used, touched = list(existing), False, set()
        for i, b in enumerate(existing):
            if b.kind != 'solid' or b.id in skip:
                continue
            other = kernel.bounds(b.shape)
            mine = [n for n, box in enumerate(boxes) if _boxes_touch(box, other)]
            if op == 'join':        # połączenie powiększa bryłę: narzędzia dotykające dołączonej części też się łączą
                grown = True
                while grown:
                    grown = False
                    for n, box in enumerate(boxes):
                        if n not in mine and any(_boxes_touch(box, boxes[m]) for m in mine):
                            mine.append(n)
                            grown = True
            if not mine:
                continue
            chosen = [tools[n] for n in sorted(mine)]
            if op == 'cut' and any(_swallowed(b.shape, t) for t in chosen if _box_inside(other, kernel.bounds(t))):
                return None         # wycięcie usunęłoby całą bryłę - zachowanie jak po kolei
            bodies[i] = _boolean_changed(b, 'subtract' if op == 'cut' else 'union', chosen)
            used = True
            touched.add(b.id)
        return bodies, used, touched
    except Exception:
        return None


def _box_inside(inner, outer):
    return (inner.xmin >= outer.xmin - 1e-3 and inner.xmax <= outer.xmax + 1e-3 and inner.ymin >= outer.ymin - 1e-3 and
            inner.ymax <= outer.ymax + 1e-3 and inner.zmin >= outer.zmin - 1e-3 and inner.zmax <= outer.zmax + 1e-3)


def _swallowed(shape, tool):
    """Czy bryła mieści się w całości w narzędziu (wycięcie nie zostawia z niej nic)."""
    try:
        volume = float(shape.Volume())
        if volume <= 0:
            return False
        rest = shape.cut(tool)
        return float(rest.Volume()) <= max(1e-9, volume * 1e-7)
    except Exception:
        return False


_FACE_DATA = {}


def _face_data(shape):
    """Dane ścian bryły do szybkiego sprawdzania odstępu szkicu: (ściany, czy płaska, normalne, środki, obrysy), liczone raz na kształt."""
    hit = _FACE_DATA.get(id(shape))
    if hit is not None and hit[0] is shape:
        return hit[1]
    faces = shape.Faces()
    planar = [kernel.is_planar_face(f) for f in faces]
    normals = np.array([f.normalAt().toTuple() if p else (0.0, 0.0, 0.0) for f, p in zip(faces, planar)], float).reshape(-1, 3)
    centers = np.array([f.Center().toTuple() for f in faces], float).reshape(-1, 3)
    boxes = [f.BoundingBox() for f in faces]
    lows = np.array([(b.xmin, b.ymin, b.zmin) for b in boxes], float).reshape(-1, 3)
    highs = np.array([(b.xmax, b.ymax, b.zmax) for b in boxes], float).reshape(-1, 3)
    data = (faces, np.array(planar, bool), normals, centers, lows, highs)
    if len(_FACE_DATA) > 24:
        _FACE_DATA.clear()
    _FACE_DATA[id(shape)] = (shape, data)
    return data


def gap_pad(bodies, src):
    """Odstęp między płaszczyzną szkicu a skręconą (nie płaską) ścianą bryły pod nim; 0, gdy szkic leży na płaskiej ścianie albo w pustce.
    Szybkie: dane ścian bryły liczone raz, a odległości tylko do ścian leżących w pobliżu punktu szkicu."""
    plane = src.get('plane')
    if plane is None or src.get('wire') is None:
        return 0.0
    try:
        f = kernel.frame_of(plane)
        o, n = np.array(f.origin, float), np.array(f.normal, float)
        wire = src['wire']
        pts = [wire.positionAt(t) for t in np.linspace(0.0, 1.0, 13)] + [wire.Center()]
        coords = np.array([(p.x, p.y, p.z) for p in pts], float)
        pad = 0.0
        for body in bodies:
            if body.kind != 'solid':
                continue
            bb = body.shape.BoundingBox()
            limit = 0.1 * float(bb.DiagonalLength)
            low, high = np.array([bb.xmin, bb.ymin, bb.zmin]), np.array([bb.xmax, bb.ymax, bb.zmax])
            if (coords.max(axis=0) < low - limit).any() or (coords.min(axis=0) > high + limit).any():
                continue                       # szkic daleko od tej bryły
            faces, planar, normals, centers, lows, highs = _face_data(body.shape)
            if len(faces) == 0:
                continue
            on_plane = planar & (np.abs(normals @ n) > 1 - 1e-6) & (np.abs((centers - o) @ n) < 1e-4)
            if bool(on_plane.any()):       # szkic leży na płaskiej ścianie tej bryły: nic nie trzeba cofać
                return 0.0

            def nearest_distance(point, cap=None):
                near = np.where(((lows - (cap or 0.0)) <= point).all(axis=1) & ((highs + (cap or 0.0)) >= point).all(axis=1))[0]
                if cap is None or len(near) == 0:
                    near = np.arange(len(faces)) if len(near) == 0 else near
                vertex = cq.Vertex.makeVertex(*point)
                best = min((float(faces[i].distance(vertex)), int(i)) for i in near)
                if cap is not None and best[0] > cap and len(near) < len(faces):      # najbliższa ściana poza zasięgiem: licz dokładnie po wszystkich
                    best = min((float(faces[i].distance(vertex)), i) for i in range(len(faces)))
                return best

            centre_d, nearest = nearest_distance(coords[-1], limit)
            if bool(planar[nearest]) or centre_d > limit:
                continue
            pad = max(pad, max(nearest_distance(p, limit)[0] for p in coords))
        return pad + 1e-3 if pad > 1e-4 else 0.0
    except Exception:
        return 0.0


def _without_dust(sources, min_area=.02):
    """Kontury z trasowania obrazu zawierają pył (obszary rzędu 0,01 mm² - mniejsze niż ziarno druku), który tylko mnoży operacje Boolean.
    Pomijane są wyłącznie takie drobiny z ciężkich splajnów; gdyby miały zostać wszystkie, lista zostaje bez zmian."""
    keep = []
    for src in sources:
        face = src.get('face')
        if face is not None and not src.get('surface') and any(kernel._heavy_edge(e) for e in face.outerWire().Edges()) \
                and kernel.sketch_area_mm2(face) < min_area:
            continue
        keep.append(src)
    return keep or sources


def run_extrude(bodies, recipe):
    """Ponownie wykonuje zapisane wyciągnięcie / wycięcie na podanym stanie."""
    mode = recipe.get('dir', 'one')
    sources = [src for spec in recipe['profiles'] for src in resolve_profiles(bodies, spec)]
    sources = _without_dust(sources)
    if mode != 'one' and any(src.get('surface') for src in sources):
        raise kernel.CadError('Wyciągnięcie na powierzchni wymaga jednej wysokości.')
    d1 = float(recipe['d1'])
    tools = []
    for src in sources:
        pad = gap_pad(bodies, src) if mode == 'one' and not src.get('surface') else 0.0
        if pad > 0:      # szkic leży na płaszczyźnie przylegającej do skręconej ściany: narzędzie zaczyna się cofnięte, więc nie zostaje przerwa
            tools.append(make_tool(src, d1, -pad if d1 < 0 else pad, 'two'))
        else:
            tools.append(make_tool(src, d1, float(recipe.get('d2', 0)), mode, recipe['mode']))
    if mode == 'ends':        # na obu końcach: druga część na przeciwległej ścianie (liczona na stanie sprzed kroku)
        tools += [opposite_tool(bodies, src, d1) for src in sources]
    spent = set(recipe.get('spent', ()))
    for src in sources:
        spent |= set(src.get('spent', ()))
    groups = {spec['group'] for spec in recipe['profiles'] if spec['k'] in ('textgroup', 'surfacetext')}
    spent |= {b.id for b in bodies if text_group_of(b.id) in groups}      # wszystkie litery napisu (także nowe po zmianie treści)
    args = (spent, recipe.get('out', ()))
    kwargs = dict(skip=recipe.get('skip', ()), folder=recipe.get('folder', ''), only=recipe.get('join_to'))
    try:
        result = combine(bodies, tools, recipe['mode'], *args, **kwargs)
        error = None if recipe['mode'] != 'cut' or _volume_changed(bodies, result) else kernel.CadError('')
    except kernel.CadError as exc:
        result, error = None, exc
    if error is None:
        return result
    if recipe['mode'] == 'cut' and mode == 'one' and (not str(error) or _NO_BODY in str(error)) and not any(src.get('surface') for src in sources):
        try:            # jak przy tworzeniu kroku: wycięcie w stronę bryły, gdy w zapisaną stronę nic nie zabiera
            second = combine(bodies, [make_tool(src, -d1, 0.0, mode, recipe['mode']) for src in sources], recipe['mode'], *args, **kwargs)
            if _volume_changed(bodies, second):
                return second
        except kernel.CadError:
            pass
    if result is not None:
        return result
    raise error


_PROFILE_FACES = {}


def profile_face(wire):
    hit = _PROFILE_FACES.get(id(wire))
    if hit is not None and hit[0] is wire:
        return hit[1]
    try:
        if isinstance(wire, cq.Compound):        # szkic połączony: jedna ściana tylko, gdy obrysy tworzą jeden obszar (np. z otworami)
            faces = kernel.profile_faces(wire) if kernel.is_closed(wire) else []
            face = faces[0] if len(faces) == 1 else None
        else:
            face = cq.Face.makeFromWires(wire)
    except Exception:
        face = None
    if len(_PROFILE_FACES) > 1024:
        _PROFILE_FACES.clear()
    _PROFILE_FACES[id(wire)] = (wire, face)
    return face


def profile_frame(src):
    """Układ współrzędnych profilu (początek, oś U, oś V, normalna). Szkic ma własną płaszczyznę; dla ściany bryły: początek = rzut początku
    układu na jej płaszczyznę, a osie U / V to rzuty osi X / Y świata (albo Z, gdy ściana leży prostopadle do nich)."""
    plane = src.get('plane')
    if plane is not None:
        f = kernel.frame_of(plane)
        return np.array(f.origin, float), np.array(f.xdir, float), np.array(f.ydir, float), np.array(f.normal, float)
    n = np.array(src['normal'], float)
    n /= np.linalg.norm(n)
    c = np.array(src['face'].Center().toTuple() if src.get('face') is not None else src['wire'].Center().toTuple(), float)
    origin = n * float(n @ c)
    axes = []
    for g in ([1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]):
        v = np.array(g) - n * float(np.array(g) @ n)
        if float(np.linalg.norm(v)) > 1e-6:
            axes.append(v / np.linalg.norm(v))
    u = axes[0]
    return origin, u, np.cross(n, u), n


def resolve_axis(spec, src):
    """Oś obrotu (punkt, kierunek) dla profilu: 'u' / 'v' = oś szkicu przez jego początek, 'line' = wskazana prosta (szkic lub krawędź)."""
    kind = spec['k']
    if kind == 'line':
        return np.array(spec['p'], float), np.array(spec['d'], float)
    origin, u, v, _ = profile_frame(src)
    return origin, (u if kind == 'u' else v)


def make_revolve(src, axis, angle):
    point, direction = resolve_axis(axis, src)
    face = src.get('face') or profile_face(src['wire'])
    if face is None:
        raise kernel.CadError('Profil obrotu musi być zamkniętym obszarem.')
    return kernel.revolve_face(face, point, direction, angle)


def run_revolve(bodies, recipe):
    """Ponownie wykonuje zapisany obrót profilu wokół osi."""
    sources = [src for spec in recipe['profiles'] for src in resolve_profiles(bodies, spec)]
    tools = [make_revolve(src, recipe['axis'], float(recipe.get('angle', 360))) for src in sources]
    spent = set(recipe.get('spent', ()))
    for src in sources:
        spent |= set(src.get('spent', ()))
    groups = {spec['group'] for spec in recipe['profiles'] if spec['k'] == 'textgroup'}
    spent |= {b.id for b in bodies if text_group_of(b.id) in groups}
    return combine(bodies, tools, recipe['mode'], spent, recipe.get('out', ()), 'Obrót', skip=recipe.get('skip', ()), folder=recipe.get('folder', ''))


def profile_outer(src):
    face = src.get('face') or profile_face(src['wire'])
    if face is None:
        raise kernel.CadError('Profil musi być zamkniętym obszarem.')
    return face


def resolve_path(bodies, spec):
    """Ścieżka przeciągnięcia: cały szkic (łamana, łuk) albo krawędź bryły odnaleziona po odwołaniu."""
    body = _body(bodies, spec['id'])
    if spec['k'] == 'sketch':
        surface = (body.meta or {}).get('surface')
        if surface:            # linia narysowana szkicem na walcu / narożniku: ścieżka biegnie po powierzchni bryły
            target = next((b for b in bodies if b.id == surface.get('target') and b.kind == 'solid'), None)
            if target is None:
                raise kernel.CadError('Bryła pod ścieżką (szkic na powierzchni) już nie istnieje.')
            return kernel.surface_path(target.shape, kernel.path_wire(body.shape), surface['normal'], kernel.plane_origin(body.plane))
        return kernel.path_wire(body.shape)
    index = edge_indices(body.shape, [spec['ref']])[0]
    return kernel.path_wire(body.shape.Edges()[index])


def run_sweep(bodies, recipe):
    """Ponownie wykonuje przeciągnięcie profilu wzdłuż ścieżki."""
    sources = [src for spec in recipe['profiles'] for src in resolve_profiles(bodies, spec)]
    path = resolve_path(bodies, recipe['path'])
    tools = [kernel.sweep_face(profile_outer(src), path, bool(recipe.get('frenet'))) for src in sources]
    spent = set(recipe.get('spent', ()))
    for src in sources:
        spent |= set(src.get('spent', ()))
    return combine(bodies, tools, recipe['mode'], spent, recipe.get('out', ()), 'Przeciągnięcie', skip=recipe.get('skip', ()), folder=recipe.get('folder', ''))


def run_loft(bodies, recipe):
    """Ponownie wykonuje wyciągnięcie złożone przez zapisane profile (w zapisanej kolejności)."""
    wires = [profile_outer(resolve_profiles(bodies, spec)[0]).outerWire() for spec in recipe['profiles']]
    point = recipe.get('point')
    tool = kernel.loft_wires(wires, point['p'] if point else None, bool(recipe.get('ruled')))
    spent = set(recipe.get('spent', ()))
    return combine(bodies, [tool], recipe['mode'], spent, recipe.get('out', ()), 'Wyciągnięcie złożone', skip=recipe.get('skip', ()))


def _body(bodies, identifier):
    body = next((b for b in bodies if b.id == identifier), None)
    if body is None:
        raise kernel.CadError('Obiekt użyty w tym kroku już nie istnieje.')
    return body


def _replace(bodies, new):
    return [new if b.id == new.id else b for b in bodies]


def radial(center, pivot, axis, radius_now=None):
    """(odległość środka obiektu od osi, wersor promieniowy) - jak w panelu Szyk."""
    axis = np.array(axis, float)
    axis /= np.linalg.norm(axis)
    v = np.array(center, float) - np.array(pivot, float)
    r = v - float(v @ axis) * axis
    d = float(np.linalg.norm(r))
    if d > 1e-6:
        return d, r / d
    other = np.cross(axis, [0.0, 0.0, 1.0] if abs(axis[2]) < .9 else [1.0, 0.0, 0.0])
    return 0.0, other / np.linalg.norm(other)


def pattern_ops_for(body, recipe):
    """(kopie, przesunięcie oryginału albo None) dla zapisanych parametrów szyku i bieżącego położenia obiektu."""
    kind, p = recipe['kind'], recipe['params']
    if kind == 'circ':
        center = np.array(kernel.bounds(body.shape).center.toTuple(), float)
        d0, direction = radial(center, p['pivot'], p['axis'])
        offset = tuple(float(c) for c in direction * (float(p['radius']) - d0))
        ops = kernel.pattern_ops('circ', dict(p, offset=offset, center=tuple(float(c) for c in center)))
        return ops, (('t', offset) if max(abs(c) for c in offset) > 1e-9 else None)
    if kind == 'path' and float(p.get('start', 0.0)) > 1e-9:
        offset = tuple(float(c) for c in kernel.path_position(p['points'], p['start']) - np.asarray(p['points'][0], float))
        return kernel.pattern_ops(kind, p), ('t', offset)
    return kernel.pattern_ops(kind, p), None


def _moved_threads(threads, matrix):
    """Gwinty kosmetyczne kopii (szyk, lustro): przeniesione macierzą 4x4."""
    if not threads:
        return ()
    from . import threads as th
    return tuple(th.transformed(t, matrix) for t in threads)


def _mirror_matrix(normal, origin):
    n = _unit(normal)
    m = np.eye(4)
    m[:3, :3] = np.eye(3) - 2 * np.outer(n, n)
    m[:3, 3] = 2 * float(np.asarray(origin, float) @ n) * n
    return m


def run_pattern_feature(bodies, recipe):
    """Szyk elementu bryły (otwór, wycięcie, wypukłość): kopie bryły elementu odejmowane od bryły / dodawane do niej
    („Połącz”) albo zostawione jako osobne obiekty."""
    from . import pat_feature
    from types import SimpleNamespace
    host = _body(bodies, recipe['id'])
    feat = recipe['feature']
    tool = pat_feature.unpack(feat['tool'])
    fake = SimpleNamespace(shape=tool)
    if recipe['kind'] == 'circ':        # element zostaje na swoim miejscu: promień = jego bieżąca odległość od osi
        d0, _dir = radial(np.array(kernel.bounds(tool).center.toTuple(), float), recipe['params']['pivot'], recipe['params']['axis'])
        recipe = dict(recipe, params=dict(recipe['params'], radius=float(d0)))
    ops, _moved = pattern_ops_for(fake, recipe)
    copies = [kernel.apply_op(tool, op) for op in ops]
    if not copies:
        raise kernel.CadError('Zwiększ ilość kopii.')
    if recipe.get('join'):
        op = 'subtract' if feat['kind'] == 'cut' else 'union'
        try:
            merged = kernel.boolean(op, host.shape, copies)
        except kernel.CadError:         # kopie zachodzące na siebie: dołącz je po jednej, pomijając te, które psują bryłę
            merged, done = host.shape, 0
            for cp in copies:
                try:
                    merged, done = kernel.boolean(op, merged, [cp]), done + 1
                except kernel.CadError:
                    continue
            if not done:
                raise
        if abs(float(merged.Volume()) - float(host.shape.Volume())) < 1e-7 * max(1.0, float(host.shape.Volume())):
            raise kernel.CadError('Kopie elementu nie zmieniły bryły - leżą poza nią. Zmień odstępy lub kierunek.')
        return _replace(bodies, host.changed(merged))
    out = pad_ids(recipe.get('out', ()), len(copies), (recipe.get('out') or [host.id])[0])
    label = 'Wycięcie' if feat['kind'] == 'cut' else 'Element'
    folder = recipe.get('folder') or unique_folder(bodies, f'{host.name} — {label.lower()} — szyk')
    made = [Body(f'{label} — szyk {i + 1}', sh, 'solid', host.plane, id=out[i], folder=folder, color=host.color,
                 mesh=kernel.display_mesh(sh)) for i, sh in enumerate(copies)]
    return [*bodies, *prepared_many(made)]


def run_pattern(bodies, recipe):
    if recipe.get('feature'):
        return run_pattern_feature(bodies, recipe)
    body = _body(bodies, recipe['id'])
    ops, moved = pattern_ops_for(body, recipe)
    source = kernel.apply_op(body.shape, moved) if moved else body.shape
    copies = [kernel.apply_op(body.shape, op) for op in ops]
    if recipe.get('join') and body.kind == 'solid':
        merged = kernel.boolean('union', source, copies) if copies else source
        return _replace(bodies, body.changed(merged))
    out = pad_ids(recipe.get('out', ()), len(copies), (recipe.get('out') or [body.id])[0])
    group = (body.group or str(recipe['group'])) if recipe.get('group') else ''      # „jako jeden element”: oryginał i kopie w jednej grupie
    # osobne elementy: każdy nowy szyk to nowa grupa (folder) na liście obiektów; oryginał spoza grup trafia do niej razem
    # z kopiami, a oryginał z innej grupy (np. z wcześniejszego szyku albo napisu) zostaje w swojej
    base = re.sub(r' — szyk \d+$', '', body.name)          # szyk z kopii: „Szkic — szyk (2)”, nie „Szkic — szyk 1 — szyk”
    folder = '' if group else (recipe.get('folder') or unique_folder(bodies, f'{base} — szyk'))
    made = [Body(f'{body.name} — szyk {i + 1}', sh, body.kind, body.plane, id=out[i], group=group, folder=folder, color=body.color,
                 threads=_moved_threads(body.threads, kernel.op_matrix(ops[i])),
                 mesh=kernel.transformed_display_mesh(body.mesh, ops[i]) if body.mesh is not None else None)
            for i, sh in enumerate(copies)]
    if body.mesh is None:
        made = prepared_many(made)
    source_body = body.changed(source) if moved else body
    if group:
        source_body = replace(source_body, group=group)
    if folder and not body.folder:
        source_body = replace(source_body, folder=folder)
    current = _replace(bodies, source_body) if (moved or group or (folder and not body.folder)) else list(bodies)
    return [*current, *made]


def edge_refs(shape, indices):
    """Odwołania do krawędzi: środek, kierunek i normalne przylegających ścian (rozpoznanie niezależne od rozmiaru bryły)."""
    edges, out = shape.Edges(), []
    neighbours = _edge_neighbours(shape)
    for i in sorted(indices):
        e = edges[i]
        a, b = np.array(e.positionAt(0).toTuple(), float), np.array(e.positionAt(1).toTuple(), float)
        d = b - a
        out.append(dict(mid=[float(c) for c in e.positionAt(.5).toTuple()], dir=[float(c) for c in (d / max(np.linalg.norm(d), 1e-12))],
                        normals=_adjacent_normals(shape, edge=e, neighbours=neighbours)))
    return out


def edge_indices(shape, refs):
    """Krawędzie bryły odpowiadające zapisanym odwołaniom: ten sam kierunek i sąsiedztwo ścian, najbliższy środek."""
    scale = _scale(shape)
    tol = max(1e-3, 0.02 * scale)
    edges = shape.Edges()
    mids = np.array([e.positionAt(.5).toTuple() for e in edges], float)
    info = None
    out = []
    for ref in refs:
        if not isinstance(ref, dict):                       # stary format: sam środek
            d = np.linalg.norm(mids - np.array(ref, float), axis=1)
            i = int(np.argmin(d))
            if d[i] > tol:
                raise kernel.CadError('Krawędź użyta w tym kroku już nie istnieje.')
            out.append(i)
            continue
        if info is None:
            info = []
            neighbours = _edge_neighbours(shape)
            for e in edges:
                a, b = np.array(e.positionAt(0).toTuple(), float), np.array(e.positionAt(1).toTuple(), float)
                info.append((_unit(b - a) if np.linalg.norm(b - a) > 1e-12 else np.zeros(3), _adjacent_normals(shape, edge=e, neighbours=neighbours)))
        mid, direction = np.array(ref['mid'], float), np.array(ref['dir'], float)
        if float(np.linalg.norm(direction)) < .5:      # krawędź zamknięta (okrąg, elipsa): bez kierunku - te same ściany obok
            cands = [i for i, (d, n) in enumerate(info) if float(np.linalg.norm(d)) < .5 and _same_normals(n, ref['normals'])]
        else:
            cands = [i for i, (d, n) in enumerate(info) if abs(float(d @ direction)) > .999 and _same_normals(n, ref['normals'])]
        if not cands:
            d = np.linalg.norm(mids - mid, axis=1)
            i = int(np.argmin(d))
            if d[i] > tol:
                raise kernel.CadError('Krawędź użyta w tym kroku już nie istnieje.')
            out.append(i)
            continue
        out.append(min(cands, key=lambda i: float(np.linalg.norm(mids[i] - mid))))
    return out


def vertex_refs(shape, points):
    return [dict(p=[float(c) for c in q], normals=_adjacent_normals(shape, vertex_point=np.array(q, float))) for q in points]


def vertex_points(shape, recipe):
    """Narożniki bryły odpowiadające zapisanym: ten sam układ przylegających ścian, najbliższy punkt."""
    refs = recipe.get('vrefs')
    if not refs:
        return [np.array(q, float) for q in recipe['verts']]
    pts = [np.array(v.toTuple(), float) for v in shape.Vertices()]
    tol = max(1e-3, 0.02 * _scale(shape))
    out = []
    for ref in refs:
        p0 = np.array(ref['p'], float)
        cands = [q for q in pts if _same_normals(_adjacent_normals(shape, vertex_point=q), ref['normals'])]
        pool = cands or [q for q in pts if float(np.linalg.norm(q - p0)) <= tol]
        if not pool:
            raise kernel.CadError('Narożnik użyty w tym kroku już nie istnieje.')
        out.append(min(pool, key=lambda q: float(np.linalg.norm(q - p0))))
    return out


def mod_many_job(shape, ids, points, size, kind):
    """Krawędzie, potem narożniki jednej bryły (narożniki odnajdywane po zaokrągleniu krawędzi)."""
    if ids:
        before = shape
        shape = kernel.blend(shape, set(ids), size, kind)
        if points:
            points = vertex_points(shape, dict(verts=[list(map(float, q)) for q in points], vrefs=vertex_refs(before, points)))
    if points:
        shape = kernel.blend_vertices(shape, [np.asarray(q, float) for q in points], size, kind)
    return shape


def mod_preview_many(jobs, size, kind, margin):
    """Podgląd kilku zaokrągleń / faz naraz (różne bryły, krawędzie i narożniki): siatka samych nowych powierzchni."""
    made = []
    for shape, ids, points in jobs:
        result = mod_many_job(shape, ids, points, size, kind)
        made += kernel.new_faces(shape, result) or []
    if not made:
        raise kernel.CadError('Ta wartość jest za duża dla wybranych elementów.')
    return kernel.display_mesh(kernel.compound(made), .3)


def max_blend_size(jobs, size, kind):
    """Największa wartość <= size (krok 0,01 mm), przy której zaokrąglenie / faza wszystkich zadań (bryła, krawędzie,
    narożniki) się udaje; None, gdy nie udaje się nawet 0,01 mm. Wynik bisekcji, bo powodzenie rośnie monotonicznie z promieniem."""
    import math

    def ok(value):
        try:
            for shape, ids, points in jobs:
                mod_many_job(shape, ids, points, value, kind)
            return True
        except Exception:
            return False
    def strict(value):          # sam OpenCascade (bez awaryjnej fazy klinem): ta daje wynik także dla absurdalnie dużych wartości
        try:
            for shape, ids, points in jobs:
                if ids and not points:
                    kernel.blend_full(shape, set(ids), value, kind)
                else:
                    mod_many_job(shape, ids, points, value, kind)
            return True
        except Exception:
            return False
    size = float(size)
    floor = 0.01
    if size <= floor:
        return size if ok(size) else None
    if strict(floor):
        ok = strict
    if ok(size):
        return size
    if not ok(floor):
        return None
    lo, hi = floor, size
    for _ in range(8):
        mid = (lo + hi) / 2
        if ok(mid):
            lo = mid
        else:
            hi = mid
    value = max(math.floor(lo * 100 + 1e-9) / 100, floor)
    while value > floor and not ok(value):
        value = round(value - 0.01, 2)
    return value


def mod_clamped_preview(jobs, size, kind, margin):
    """(użyta wartość, siatka podglądu) dla największej możliwej wartości <= size."""
    used = max_blend_size(jobs, size, kind)
    if used is None:
        raise kernel.CadError('Dla wybranych elementów nie da się zrobić nawet najmniejszej wartości.')
    return used, mod_preview_many(jobs, used, kind, margin)


def map_edges(source, indices, base, tol=1e-4):
    """Krawędzie bryły `base` (bez późniejszych zaokrągleń / faz), na których leżą wskazane krawędzie bryły `source`
    (krawędź po zaokrągleniu sąsiedniej jest tylko krótsza). Krawędzie powstałe dopiero z zaokrąglenia są pomijane."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.gp import gp_Pnt
    src, dst, out = source.Edges(), base.Edges(), set()
    for i in indices:
        points = [src[i].positionAt(t) for t in (.2, .5, .8)]
        for j, edge in enumerate(dst):
            ok = True
            for p in points:
                dist = BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(p.x, p.y, p.z)).Vertex(), edge.wrapped)
                if not dist.IsDone() or dist.Value() > tol:
                    ok = False
                    break
            if ok:
                out.add(j)
                break
    return out


def blend_groups(shape, groups):
    """Kilka zaokrągleń i faz naraz na jednej bryle: najpierw fazy, potem wszystkie zaokrąglenia w jednym przebiegu
    (każda krawędź ze swoim promieniem). Naroża, w których schodzą się zaokrąglenia o tym samym promieniu, OpenCascade
    liczy wtedy poprawnie - po kolei często się to nie udaje. groups: [dict(kind, size, edges={indeksy})]."""
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopoDS import TopoDS
    fillets = [(g, i) for g in groups if g['kind'] == 'fillet' for i in g['edges']]
    chamfers = [(g, i) for g in groups if g['kind'] != 'fillet' for i in g['edges']]
    current = shape
    try:
        if chamfers:
            edges = current.Edges()
            ancestors = TopTools_IndexedDataMapOfShapeListOfShape()
            TopExp.MapShapesAndAncestors_s(current.wrapped, TopAbs_EDGE, TopAbs_FACE, ancestors)
            maker = BRepFilletAPI_MakeChamfer(current.wrapped)
            for g, i in chamfers:
                face = TopoDS.Face_s(ancestors.FindFromKey(edges[i].wrapped).First())
                maker.Add(float(g['size']), float(g['size']), edges[i].wrapped, face)
            maker.Build()
            if not maker.IsDone():
                raise kernel.CadError('faza')
            chamfered = cq.Shape.cast(maker.Shape())
            if fillets:          # zaokrąglane krawędzie na bryle po fazach (mogą być krótsze)
                moved = {}
                for g, i in fillets:
                    for j in map_edges_from(shape, i, chamfered):
                        moved[j] = g
                fillets = [(g, j) for j, g in moved.items()]
            current = chamfered
        if fillets:
            edges = current.Edges()
            maker = BRepFilletAPI_MakeFillet(current.wrapped)
            for g, i in fillets:
                maker.Add(float(g['size']), edges[i].wrapped)
            maker.Build()
            if not maker.IsDone():
                raise kernel.CadError('zaokrąglenie')
            current = cq.Shape.cast(maker.Shape())
        return kernel.valid(current)
    except Exception as exc:
        raise kernel.CadError('Ten promień / faza nie mieści się w geometrii. Zmniejsz wartość lub wybierz mniej krawędzi.') from exc


def map_edges_from(base, index, shape, tol=1e-4):
    """Krawędzie bryły `shape` leżące na krawędzi `index` bryły `base` (odwrotność map_edges)."""
    edge = base.Edges()[index]
    found = []
    for j, other in enumerate(shape.Edges()):
        if map_edges(shape, [j], cq.Compound.makeCompound([edge]), tol):
            found.append(j)
    return found


def joint_blend(states, body_id, ids, size, kind):
    """Zaokrąglenie / faza, które nie wychodzi na bryle po wcześniejszych zaokrągleniach (naroża o tym samym promieniu):
    wcześniejsze zaokrąglenia i fazy tej bryły (stojące w historii po kolei, bez innych zmian bryły) liczone są od nowa
    razem z nowymi krawędziami, w jednym przebiegu na bryle sprzed nich. Zwraca nową oś czasu (stany) albo None.
    Wcześniejsze kroki zaokrągleń tej bryły zastępuje jeden krok „połączony” na końcu historii."""
    states = list(states)
    last = len(states) - 1
    current = _body(states[last][0], body_id)
    folded = []
    for j in range(last, 0, -1):
        before = next((b for b in states[j - 1][0] if b.id == body_id), None)
        after = next((b for b in states[j][0] if b.id == body_id), None)
        if before is None or after is None:
            break
        if before.shape is after.shape and before.kind == after.kind:
            continue
        op = states[j][1].get('op') or {}
        if op.get('type') == 'mod' and op.get('id') == body_id and not op.get('items') and not op.get('verts') and not states[j][1].get('off'):
            folded.append(j)
            continue
        break
    if not folded:
        return None
    first = min(folded)
    base_bodies = states[first - 1][0]
    base = _body(base_bodies, body_id).shape
    groups = []
    for j in sorted(folded):
        op = states[j][1]['op']
        before = _body(states[j - 1][0], body_id).shape
        for g in (op.get('groups') or [dict(kind=op['kind'], size=op['size'], edges=op['edges'])]):
            mapped = map_edges(before, edge_indices(before, g['edges']), base)
            if not mapped:
                return None
            groups.append(dict(kind=g['kind'], size=float(g['size']), edges=mapped))
    mapped = map_edges(current.shape, ids, base)
    if not mapped:
        return None
    groups.append(dict(kind=kind, size=float(size), edges=mapped))
    merged = {}
    for g in groups:          # ta sama krawędź wybrana dwa razy: liczy się ostatni wybór
        for i in g['edges']:
            merged[i] = (g['kind'], g['size'])
    by = {}
    for i, key in merged.items():
        by.setdefault(key, set()).add(i)
    groups = [dict(kind=k, size=v, edges=e) for (k, v), e in by.items()]
    blend_groups(base, groups)          # sprawdzenie, zanim zmieni się historia
    recipe = dict(type='mod', id=body_id, kind=kind, size=float(size), verts=[], vrefs=[], edges=[],
                  groups=[dict(kind=g['kind'], size=g['size'], edges=edge_refs(base, g['edges'])) for g in groups])
    rest = [j for j in range(first, last + 1) if j not in folded]
    tail, failed = rebuild(base_bodies, _steps(states, rest)) if rest else ([], 0)
    if failed:
        return None
    timeline = list(states[:first]) + tail
    with kernel.deferred_mesh():
        result = run_recipe(timeline[-1][0], recipe)
    count = len(folded) + 1
    label = ('Zaokrąglanie' if kind == 'fillet' else 'Fazowanie') + f' (połączone z {count - 1} wcześniejszymi)'
    timeline.append((tuple(result), {'label': label, 'icon': 'mod', 'op': recipe}))
    return timeline


def run_enclosure(bodies, recipe):
    """Generator obudów: definicja obudowy (elementy źródłowe, układ, przestrzeń) - rccad.enclosure.run."""
    from . import enclosure
    return enclosure.run(bodies, recipe)


def run_enc_hole(bodies, recipe):
    """Generator obudów: otwór na element w ściance obudowy - rccad.enclosure_hole_ui.run."""
    from .enclosure_hole_ui import run
    return run(bodies, recipe)


def run_enc_vent(bodies, recipe):
    """Generator obudów: otwory wentylacyjne w ściance obudowy - rccad.enclosure_vent_ui.run."""
    from .enclosure_vent_ui import run
    return run(bodies, recipe)


def run_enc_rib(bodies, recipe):
    """Generator obudów: żebra wzmacniające na powierzchniach części obudowy - rccad.enclosure_rib_ui.run."""
    from .enclosure_rib_ui import run
    return run(bodies, recipe)


def run_enc_ext(bodies, recipe):
    """Generator obudów: mocowania zewnętrzne - rccad.enclosure_external_ui.run."""
    from .enclosure_external_ui import run
    return run(bodies, recipe)


def run_enc_part(bodies, recipe):
    """Generator obudów: przegrody wewnętrzne - rccad.enclosure_partition_ui.run."""
    from .enclosure_partition_ui import run
    return run(bodies, recipe)


def run_enc_panel(bodies, recipe):
    """Generator obudów: panel sterowania - rccad.enclosure_panel_ui.run."""
    from .enclosure_panel_ui import run
    return run(bodies, recipe)


def run_enc_cable(bodies, recipe):
    """Generator obudów: prowadzenie przewodów - rccad.enclosure_cable_ui.run."""
    from .enclosure_cable_ui import run
    return run(bodies, recipe)


def run_enc_opt(bodies, recipe):
    """Generator obudów: zatwierdzony wariant optymalizacji - rccad.enclosure_optimize_ui.run."""
    from .enclosure_optimize_ui import run
    return run(bodies, recipe)


def run_enc_fit(bodies, recipe):
    """Generator obudów: dopasowanie przestrzenne 3D - rccad.enclosure_fit_ui.run."""
    from .enclosure_fit_ui import run
    return run(bodies, recipe)


def run_vent(bodies, recipe, pre=None):
    """Wzory: Wentylacja - otwory i perforacje na powierzchniach bryły (rccad.vent_feature); Gyroid 3D - rccad.vent_gyroid."""
    if recipe.get('gyroid'):
        from dataclasses import replace
        from . import vent_gyroid as gy
        import cadquery as cq
        tb = _body(bodies, recipe['target'])
        a = (recipe.get('areas') or [{}])[0]
        gp = dict(gy.DEFAULTS, **{k: a[k] for k in gy.DEFAULTS if k in a})
        res, _rep = gy.build(tb.shape.wrapped, gp)
        out = list(bodies)
        if gp['mode'] == 'separate':
            from .document import Body
            ids = list(recipe.get('out_ids') or []) or [stable_id(f'{recipe.get("id")}:gyroid', 0)]
            recipe['out_ids'] = ids
            return [b for b in out if b.id != ids[0]] + [Body(f'{tb.name} - Gyroid', cq.Shape.cast(res), id=ids[0], folder=tb.folder).prepared()]
        return _replace(out, replace(tb, shape=cq.Shape.cast(res), mesh=None).prepared())
    from .vent_feature import run
    return run(bodies, recipe, pre)


def run_tex(bodies, recipe, pre=None):
    """Wzory: Tekstury geometryczne - rzeczywista geometria wzorów na powierzchniach brył (rccad.tex_engine)."""
    from .tex_engine import run
    return run(bodies, recipe, pre)


def run_enc_regen(bodies, recipe):
    """Generator obudów: przebudowa obudowy po zmianie elementów źródłowych - rccad.enclosure_param.regenerate."""
    from .enclosure_param import regenerate
    return regenerate(bodies, recipe)


def run_enc_mode(bodies, recipe):
    from .enclosure_param import set_mode
    return set_mode(bodies, recipe)


def run_enc_convert(bodies, recipe):
    from .enclosure_param import convert
    return convert(bodies, recipe)


def run_reblend(bodies, recipe):
    """Zmiana istniejącego zaokrąglenia / fazy (kliknięta ściana, punkt `point`): size=None - usunięcie (zostaje ostry
    narożnik), inaczej nowy rozmiar; kind - zaokrąglenie albo faza."""
    body = _body(bodies, recipe['id'])
    size = recipe.get('size')
    shape = kernel.reblend(body.shape, recipe['point'], None if size is None else float(size), recipe.get('kind'))
    return _replace(bodies, body.changed(shape))


def run_mod(bodies, recipe):
    if recipe.get('groups'):             # kilka zaokrągleń / faz tej bryły liczonych razem
        body = _body(bodies, recipe['id'])
        groups = [dict(kind=g['kind'], size=float(g['size']), edges=set(edge_indices(body.shape, g['edges']))) for g in recipe['groups']]
        return _replace(bodies, body.changed(blend_groups(body.shape, groups)))
    if recipe.get('items'):              # kilka brył albo krawędzie razem z narożnikami
        out = list(bodies)
        for item in recipe['items']:
            body = _body(out, item['id'])
            shape = body.shape
            if item.get('edges'):
                shape = kernel.blend(shape, set(edge_indices(shape, item['edges'])), float(recipe['size']), recipe['kind'])
            if item.get('verts'):
                shape = kernel.blend_vertices(shape, vertex_points(shape, item), float(recipe['size']), recipe['kind'])
            out = _replace(out, body.changed(shape))
        return out
    body = _body(bodies, recipe['id'])
    if recipe.get('verts'):
        shape = kernel.blend_vertices(body.shape, vertex_points(body.shape, recipe), float(recipe['size']), recipe['kind'])
    else:
        shape = kernel.blend(body.shape, set(edge_indices(body.shape, recipe['edges'])), float(recipe['size']), recipe['kind'])
    return _replace(bodies, body.changed(shape))


def outer_face_along(shape, normal):
    """Płaska ściana bryły zwrócona w kierunku normal, najdalej wysunięta w tę stronę (np. „górna” ściana) - do otwarcia
    tej samej ściany na kilku bryłach naraz. (ściana, normalna) albo None."""
    n = _unit(normal)
    best = None
    for f in shape.Faces():
        if f.geomType() != 'PLANE':
            continue
        fn = outward_normal(shape, f)
        if float(fn @ n) < 1 - 1e-4:
            continue
        level = float(np.array(f.Center().toTuple()) @ n)
        if best is None or level > best[0] + 1e-6 or (abs(level - best[0]) <= 1e-6 and f.Area() > best[1].Area()):
            best = (level, f, fn)
    return None if best is None else (best[1], best[2])


def run_shell(bodies, recipe):
    """Ponownie wykonuje skorupę: grubość, kierunek i otwarte ściany (odnajdywane na bryle po zmianie jej rozmiarów)."""
    body = _body(bodies, recipe['id'])
    faces = [match_face(body.shape, ref)[0] for ref in recipe.get('faces', ())]
    return _replace(bodies, body.changed(kernel.shell_solid(body.shape, faces, float(recipe['thickness']), bool(recipe.get('inward', True)))))


def run_web(bodies, recipe):
    """SIEĆ: ścianki z linii szkiców (prostopadłe do ich płaszczyzny), wypełniające prześwit w bryle - dodawane do bryły."""
    from . import web
    body = _body(bodies, recipe['body'])
    sketches = [(sk.shape, sk.plane) for sk in (_body(bodies, i) for i in recipe['sketches'])]
    shape, mesh = offloaded_shape(web.build_web_shape, body.shape, sketches, float(recipe['thickness']), recipe.get('side', 'sym'),
                                  recipe.get('extent', 'next'), float(recipe.get('depth', 10.0)), bool(recipe.get('reverse')), bool(recipe.get('extend', True)))
    return _replace(bodies, body.changed(shape, mesh))


def run_coil(bodies, recipe, ready=None):
    """ZWÓJ: spirala albo rowkowanie z profilu - nowa bryła albo połączona / wycięta / wspólna z bryłą docelową.
    ready = (kształt, siatka) policzone już w podglądzie - zatwierdzenie nie liczy zwoju drugi raz."""
    from . import coil
    frame = tuple(tuple(float(c) for c in v) for v in recipe['frame'])
    op = recipe.get('op', 'join')
    if op == 'new' or not recipe.get('body'):
        shape, mesh = ready or offloaded_shape(coil.build_result, None, 'new', frame, recipe['params'])
        name = 'Rowkowanie' if recipe['params'].get('kind') == 'grooves' else 'Zwój'
        return [*bodies, Body(name, shape, 'solid', id=recipe.get('out') or uuid.uuid4().hex).prepared()]
    body = _body(bodies, recipe['body'])
    shape, mesh = ready or offloaded_shape(coil.build_result, body.shape, op, frame, recipe['params'])
    return _replace(bodies, body.changed(shape, mesh))


def offplane_frame(source, bodies):
    """Układ płaszczyzny wskazanej w kroku: standardowa (XY / XZ / YZ), ściana (zapisany układ) albo istniejąca płaszczyzna odniesienia."""
    kind = source['kind']
    if kind == 'std':
        return kernel.frame_of(source['name'])
    if kind == 'plane':
        body = _body(bodies, source['id'])
        return kernel.frame_of(body.plane)
    f = source['frame']
    return kernel.Frame(tuple(float(c) for c in f[0]), tuple(float(c) for c in f[1]), tuple(float(c) for c in f[2]))


def offplane_body(frame, distance, size, name, ident):
    """Płaszczyzna odniesienia (rodzaj 'plane'): kwadrat o boku size w układzie przesuniętym o distance wzdłuż normalnej."""
    n = np.asarray(frame.normal, float)
    n = n / np.linalg.norm(n)
    origin = np.asarray(frame.origin, float) + n * float(distance)
    shifted = kernel.Frame(tuple(round(float(c), 9) for c in origin), tuple(frame.xdir), tuple(frame.normal))
    half = float(size) / 2
    plane = cq.Plane(origin=cq.Vector(*map(float, origin)), xDir=cq.Vector(*map(float, frame.xdir)), normal=cq.Vector(*map(float, n)))
    wire = cq.Workplane(plane).rect(2 * half, 2 * half).val()
    face = cq.Face.makeFromWires(wire)
    return Body(name, face, 'plane', shifted, id=ident, meta={'refplane': {'size': float(size), 'distance': float(distance)}}).prepared()


def run_offplane(bodies, recipe):
    """PŁASZCZYZNA ODSUNIĘTA: nowa płaszczyzna odniesienia równoległa do wybranej, o zadaną odległość (można na niej szkicować)."""
    frame = offplane_frame(recipe['source'], bodies)
    d = float(recipe['distance'])
    if abs(d) < 1e-9:
        raise kernel.CadError('Odległość płaszczyzny musi być różna od zera.')
    return [*bodies, offplane_body(frame, d, float(recipe.get('size', 100.0)), recipe.get('name') or 'Płaszczyzna odsunięta', recipe.get('out') or uuid.uuid4().hex)]


def run_transform(bodies, recipe):
    """Przesunięcie / obrót obiektu - albo całej grupy (ids, wspólny środek obrotu center)."""
    v = tuple(float(c) for c in recipe['v'])
    tr, rot = (v, (0, 0, 0)) if recipe['mode'] == 'move' else ((0, 0, 0), v)
    center = recipe.get('center')
    out = list(bodies)
    for identifier in recipe.get('ids') or [recipe['id']]:
        body = _body(out, identifier)
        shape = kernel.transform(body.shape, tr, rot, center)
        out = _replace(out, body.placed(shape, kernel.transform_matrix(body.shape, tr, rot, center)))
    return out


def _edge_kind(faces, edge, f1, f2):
    """Rodzaj krawędzi między ścianami f1 i f2 (od strony materiału): 'convex', 'concave' albo 'tangent'.
    Kierunek „w głąb ściany f1” wynika z orientacji krawędzi w tej ścianie (ściana leży po lewej stronie krawędzi
    patrząc wzdłuż jej normalnej) - bez kosztownego mierzenia odległości."""
    from OCP.TopAbs import TopAbs_REVERSED
    p = edge.positionAt(.5)
    n1 = np.array(faces[f1].normalAt(p).toTuple(), float)
    n2 = np.array(faces[f2].normalAt(p).toTuple(), float)
    t = np.array(edge.tangentAt(.5).toTuple(), float)
    if edge.wrapped.Orientation() == TopAbs_REVERSED:
        t = -t
    d1 = np.cross(n1, t)
    d1 = d1 / max(np.linalg.norm(d1), 1e-12)
    s = float(n2 @ d1)
    return 'tangent' if abs(s) < 2e-3 else ('concave' if s > 0 else 'convex')


def _edge_kind_slow(faces, edge, f1, f2):
    p = edge.positionAt(.5)
    n1 = np.array(faces[f1].normalAt(p).toTuple(), float)
    n2 = np.array(faces[f2].normalAt(p).toTuple(), float)
    t = np.array(edge.tangentAt(.5).toTuple(), float)
    d1 = np.cross(n1, t)
    d1 = d1 / max(np.linalg.norm(d1), 1e-12)
    step = 1e-3 * max(1.0, _scale(faces[f1]))
    if faces[f1].distance(cq.Vertex.makeVertex(*(np.array(p.toTuple(), float) + d1 * step))) > step * .1:
        d1 = -d1
    s = float(n2 @ d1)
    return 'tangent' if abs(s) < 2e-3 else ('concave' if s > 0 else 'convex')


def feature_faces(shape, seed):
    """Ściany otworu / kieszeni, do której należy ściana `seed` (indeks): ściany połączone krawędziami wklęsłymi albo
    stycznymi, otoczone wyłącznie krawędziami wypukłymi (brzeg otworu), razem z zaokrągleniami i fazami brzegu.
    Wskazana faza brzegu też wybiera cały otwór. None - to nie jest zamknięty otwór w bryle."""
    group = _feature_faces(shape, seed)
    if group or not 0 <= seed < len(shape.Faces()):
        return group
    faces = shape.Faces()
    edges = faces[seed].Edges()
    if len(edges) > 24:
        return None             # duża ściana z wieloma krawędziami (np. ścianka z wieloma otworami) nie jest fazą brzegu otworu
    ctx = _topology(shape)
    if ctx is None:
        return None
    faces, ancestors, index = ctx
    tried = set()
    for edge in edges:                          # faza brzegu: otwór sąsiada, do którego ta faza należy
        if not ancestors.Contains(edge.wrapped):
            continue
        for face in ancestors.FindFromKey(edge.wrapped):
            j = next((i for i in index.get(hash(face), ()) if faces[i].wrapped.IsSame(face)), None)
            if j is None or j == seed or j in tried:
                continue
            tried.add(j)
            if _faces_inward(shape, faces[j]):
                found = _feature_faces(shape, j)
                if found and seed in found:
                    return found
    return None


FEATURE_MAX_FACES = 160     # otwór / kieszeń ma najwyżej tyle ścian - większa grupa to wnętrze bryły, nie otwór (szybka rezygnacja)
_TOPOLOGY = {}


def _topology(shape):
    """Ściany, mapa krawędź -> ściany i indeks ścian bryły - liczone raz na bryłę (rozpoznawanie otworu pod kursorem pyta
    wiele razy o tę samą bryłę)."""
    hit = _TOPOLOGY.get(id(shape))
    if hit is not None and hit[0] is shape:
        return hit[1]
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    ctx = None
    if len(shape.Solids()) == 1:
        faces = shape.Faces()
        ancestors = TopTools_IndexedDataMapOfShapeListOfShape()
        TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, ancestors)
        index = {}
        for i, f in enumerate(faces):
            index.setdefault(hash(f.wrapped), []).append(i)
        ctx = (faces, ancestors, index)
    if len(_TOPOLOGY) > 8:
        _TOPOLOGY.clear()
    _TOPOLOGY[id(shape)] = (shape, ctx)
    return ctx


_FACE_FACTS = {}


def _face_fact(face, what):
    """Pole / punkt wewnętrzny ściany z pamięcią (wielokrotnie dla tych samych ścian przy rozpoznawaniu otworu)."""
    key = (hash(face.wrapped), what)
    for f, value in _FACE_FACTS.get(key, ()):
        if f.wrapped.IsSame(face.wrapped) and f.wrapped.Location().IsEqual(face.wrapped.Location()):
            return value
    value = float(face.Area()) if what == 'area' else face.Edges() if what == 'edges' else kernel._face_point(face)
    if len(_FACE_FACTS) > 20000:
        _FACE_FACTS.clear()
    _FACE_FACTS.setdefault(key, []).append((face, value))
    return value


def _feature_faces(shape, seed):
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    ctx = _topology(shape)
    if ctx is None:
        return None
    faces, ancestors, index = ctx
    if not 0 <= seed < len(faces):
        return None

    def number(face):
        return next((i for i in index.get(hash(face), ()) if faces[i].wrapped.IsSame(face)), None) if index.get(hash(face)) else next(i for i, x in enumerate(faces) if x.wrapped.IsSame(face))

    group, todo, not_bevel = {seed}, [seed], set()
    group_edges = len(faces[seed].Edges())
    while todo:
        f = todo.pop()
        for edge in faces[f].Edges():
            if not ancestors.Contains(edge.wrapped):
                continue
            others = [number(x) for x in ancestors.FindFromKey(edge.wrapped)]
            others = [o for o in others if o != f]
            if not others or others[0] in group:
                continue
            try:
                kind = _edge_kind(faces, edge, f, others[0])
            except Exception:
                return None
            if kind == 'tangent' and not _blend_like(shape, faces, ancestors, number, others[0]):
                continue          # przez styczną krawędź tylko do zaokrąglenia brzegu / ściany otworu, nie na zewnętrzną ścianę bryły
            if kind == 'convex' and others[0] not in not_bevel and faces[others[0]].geomType() in ('PLANE', 'CONE') \
                    and _faces_inward(shape, faces[f]):
                if _bevel_like(shape, faces, ancestors, number, others[0], group, group_edges):
                    kind = 'bevel'    # faza na brzegu otworu: ściana skośna w głąb otworu, między ścianą otworu a ścianą zewnętrzną
                else:
                    not_bevel.add(others[0])      # raz odrzucona ściana nie jest sprawdzana ponownie z każdej sąsiedniej ściany
            if kind != 'convex':
                group.add(others[0])
                group_edges += len(faces[others[0]].Edges())
                todo.append(others[0])
                if len(group) > max(2, min(len(faces) * .6, FEATURE_MAX_FACES)):
                    return None
    if len(group) >= len(faces) or not any(_faces_inward(shape, faces[i]) for i in group):
        return None
    return group


_RAYS = {}


def _ray_tool(shape):
    """Przecinanie promieniami tej samej bryły wiele razy: przygotowanie (klasyfikatory ścian) liczone raz na bryłę - przy bryle
    z setkami ścian każdy promień liczony od zera kosztował kilka ms, a rozpoznanie otworu pod kursorem puszcza ich dziesiątki."""
    hit = _RAYS.get(id(shape))
    if hit is not None and hit[0] is shape:
        return hit[1]
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    tool = IntCurvesFace_ShapeIntersector()
    tool.Load(shape.wrapped, 1e-7)
    if len(_RAYS) > 8:
        _RAYS.clear()
    _RAYS[id(shape)] = (shape, tool)
    return tool


def _ray_hits_again(shape, point, direction, eps):
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
    d = np.asarray(direction, float)
    d = d / max(np.linalg.norm(d), 1e-12)
    start = np.asarray(point, float) + d * eps
    line = gp_Lin(gp_Pnt(*[float(c) for c in start]), gp_Dir(*[float(c) for c in d]))
    try:
        tool = _ray_tool(shape)
        tool.Perform(line, 0.0, 1e100)
        if tool.IsDone():
            return any(tool.WParameter(i) > eps for i in range(1, tool.NbPnt() + 1))
    except Exception:
        pass
    from OCP.BRepIntCurveSurface import BRepIntCurveSurface_Inter
    inter = BRepIntCurveSurface_Inter()
    inter.Init(shape.wrapped, line, 1e-7)
    while inter.More():
        if inter.W() > eps:
            return True
        inter.Next()
    return False


def _bevel_like(shape, faces, ancestors, number, i, group, group_edges=None):
    """Ściana za wypukłą krawędzią otworu jest fazą jego brzegu: patrzy skośnie w głąb otworu - promień poprowadzony z niej
    w kierunku jej normalnej pozbawionej składowej wzdłuż sąsiedniej ściany zewnętrznej trafia w przeciwległą ścianę
    otworu. Zewnętrzna ściana bryły (promień ucieka w powietrze) - nie."""
    face = faces[i]
    edges = _face_fact(face, 'edges')
    if group_edges is None:
        group_edges = sum(len(_face_fact(faces[g], 'edges')) for g in group)
    if len(edges) > 2 * group_edges + 8:
        return False      # szybko: ściana ma dużo więcej krawędzi niż cały otwór - na pewno nie faza jego brzegu
    shared = 0
    for edge in edges:
        if ancestors.Contains(edge.wrapped) and any(number(x) in group for x in ancestors.FindFromKey(edge.wrapped)):
            shared += 1
    if len(edges) > 2 * shared + 8:
        return False      # faza to wąski pas wokół brzegu otworu (krawędzie: brzeg otworu + brzeg zewnętrzny); duża ściana
                          # z wieloma innymi krawędziami (np. ścianka wnętrza z innymi otworami) nie jest fazą
    outer = []
    for edge in edges:
        if not ancestors.Contains(edge.wrapped):
            continue
        for o in (number(x) for x in ancestors.FindFromKey(edge.wrapped)):
            if o != i and o not in group:
                outer.append(o)
    if not outer:
        return False
    big = max(outer, key=lambda o: _face_fact(faces[o], 'area'))
    if _face_fact(faces[big], 'area') < _face_fact(face, 'area'):
        return False                              # faza jest mała w porównaniu ze ścianą zewnętrzną
    p = _face_fact(face, 'point')
    try:
        n = np.array(face.normalAt(cq.Vector(*p)).toTuple(), float)
        m = np.array(faces[big].normalAt(cq.Vector(*_face_fact(faces[big], 'point'))).toTuple(), float)
    except Exception:
        return False
    m = m / max(np.linalg.norm(m), 1e-12)
    d = n - m * float(n @ m)
    if np.linalg.norm(d) < .3:
        return False                              # ściana prawie równoległa do zewnętrznej - to nie faza otworu
    return _ray_hits_again(shape, p, d, 1e-4 * max(1.0, _scale(shape)))


def _blend_like(shape, faces, ancestors, number, i):
    """Ściana za styczną krawędzią należy do otworu: zaokrąglenie brzegu (bez wypukłych krawędzi) albo ściana patrząca
    w głąb bryły (np. prosta ścianka owalnego otworu). Zewnętrzna ściana bryły (z wypukłymi krawędziami) - nie."""
    if _faces_inward(shape, faces[i]):
        return True
    for edge in faces[i].Edges():
        if not ancestors.Contains(edge.wrapped):
            continue
        others = [number(x) for x in ancestors.FindFromKey(edge.wrapped)]
        others = [o for o in others if o != i]
        if others:
            try:
                if _edge_kind(faces, edge, i, others[0]) == 'convex':
                    return False
            except Exception:
                return False
    return True


def _faces_inward(shape, face):
    """Czy ściana patrzy w głąb bryły (ściana otworu): prosta wychodząca z niej na zewnątrz materiału trafia z powrotem w bryłę."""
    p = _face_fact(face, 'point')
    n = np.array(face.normalAt(cq.Vector(*p)).toTuple(), float)
    eps = 1e-4 * max(1.0, _scale(shape))
    return _ray_hits_again(shape, p, n, eps)


def feature_split(shape, ids):
    """(bryła bez otworu, bryła otworu): otwór zapełniony (usunięte jego ściany) i materiał, którego brakuje."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
    from OCP.TopTools import TopTools_ListOfShape
    faces = shape.Faces()
    remove = TopTools_ListOfShape()
    for i in ids:
        remove.Append(faces[i].wrapped)
    maker = BRepAlgoAPI_Defeaturing()
    maker.SetShape(shape.wrapped)
    maker.AddFacesToRemove(remove)
    maker.SetRunParallel(False)
    maker.Build()
    if not maker.IsDone():
        raise kernel.CadError('Tego otworu nie da się wyodrębnić z bryły.')
    filled = cq.Shape.cast(maker.Shape())
    # brakujący materiał liczony tylko w pudełku wokół ścian otworu (dużo szybciej niż różnica całych brył)
    box = kernel.bounds(cq.Compound.makeCompound([faces[i] for i in ids]))
    pad = max(1.0, 0.05 * max(box.xlen, box.ylen, box.zlen))
    cage = cq.Solid.makeBox(box.xlen + 2 * pad, box.ylen + 2 * pad, box.zlen + 2 * pad, cq.Vector(box.xmin - pad, box.ymin - pad, box.zmin - pad))
    try:
        hole = cage.intersect(filled).cut(cage.intersect(shape))
    except Exception:
        hole = filled.cut(shape)
    if hole.Volume() < 1e-9:
        raise kernel.CadError('Tego otworu nie da się wyodrębnić z bryły.')
    return filled, hole


def face_at_point(shape, point, tol=None):
    """Indeks ściany, na której leży punkt (najbliższa ściana; None - punkt nie leży na bryle)."""
    vertex = cq.Vertex.makeVertex(*[float(c) for c in point])
    tol = tol or 1e-3 * max(1.0, _scale(shape))
    best = None
    for i, f in enumerate(shape.Faces()):
        d = f.distance(vertex)
        if d <= tol and (best is None or d < best[0]):
            best = (d, i)
    return None if best is None else best[1]


class BlendCollision(kernel.CadError):
    """Przesunięty otwór z zaokrągleniem / fazą brzegu nachodzi na inny otwór albo wychodzi poza bryłę."""
    def __init__(self, message, blends=()):
        super().__init__(message)
        self.blends = list(blends)       # punkty na ścianach zaokrąglenia (do odszukania kroku, który je zrobił)


def hole_blends(shape, group):
    """Ściany zaokrąglenia / fazy brzegu otworu: należą do otworu i stykają się (stycznie) ze ścianą spoza otworu."""
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    faces = shape.Faces()
    ancestors = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, ancestors)
    out = []
    for i in group:
        tangent_out = convex_out = convex_in = False
        for edge in faces[i].Edges():
            if not ancestors.Contains(edge.wrapped):
                continue
            others = [next(j for j, x in enumerate(faces) if x.wrapped.IsSame(f)) for f in ancestors.FindFromKey(edge.wrapped)]
            others = [o for o in others if o != i]
            if not others:
                continue
            try:
                kind = _edge_kind(faces, edge, i, others[0])
            except Exception:
                continue
            if others[0] in group:
                convex_in |= kind == 'convex'
            else:
                tangent_out |= kind == 'tangent'
                convex_out |= kind == 'convex'
        if tangent_out or (convex_out and convex_in):      # zaokrąglenie brzegu albo faza (skośna ściana między otworem a zewnętrzną)
            out.append(i)
    return out


def _remove_faces(shape, ids):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
    from OCP.TopTools import TopTools_ListOfShape
    faces = shape.Faces()
    remove = TopTools_ListOfShape()
    for i in ids:
        remove.Append(faces[i].wrapped)
    maker = BRepAlgoAPI_Defeaturing()
    maker.SetShape(shape.wrapped)
    maker.AddFacesToRemove(remove)
    maker.SetRunParallel(False)
    maker.Build()
    if not maker.IsDone():
        raise kernel.CadError('Nie udało się usunąć zaokrąglenia otworu.')
    return kernel.valid(cq.Shape.cast(maker.Shape()))


def _nearest_feature(shape, point, tries=8):
    """Ściany otworu / kieszeni najbliższej punktowi (punkt nie leży już na bryle) albo None."""
    vertex = cq.Vertex.makeVertex(*[float(c) for c in point])
    faces = shape.Faces()
    order = sorted(range(len(faces)), key=lambda i: faces[i].distance(vertex))
    for i in order[:tries]:
        try:
            ids = feature_faces(shape, i)
        except Exception:
            ids = None
        if ids:
            return ids
    return None


def featmove_shape(shape, recipe, strict=False):
    """Bryła z przesuniętym / obróconym otworem. Otwór z zaokrągleniem brzegu, który po przesunięciu nachodziłby na inny
    otwór: strict - BlendCollision (narzędzie decyduje), inaczej otwór przesuwa się bez zaokrąglenia (ostre krawędzie)."""
    seed = face_at_point(shape, recipe['point'])
    ids = feature_faces(shape, seed) if seed is not None else None
    if not ids:
        ids = _nearest_feature(shape, recipe['point'])     # bryła zmieniona wcześniej (np. wyższa): otwór najbliżej zapisanego punktu
    if not ids:
        raise kernel.CadError('Otwór przesuwany w tym kroku już nie istnieje.')
    v = tuple(float(c) for c in recipe['v'])
    tr, rot = (v, (0, 0, 0)) if recipe['mode'] == 'move' else ((0, 0, 0), v)

    def moved_out(base, group, split=None):
        filled, hole = split or feature_split(base, group)
        moved = kernel.transform(hole, tr, rot, recipe.get('center'))
        return kernel.valid(filled.cut(moved)), filled

    blends = hole_blends(shape, ids)
    faces = shape.Faces()
    split = feature_split(shape, ids)
    if blends:
        filled, hole = split
        if not _blends_fit(filled, faces, blends, kernel.transform_matrix(hole, tr, rot, recipe.get('center'))):
            if strict:
                raise BlendCollision('Zaokrąglenie brzegu otworu nachodziłoby na inny otwór albo wychodziło poza bryłę.',
                                     [tuple(kernel._face_point(faces[i])) for i in blends])
            sharp = _remove_faces(shape, blends)
            seed = face_at_point(sharp, recipe['point'])
            group = feature_faces(sharp, seed) if seed is not None else _nearest_feature(sharp, recipe['point'])
            if not group:
                raise kernel.CadError('Otwór przesuwany w tym kroku już nie istnieje.')
            return moved_out(sharp, group)[0]
    return moved_out(shape, ids, split)[0]


def _blends_fit(filled, faces, blends, matrix):
    """Czy zaokrąglenia brzegu otworu po przesunięciu nadal leżą w materiale bryły z wypełnionym otworem (nie nachodzą na
    inny otwór ani nie wychodzą poza bryłę): próbki wnętrza każdej ściany zaokrąglenia muszą być wewnątrz bryły."""
    from OCP.BRepTools import BRepTools
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    matrix = np.asarray(matrix, float)
    for i in blends:
        face = faces[i]
        u0, u1, v0, v1 = BRepTools.UVBounds_s(face.wrapped)
        surf = BRepAdaptor_Surface(face.wrapped)
        for a in np.linspace(.1, .9, 7):
            for b in (.25, .5, .75):
                try:
                    pnt = surf.Value(u0 + a * (u1 - u0), v0 + b * (v1 - v0))
                    p = np.array([pnt.X(), pnt.Y(), pnt.Z()], float)
                    if face.distance(cq.Vertex.makeVertex(*p)) > 1e-6:
                        continue            # punkt poza obrysem ściany (ściana przycięta)
                except Exception:
                    continue
                q = matrix[:3, :3] @ p + matrix[:3, 3]
                if kernel.point_state(filled, tuple(float(c) for c in q)) != 'in':
                    return False
    return True
def run_featmove(bodies, recipe):
    """Przesunięcie / obrót otworu albo kieszeni wewnątrz bryły: otwór wskazany punktem na jednej z jego ścian."""
    body = _body(bodies, recipe['id'])
    return _replace(bodies, body.changed(featmove_shape(body.shape, recipe)))


def strip_blend_edges(states, j, points, hole, constraints=(), job=None):
    """Krok j (zaokrąglenie / faza) bez krawędzi brzegu otworu `hole` (bryła otworu przed przesunięciem); gdy nic nie
    zostaje - krok znika z historii. Dalsze kroki przeliczone. Zwraca (nowa oś czasu, liczba nieprzeliczonych)."""
    info = dict(states[j][1])
    recipe = info.get('op') or {}
    tol = 1e-3 * max(1.0, _scale(hole)) + 1e-4
    keep = []
    for u in _mod_units(recipe):
        where, n, e = u
        if e == 'verts':
            keep.append(u)
            continue
        refs = recipe['groups'][n]['edges'] if where == 'groups' else recipe['items'][n]['edges'] if where == 'items' else recipe.get('edges') or ()
        if where == 'verts':
            keep.append(u)
            continue
        mid = refs[e]['mid'] if isinstance(refs[e], dict) else refs[e]
        if hole.distance(cq.Vertex.makeVertex(*[float(c) for c in mid])) > tol:
            keep.append(u)
    reduced = _mod_subset(recipe, keep)
    if reduced is None:
        tail, failed = rebuild(states[j - 1][0], _steps(states, range(j + 1, len(states))), constraints, job)
        return list(states[:j]) + tail, failed
    info['op'] = reduced
    steps = [(states[j - 1][0], states[j][0], info, states[j][1]), *_steps(states, range(j + 1, len(states)))]
    tail, failed = rebuild(states[j - 1][0], steps, constraints, job)
    return list(states[:j]) + tail, failed


def tilt_frame(shape, face):
    """Układ pochylanej ściany: (środek, oś U, oś V, normalna na zewnątrz, umin, umax, vmin, vmax) - wyznaczany tak samo
    przy każdym przeliczeniu (oś U pozioma, jak przy szkicu na ścianie)."""
    n = outward_normal(shape, face)
    frame = kernel.face_frame(face.Center().toTuple(), n)
    o, x, y = (np.array(c, float) for c in (frame.origin, frame.xdir, frame.ydir))
    pts = np.array([v.toTuple() for v in face.Vertices()] + [e.positionAt(t).toTuple() for e in face.Edges() for t in (.25, .5, .75)], float)
    us, vs = (pts - o) @ x, (pts - o) @ y
    return o, x, y, n, float(us.min()), float(us.max()), float(vs.min()), float(vs.max())


def tilt_points(frame, heights):
    """Trzy punkty nowej płaszczyzny ściany. heights: podniesienie krawędzi [U-, U+, V-, V+] (mm, + na zewnątrz bryły);
    przeciwległa krawędź zostaje na miejscu (oś obrotu), dwa kierunki się sumują."""
    o, x, y, n, u0, u1, v0, v1 = frame
    a, b, c, d = (float(h) for h in heights)
    w, h = max(u1 - u0, 1e-9), max(v1 - v0, 1e-9)

    def z(u, v):
        return a * (u1 - u) / w + b * (u - u0) / w + c * (v1 - v) / h + d * (v - v0) / h

    return [o + x * u + y * v + n * z(u, v) for u, v in ((u0, v0), (u1, v0), (u0, v1))]


def tilt_face(shape, face, heights):
    """Pochylenie płaskiej ściany: nowa płaszczyzna ściany, a bryła rozciąga się do niej (ściany boczne idą wzdłuż
    normalnej ściany - przybywa materiału po jednej stronie, ubywa po drugiej)."""
    frame = tilt_frame(shape, face)
    o, x, y, n = frame[:4]
    p0, p1, p2 = tilt_points(frame, heights)
    m = np.cross(p1 - p0, p2 - p0)
    m = m / max(np.linalg.norm(m), 1e-12)
    if float(m @ n) < 0:
        m = -m
    box = kernel.bounds(shape)
    big = max(box.xlen, box.ylen, box.zlen) * 4 + abs(sum(abs(float(h)) for h in heights)) * 4 + 10
    if float(m @ n) < .05:
        raise kernel.CadError('Ściana pochylona prawie do pionu - zmniejsz pochylenie.')
    out_prism = cq.Solid.extrudeLinear(face, cq.Vector(*(n * big)))
    in_prism = cq.Solid.extrudeLinear(face, cq.Vector(*(-n * big)))
    plane = cq.Plane(origin=cq.Vector(*p0), xDir=cq.Vector(*_unit(p1 - p0)), normal=cq.Vector(*m))
    sheet = cq.Face.makePlane(4 * big, 4 * big, basePnt=cq.Vector(*p0), dir=cq.Vector(*m))
    inside = cq.Solid.extrudeLinear(sheet, cq.Vector(*(-m * 2 * big)))
    outside = cq.Solid.extrudeLinear(sheet, cq.Vector(*(m * 2 * big)))
    add = out_prism.intersect(inside)
    remove = in_prism.intersect(outside)
    result = shape
    if add.Volume() > 1e-9:
        result = result.fuse(add)
    if remove.Volume() > 1e-9:
        result = result.cut(remove)
    try:
        result = result.clean()
    except Exception:
        pass
    solids = result.Solids()
    if len(solids) == 1:
        result = solids[0]
    return kernel.valid(result)


TWIST_DEFAULTS = dict(range_from=0.0, range_to=1.0, kind='linear', power=2.0, anchor='start', tolerance=0.01)


def twist_source(shape):
    """Kształt źródłowy skręcenia zapisany jako tekst (BREP skompresowany zlib, base64) - do meta bryły i przepisu."""
    import base64
    import zlib
    return base64.b64encode(zlib.compress(kernel._brep_bytes(shape), 9)).decode('ascii')


def twist_source_shape(text):
    import base64
    import zlib
    return kernel._from_brep(zlib.decompress(base64.b64decode(text)))


def twist_params(recipe):
    """Parametry kroku TWIST z wartościami domyślnymi (starsze przepisy z 0.5.37-0.5.39 nie mają zakotwiczenia i tolerancji)."""
    params = dict(TWIST_DEFAULTS)
    params.update({k: v for k, v in recipe.items() if k in TWIST_DEFAULTS and v is not None})
    params['angle'] = float(recipe['angle'])
    params['axis'] = dict(recipe['axis'])
    for key in ('range_from', 'range_to', 'power', 'tolerance'):
        params[key] = float(params[key])
    if not 1e-5 <= params['tolerance'] <= 1.0:
        raise kernel.CadError('Tolerancja skręcenia musi być między 0,00001 a 1 mm.')
    return params


def _twist_part(params, source):
    """Pole jednego zapisanego skręcenia (z meta / stosu) - oś zapisana wprost (punkt i kierunek), zakres na źródle."""
    from . import twist as tw
    axis = dict(kind='points', p=list(params['origin']), d=list(params['direction']), reverse=False)
    return tw.field(axis, source, float(params['angle']), float(params.get('range_from', 0.0)), float(params.get('range_to', 1.0)),
                    params.get('kind', 'linear'), float(params.get('power', 2.0)), params.get('anchor', 'start'))


def run_twist(bodies, recipe, cancel=None):
    """TWIST - skręcenie bryły (rccad.twist_occ). Przepis: id (bryła źródłowa), angle (°), axis (opis osi jak
    rccad.twist.resolve: kind, axis, p, d, reverse), origin / direction (oś wyznaczona przy zatwierdzeniu - informacyjnie),
    range_from / range_to (część długości 0..1), kind (rozkład), power, anchor ('start' / 'center' / 'end'),
    tolerance (mm - dopuszczalna odchyłka powierzchni), source (opcjonalnie: kształt źródłowy zamiast bieżącego - przebudowa
    bryły wstawionej z biblioteki) i stack (wcześniejsze skręcenia tego źródła). Wynik pamięta parametry, kształt źródłowy
    i stos w meta['twist'] (edycja bez kroku historii).

    Ponowne skręcenie już skręconej bryły (meta['twist'] - kształt bez zmian od skręcenia) wokół tej samej osi: jedno
    złożone skręcenie kształtu źródłowego (rccad.twist_math.CompositeField), a nie skręcanie już skręconej bryły.
    Bryła źródłowa jest kopiowana przed liczeniem (BRepBuilderAPI_Copy) - obliczenia w wątku roboczym nie zapisują
    niczego (np. siatki) w kształcie, który w tym czasie wyświetla okno."""
    from . import twist as tw
    from . import twist_math as tm
    from . import twist_occ
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    body = _body(bodies, recipe['id'])
    if body.kind != 'solid':
        raise kernel.CadError('TWIST skręca tylko bryły.')
    p = twist_params(recipe)
    if len(recipe.get('ids') or ()) > 1:
        return _twist_group(bodies, recipe, p, cancel)
    prev = (body.meta or {}).get('twist')
    if recipe.get('source'):
        source_text, stack = recipe['source'], list(recipe.get('stack') or [])
    elif prev:
        source_text = prev['source']
        stack = [*(prev.get('stack') or []), {k: v for k, v in prev.items() if k not in ('source', 'stack')}]
    else:
        source_text, stack = None, []
    source = twist_source_shape(source_text) if source_text else cq.Shape.cast(BRepBuilderAPI_Copy(body.shape.wrapped).Shape())
    if stack:
        o, d = tw.resolve(p['axis'], body.shape)
        last = stack[-1]
        if p['axis'].get('kind', 'global') in ('global', 'local') and abs(abs(float(np.dot(d, last['direction']))) - 1) < 1e-9:
            o = np.asarray(last['origin'], float)              # oś globalna / lokalna: ta sama prosta co poprzednie skręcenie
        axis = dict(kind='points', p=[float(c) for c in o], d=[float(c) for c in d], reverse=False)
        new = tw.field(axis, source, p['angle'], p['range_from'], p['range_to'], p['kind'], p['power'], p['anchor'])
        box = kernel.bounds(source)
        try:
            field = tm.compose([_twist_part(e, source) for e in stack] + [new], max(box.xlen, box.ylen, box.zlen))
        except tm.TwistParamError as exc:
            raise kernel.CadError(str(exc)) from None
        origin, direction = new.origin, new.direction
    else:
        field = tw.field(p['axis'], source, p['angle'], p['range_from'], p['range_to'], p['kind'], p['power'], p['anchor'])
        origin, direction = field.origin, field.direction
    shape = twist_occ.twist_solid(source, field, p['tolerance'], cancel)
    result = body.changed(shape)
    meta = dict(p, origin=[float(c) for c in origin], direction=[float(c) for c in direction],
                source=source_text or twist_source(source), stack=stack)
    return _replace(bodies, replace(result, meta=dict(result.meta or {}, twist=meta)))


def _twist_group(bodies, recipe, p, cancel):
    """TWIST połączonych brył (Edycja → Połącz) / grupy: jedno pole skręcenia liczone dla wspólnego zasięgu wszystkich
    brył (zakres, oś lokalna i zakotwiczenie dotyczą całości), a każda bryła skręcana tym samym polem - złączenia
    zostają na swoich miejscach. Bryły skręcone wcześniej osobno nie są tu obsługiwane."""
    from . import twist as tw
    from . import twist_occ
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    members = [_body(bodies, i) for i in recipe['ids']]
    for member in members:
        if member.kind != 'solid':
            raise kernel.CadError('TWIST skręca tylko bryły.')
        if (member.meta or {}).get('twist'):
            raise kernel.CadError('Jedna z połączonych brył jest już skręcona osobno. Rozłącz bryły albo cofnij tamto skręcenie.')
    copies = [cq.Shape.cast(BRepBuilderAPI_Copy(m.shape.wrapped).Shape()) for m in members]
    reference = cq.Compound.makeCompound(copies)
    field = tw.field(p['axis'], reference, p['angle'], p['range_from'], p['range_to'], p['kind'], p['power'], p['anchor'])
    out = list(bodies)
    for member, source in zip(members, copies):
        shape = twist_occ.twist_solid(source, field, p['tolerance'], cancel)
        out = _replace(out, member.changed(shape))
    return out


def run_tilt(bodies, recipe):
    """Pochylenie ściany bryły (narzędzie Pochylenie ścianki)."""
    body = _body(bodies, recipe['id'])
    face = match_face(body.shape, recipe['face'])[0]
    return _replace(bodies, body.changed(tilt_face(body.shape, face, recipe['heights'])))


def outward_normal(shape, face, normal=None):
    """Normalna płaskiej ściany skierowana na zewnątrz bryły."""
    n = _unit(normal if normal is not None else face.normalAt(face.Center()).toTuple())
    if kernel.is_triangle_mesh(shape):
        return n            # siatka STL: ściana zbudowana z trójkątów ma ich normalną (na zewnątrz modelu)
    c = np.array(face.Center().toTuple(), float)
    eps = 1e-3 * max(1.0, _scale(shape))
    try:
        if kernel.point_state(shape, c + n * eps) == 'in' and kernel.point_state(shape, c - n * eps) != 'in':
            n = -n
    except Exception:
        pass
    return n


def _rotation_between(a, b):
    """Macierz obrotu 3x3 przeprowadzająca wektor jednostkowy a na b (najkrótszy obrót; dla przeciwnych - 180° wokół prostopadłej)."""
    a, b = _unit(a), _unit(b)
    c = float(np.clip(a @ b, -1.0, 1.0))
    if c > 1 - 1e-12:
        return np.eye(3)
    if c < -1 + 1e-12:
        helper = np.array([1.0, 0, 0]) if abs(a[0]) < .9 else np.array([0, 1.0, 0])
        axis = _unit(np.cross(a, helper))
        return 2 * np.outer(axis, axis) - np.eye(3)
    v = np.cross(a, b)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * (1 / (1 + c))


def _axis_rotation(axis, degrees):
    """Macierz obrotu o kąt (stopnie) wokół osi przechodzącej przez początek układu (wzór Rodriguesa)."""
    k = _unit(axis)
    a = np.radians(float(degrees))
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * (K @ K)


def placement(mode, face, normal, target, tnormal, spin=0.0):
    """Macierz 3x4 przekształcenia przesuwanej bryły.
    mate (Dopasowanie): ściana obraca się tak, by patrzeć wprost na ścianę docelową (normalne przeciwne), a jej środek trafia
    w środek ściany docelowej - bryły stykają się tymi ścianami. align (Wyrównanie): bez obrotu, przesunięcie wzdłuż normalnej
    ściany wzorcowej, aż obie ściany leżą na tej samej wysokości (w jednej płaszczyźnie)."""
    ca, cb = (np.array(f.Center().toTuple(), float) for f in (face, target))
    na, nb = _unit(normal), _unit(tnormal)
    if mode == 'align':
        R, t = np.eye(3), float((cb - ca) @ nb) * nb
    elif mode == 'mate':
        # spin: dodatkowy obrót (np. co 45°) wokół normalnej ściany docelowej przez jej środek - ściany dalej przylegają
        R = _axis_rotation(nb, spin) @ _rotation_between(na, -nb)
        t = cb - R @ ca
    else:
        raise kernel.CadError('Nieznany rodzaj dopasowania.')
    return np.hstack([R, t.reshape(3, 1)])


def apply_placement(shape, matrix):
    """Sztywne przekształcenie bryły (obrót + przesunięcie) macierzą 3x4; obrót ortonormalizowany przed użyciem."""
    from OCP.gp import gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    M = np.asarray(matrix, float)
    u, _, vt = np.linalg.svd(M[:, :3])
    R = u @ vt
    if np.linalg.det(R) < 0:
        raise kernel.CadError('Nieprawidłowe przekształcenie bryły.')
    trsf = gp_Trsf()
    trsf.SetValues(*[float(R[i, j]) if j < 3 else float(M[i, 3]) for i in range(3) for j in range(4)])
    return shape.moved(cq.Location(trsf))      # sztywny ruch: nowe położenie bez kopiowania geometrii (natychmiast, także STL)


def cyl_ref(info):
    """Zapis walcowej ściany w kroku Dopasowania (oś, promień, zakres) - odnajdywany od nowa po zmianie wcześniejszych kroków."""
    return dict(cyl={k: (list(map(float, info[k])) if k in ('origin', 'axis') else info[k]) for k in ('origin', 'axis', 'radius', 'internal', 't0', 't1', 'full') if k in info})


def resolve_cyl(shape, ref):
    """Aktualny opis walca zapisanego w ref['cyl'] (ta sama oś i promień, a po zmianie otworu - najbliższy podobny walec)."""
    from . import threads as thr
    c = ref['cyl']
    info = thr.find_cylinder(shape, c['origin'], c['axis'], c['radius']) or thr.find_cylinder_near(shape, c['origin'], c['axis'], c['radius'], c.get('internal'))
    if info is None:
        raise kernel.CadError('Nie znaleziono wskazanego walca (otworu albo wałka). Wskaż go od nowa.')
    return info


def _cyl_centre(info):
    o, a = np.asarray(info['origin'], float), _unit(info['axis'])
    return o + a * (float(info['t0']) + float(info['t1'])) / 2.0, a


def cylinder_placement(mode, info, tinfo, spin=0.0, flip=False):
    """Macierz 3x4 ułożenia walca współosiowo z walcem docelowym (np. wałek w otworze): osie się pokrywają, a środki ścian walcowych
    spotykają wzdłuż osi; nie ma znaczenia, który walec ma większą średnicę. Kierunek osi wybierany jest tak, by obrót był najmniejszy
    (flip - odwrócenie o 180°). align (Wyrównanie): sam ruch w poprzek osi, bez obrotu - osie muszą być równoległe."""
    ca, na = _cyl_centre(info)
    cb, nb = _cyl_centre(tinfo)
    if mode == 'align':
        if abs(abs(float(na @ nb)) - 1.0) > 1e-6:
            raise kernel.CadError('Wyrównanie walców wymaga równoległych osi - użyj Dopasowania.')
        d = cb - ca
        return np.hstack([np.eye(3), (d - float(d @ nb) * nb).reshape(3, 1)])
    target_axis = nb if float(na @ nb) >= 0 else -nb
    if flip:
        target_axis = -target_axis
    R = _axis_rotation(nb, spin) @ _rotation_between(na, target_axis)
    return np.hstack([R, (cb - R @ ca).reshape(3, 1)])


def mate_matrix(bodies, recipe):
    """(bryła, macierz 3x4) Dopasowania / Wyrównania - samo położenie, bez zmiany kształtu (podgląd i krok liczą to samo)."""
    if recipe.get('plane'):          # ściana kładzie się na jednej z trzech płaszczyzn (odległość 0 od jej powierzchni)
        body = _body(bodies, recipe['id'])
        if 'cyl' in recipe['face']:
            raise kernel.CadError('Na płaszczyźnie układa się płaska ściana - wskaż płaską ścianę albo walec w drugiej bryle.')
        face, _ = match_face(body.shape, recipe['face'])
        frame = kernel.frame_of(recipe['plane'])
        n, o = _unit(np.array(frame.normal, float)), np.array(frame.origin, float)
        centre = kernel.bounds(body.shape).center if kernel.is_triangle_mesh(body.shape) else body.shape.Center()
        side = 1.0 if float((np.array(centre.toTuple(), float) - o) @ n) >= -1e-9 else -1.0    # bryła zostaje po swojej stronie
        ca = np.array(face.Center().toTuple(), float)
        spot = ca - float((ca - o) @ n) * n

        class _Spot:
            def Center(self):
                return type('P', (), {'toTuple': lambda _s: tuple(float(c) for c in spot)})()

        return body, placement(recipe['mode'], face, outward_normal(body.shape, face), _Spot(), side * n, float(recipe.get('spin', 0.0)))
    body, target = _body(bodies, recipe['id']), _body(bodies, recipe['target'])
    if body.id == target.id:
        raise kernel.CadError('Wybierz ściany dwóch różnych brył.')
    if 'cyl' in recipe['face'] or 'cyl' in recipe['tface']:
        if 'cyl' not in recipe['face'] or 'cyl' not in recipe['tface']:
            raise kernel.CadError('Walec dopasowuje się do walca (wskaż walcowe ściany obu brył) - płaskiej ściany nie da się połączyć z walcem.')
        return body, cylinder_placement(recipe['mode'], resolve_cyl(body.shape, recipe['face']), resolve_cyl(target.shape, recipe['tface']),
                                        float(recipe.get('spin', 0.0)), bool(recipe.get('flip')))
    face, _ = match_face(body.shape, recipe['face'])
    tface, _ = match_face(target.shape, recipe['tface'])
    return body, placement(recipe['mode'], face, outward_normal(body.shape, face), tface, outward_normal(target.shape, tface),
                           float(recipe.get('spin', 0.0)))


def run_mate(bodies, recipe):
    """Dopasowanie / Wyrównanie: przesuwana bryła ustawiana względem ściany innej bryły (ściany odszukiwane na nowo, więc krok
    przeżywa zmianę wcześniejszych kroków). Sztywny ruch: zmienia się położenie kształtu, a siatka jest przesuwana."""
    body, matrix = mate_matrix(bodies, recipe)
    out = _replace(bodies, body.placed(apply_placement(body.shape, matrix), matrix))
    for identifier in recipe.get('ids') or ():        # połączone bryły (Edycja → Połącz) / grupa: ten sam ruch dla wszystkich
        if identifier == body.id:
            continue
        if identifier == recipe.get('target'):
            raise kernel.CadError('Ściana docelowa należy do przesuwanej grupy. Wybierz ścianę bryły spoza połączenia.')
        other = _body(out, identifier)
        out = _replace(out, other.placed(apply_placement(other.shape, matrix), matrix))
    return out


def run_mirror(bodies, recipe):
    body = _body(bodies, recipe['id'])
    shape = kernel.mirror_plane(body.shape, recipe['normal'], recipe['origin'])
    if recipe.get('join') and body.kind == 'solid':
        return _replace(bodies, body.changed(kernel.boolean('union', body.shape, [shape])))
    mirrored = Body(body.name + ' — odbicie', shape, body.kind, body.plane, id=recipe.get('out') or uuid.uuid4().hex, color=body.color,
                    threads=_moved_threads(body.threads, _mirror_matrix(recipe['normal'], recipe['origin']))).prepared()
    if recipe.get('keep'):
        return [*bodies, mirrored]
    if recipe.get('same_id'):          # odbicie bez kopii: obiekt zostaje tym samym obiektem (dalsze kroki go znajdują)
        mirrored = replace(mirrored, id=body.id, name=body.name, folder=body.folder, group=body.group)
    return [mirrored if b.id == body.id else b for b in bodies]


def split_shapes(bodies, recipe):
    """Części bryły po przecięciu: [(kształt, strona)] wg metody z kroku."""
    body = _body(bodies, recipe['id'])
    method = recipe['method']
    if method in ('plane', 'face'):
        n = np.array(recipe['normal'], float)
        n = n / np.linalg.norm(n)
        origin = np.array(recipe['origin'], float) + n * float(recipe.get('offset', 0.0))
        return kernel.split_plane(body.shape, n, origin)
    if method == 'sketch':
        tool = _body(bodies, recipe['tool'])
        members = [b.shape for b in bodies if tool.group and b.group == tool.group and b.kind == 'sketch' and b.visible] or [tool.shape]
        try:
            normal = np.asarray(kernel.frame_of(tool.plane).normal, float)   # płaszczyzna szkicu - także dla pojedynczej linii
        except Exception:
            normal = None
        return kernel.split_sketch(body.shape, members[0] if len(members) == 1 else kernel.compound(members), normal)
    if method == 'body':
        return kernel.split_body(body.shape, _body(bodies, recipe['tool']).shape)
    raise kernel.CadError('Nieznana metoda przecięcia.')


def _joint_spec(recipe):
    from . import joints
    return joints.spec_of(recipe)


def run_split(bodies, recipe):
    """Przetnij bryłę: części stają się osobnymi bryłami (największa zachowuje identyfikator). keep: 'both' albo strona 1 / 2.
    Użyty szkic wygasa; bryła-narzędzie zostaje."""
    body = _body(bodies, recipe['id'])
    keep = recipe.get('keep', 'both')
    pairs = split_shapes(bodies, recipe)
    dowels = []
    joint = _joint_spec(recipe) if keep == 'both' else None
    if joint is not None:                       # łączniki między rozdzielonymi częściami (męska / żeńska strona, luz do druku 3D)
        from . import joints
        n = np.array(recipe['normal'], float)
        n = n / np.linalg.norm(n)
        pairs, dowels, _ = joints.apply(pairs, n, np.array(recipe['origin'], float) + n * float(recipe.get('offset', 0.0)), joint)
    parts = [s for s, side in pairs if keep == 'both' or side == int(keep)]
    if not parts:
        raise kernel.CadError('Po tej stronie cięcia nie ma żadnej części bryły.')
    parts.sort(key=lambda s: -s.Volume())
    seed = recipe.get('out') or body.id
    new = [body.changed(part) if n == 0 else Body(f'{body.name} — część {n + 1}', part, 'solid', body.plane, id=stable_id(f'{seed}:split', n), color=body.color).prepared()
           for n, part in enumerate(parts)]
    new += [Body(f'{body.name} — kołek {n + 1}', shape, 'solid', body.plane, id=stable_id(f'{seed}:dowel', n), color=body.color).prepared()
            for n, shape in enumerate(dowels)]
    out = []
    for b in bodies:
        if b.id == body.id:
            out.extend(new)
        elif recipe['method'] == 'sketch' and (b.id == recipe.get('tool') or (b.group and b.group == _body(bodies, recipe['tool']).group)):
            out.append(replace(b, visible=False))
        else:
            out.append(b)
    return out


def run_stlcut(bodies, recipe):
    """Różnica z STL: bryła bazowa minus kształt siatek STL (narzędzia). Wynik zawsze bryłą matematyczną (BREP).
    keep: siatki STL zostają na polu roboczym."""
    from . import meshbool
    base = _body(bodies, recipe['base'])
    if base.kind != 'solid':
        raise kernel.CadError('Wycinać siatką STL można tylko w bryle.')
    shape, kind, skipped = base.shape, 'solid', 0
    for identifier in recipe['tools']:
        tool = _body(bodies, identifier)
        shape, kind, missing = meshbool.subtract(shape, tool.shape)
        skipped += missing
    changed = base.changed(shape)          # wynik zawsze bryłą (BREP) - dalej działają na niej wszystkie operacje
    result = replace(changed, meta=dict(changed.meta or {}, stlcut={'skipped': skipped})) if skipped else changed
    gone = set(recipe['tools'])
    return [result if b.id == base.id else b for b in bodies if recipe.get('keep') or b.id not in gone]


def run_bool(bodies, recipe):
    if recipe.get('op') == 'stlcut':
        return run_stlcut(bodies, recipe)
    bases = [i for i in (recipe.get('bases') or ()) if i != recipe['base']]
    if bases and recipe['op'] != 'union':
        # baza to połączone bryły (Edycja → Połącz): każda z nich jest cięta / przecinana tymi samymi narzędziami
        out = list(bodies)
        for n, i in enumerate([recipe['base'], *bases]):
            last = n == len(bases)
            out = list(run_bool(out, dict(recipe, base=i, bases=[], keep=recipe.get('keep') or not last)))
        return out
    if bases:
        recipe = dict(recipe, tools=[*bases, *recipe['tools']], bases=[])
    base = _body(bodies, recipe['base'])
    tools = [_body(bodies, i) for i in recipe['tools']]
    result = base.changed(kernel.boolean(recipe['op'], base.shape, [t.shape for t in tools]))
    if recipe['op'] == 'subtract' and any(t.threads for t in tools):
        from . import threads as th        # wycięcie bryłą z gwintem: w otworze zostaje gwint wewnętrzny
        made = th.cut_threads(base.shape, [g for t in tools for g in t.threads])
        if made:
            result = replace(result, threads=(*result.threads, *made))
    gone = set(recipe['tools'])
    if recipe['op'] == 'union' and not recipe.get('keep'):
        rest = [b for b in bodies if b.id != base.id and b.id not in gone]   # cała grupa scalona -> jedna zwykła bryła
        if base.folder and not any(b.folder == base.folder for b in rest):
            result = replace(result, folder='')
        if base.group and not any(b.group == base.group for b in rest):
            result = replace(result, group='')
    out = [result if b.id == base.id else b for b in bodies if recipe.get('keep') or b.id not in gone]
    return split_parts(out, {base.id}) if recipe['op'] != 'union' else out


def run_sheet(bodies, recipe):
    """Konwersja na blachę: sprawdza, że wskazana ściana jest prostokątem na prostopadłościanie (sam krok nie zmienia bryły)."""
    body = _body(bodies, recipe['id'])
    face = match_face(body.shape, recipe['face'])[0]
    info=shm.sheet_of_face(body.shape, face)
    nominal=dict(base=recipe.get('base',info['base']),t=recipe.get('t',info['t']),flanges=[],rules=recipe.get('rules') or {})
    return _replace(bodies,replace(body,meta={'sheet':she.state(nominal)}))


def run_flange(bodies, recipe):
    """Kołnierz na krawędzi blachy. Grubość i normalna blachy zapisane w kroku (z konwersji)."""
    body = _body(bodies, recipe['id'])
    index = edge_indices(body.shape, recipe['edges'])[0]
    edge = body.shape.Edges()[index]
    shape = shm.add_flange(body.shape, edge, recipe['sheet'], float(recipe['radius']), float(recipe['angle']), float(recipe['length']),
                           float(recipe.get('gap', 0.0)), recipe.get('relief', 'none'), float(recipe.get('relief_size', 0.0)))
    return _replace(bodies, body.changed(shape))


def sheet_job(kind, shape, source, args, with_mesh):
    """Operacja na blasze (budowa z kołnierzami / rozłożenie / zgięcie) - w procesie liczącym przypisanym do tej blachy
    (pamięta jej wcześniejsze cięcia i rozwinięcia) albo tutaj. Zwraca (kształt, stan blachy, siatka albo None)."""
    if kind == 'build':
        shape, metadata = she.rebuild(shape, source, args) if source else (shm.build_sheet(args), she.state(args))
    else:
        flat, sync = args
        shape, metadata = she.switch(shape, source, flat, sync)
    mesh = kernel.display_mesh(shape) if with_mesh else None
    return shape, metadata, mesh


def sheet_warm(recipe):
    """W procesie blachy: rozwinięcie przygotowane zawczasu (Rozłóż / Zegnij potem prawie natychmiast)."""
    return she.warm(recipe)


def _with_sheet(body, metadata):
    """Meta bryły z nowym stanem blachy; pozostałe dane (np. ścianka na noski - 'ply') zostają."""
    meta = dict(body.meta or {})
    meta['sheet'] = metadata
    return meta


def _sheet_result(bodies, body, kind, source, args):
    """Wynik operacji na blasze: w procesie liczącym tej blachy (okno się nie zacina - czeka bez blokady Pythona),
    a bez procesów - jak dotąd w tym wątku."""
    from . import workers
    with_mesh = not kernel.mesh_deferred()
    place = 'sheet'
    if kind == 'mode':
        # rozłożenie / zgięcie: proces rozwinięć, jeśli zdążył już przygotować rozwinięcie tej blachy; inaczej proces budowy
        # tej blachy (ma ją gotową w pamięci, więc liczy tylko rozwinięcie)
        try:
            if workers.prepared(('layout', she._layout_key(source.get('recipe') or {}))):
                place = 'layout'
        except Exception:
            pass
    if kind == 'build' and workers.ready():
        # budowa blachy: kierowana stąd, ale ciężkie części liczą procesy - cięcia narożników kołnierzy jednego poziomu
        # równolegle (każdy kołnierz w swoim procesie, który pamięta jego cięcia), łączenie części i siatka też w procesach;
        # tutaj zostaje tylko lekkie planowanie, więc okno się nie zacina
        shape, metadata, _ = sheet_job(kind, body.shape, source, args, False)
        mesh = None
        if with_mesh:
            try:
                mesh, error = workers.call_any(workers._mesh_job, shape, .12, True, False)
                if error:
                    raise kernel.CadError(error)
            except workers.Unavailable:
                mesh = None
        out = replace(body, shape=shape, mesh=mesh, meta=_with_sheet(body, metadata)) if mesh is not None or not with_mesh else replace(body.changed(shape), meta=_with_sheet(body, metadata))
        return _replace(bodies, out)
    try:
        shape, metadata, mesh = workers.call_affine((place, body.id), sheet_job, kind, body.shape, source, args, with_mesh)
        out = replace(body, shape=shape, mesh=mesh, meta=_with_sheet(body, metadata))
    except workers.Unavailable:
        shape, metadata, _ = sheet_job(kind, body.shape, source, args, False)
        out = replace(body.changed(shape), meta=_with_sheet(body, metadata))
    return _replace(bodies, out)


def sheet_root(bodies,body_id):
    root=_body(bodies,body_id);seen=set()
    while ((root.meta or {}).get('ply') or {}).get('tab'):
        if root.id in seen:raise kernel.CadError('Nieprawidłowy cykl powiązań ścianek blachy.')
        seen.add(root.id)
        parent=next((b for b in bodies if b.id==root.meta['ply']['tab']['sheet']),None)
        if parent is None:break
        root=parent
    return root


def ensure_sheet_joints(bodies,body_id):
    """Migrate pre-baseline projects without changing any saved geometry.

    Replay only automatic construction to identify its material; actual user
    holes/fillets remain in the real parts and are measured against that replay.
    """
    from . import sheetjoints as joints
    root=sheet_root(bodies,body_id)
    if not (root.meta or {}).get('sheet'):return bodies
    walls=sheet_tab_walls(bodies,root.id)
    if not walls or all((b.meta or {}).get('sheet',{}).get('joints') for b in [root,*walls]):return bodies
    state=root.meta['sheet']
    if state.get('flat'):return bodies
    clean=replace(root,shape=shm.build_sheet(state['recipe']),mesh=None,meta=_with_sheet(root,she.state(state['recipe'])))
    current=[clean]
    for w in walls:
        tab=w.meta['ply']['tab'];parent=_body(current,tab['sheet']);frame=_sheet_frame(parent)
        ends=[(frame@np.append(q,1.))[:3] for q in tab['seg']]
        index=_edge_on_segment(parent.shape,*ends)
        if index is None:raise kernel.CadError(f'{w.name}: nie można odtworzyć połączenia starszego projektu.')
        rec=dict(tab['recipe'],type='sheet_tabwall',id=parent.id,edges=edge_refs(parent.shape,[index]),out=[w.id],group=w.group,_legacy=True)
        current=run_sheet_tabwall(current,rec)
        nominal=w.meta.get('sheet',{}).get('recipe') or {}
        if nominal.get('flanges'):
            b=_body(current,w.id);source={key:value for key,value in b.meta['sheet'].items() if key!='joints'}
            current=_sheet_result(current,b,'build',source,nominal)
    automatic={b.id:b for b in current}
    out=[]
    for b in bodies:
        if b.id in automatic and not (b.meta or {}).get('sheet',{}).get('joints'):
            state=(b.meta or {}).get('sheet') or automatic[b.id].meta['sheet']
            b=replace(b,meta=_with_sheet(b,joints.remember(automatic[b.id].shape,state)))
        out.append(b)
    return out


def run_sheetbuild(bodies, recipe):
    """Blacha od podstaw: płyta bazowa i lista kołnierzy zapisane w kroku (geometria liczy się z nich, nie z poprzedniego stanu).
    Blacha ze ściankami na noski (bez innych zmian): blacha liczy się bez gniazd, a ścianki od nowa z zapamiętanych ustawień -
    dopasowują się do nowego gięcia (gniazda nie trafiają w łuk, noski powstają też przy nowym kołnierzu)."""
    bodies=ensure_sheet_joints(bodies,recipe['id'])
    body = _body(bodies, recipe['id'])
    root=sheet_root(bodies,body.id)
    assembly_walls=sheet_tab_walls(bodies,root.id)
    if assembly_walls and ((body is not root and recipe.get('flanges')) or any(_bent_wall(w) for w in assembly_walls)):
        from . import sheetassembly
        return sheetassembly.rebuild(bodies,recipe)
    walls = sheet_tab_walls(bodies, body.id)
    if walls and _tabs_regenerable(body, walls):
        from . import sheetjoints as joints
        if body.meta['sheet'].get('joints'):
            shape,state=joints.edited_bare(body.shape,body.meta['sheet'])
            body=replace(body,shape=shape,meta=_with_sheet(body,state))
        else:state = dict(body.meta['sheet'], dirty=False, edited=False)
        state.pop('tabs', None)
        clean = replace(body, meta=_with_sheet(body, state))
        rest = [clean if b.id == body.id else b for b in bodies if b.id not in {w.id for w in walls}]
        out = _sheet_result(rest, clean, 'build', state, recipe)
        rebuilt=_body(out,body.id)
        rebuilt=replace(rebuilt,meta=_with_sheet(rebuilt,joints.remember(shm.build_sheet(recipe),rebuilt.meta['sheet'])))
        return regenerate_tab_walls(_replace(out,rebuilt), walls)
    return _sheet_result(bodies, body, 'build', (body.meta or {}).get('sheet'), recipe)


def _tabs_regenerable(sheet, walls):
    if (sheet.meta or {}).get('sheet',{}).get('joints'):
        return all((w.meta['ply'].get('tab') or {}).get('recipe') and (w.meta['ply'].get('tab') or {}).get('seg') and not (w.meta['ply'].get('tab') or {}).get('unfold') for w in walls)
    info = ((sheet.meta or {}).get('sheet') or {}).get('tabs') or {}
    if not info.get('clean') or info.get('volume') is None or abs(sheet.shape.Volume() - float(info['volume'])) > 1e-6:
        return False
    for w in walls:
        tab = w.meta['ply'].get('tab') or {}
        if not tab.get('recipe') or not tab.get('seg') or tab.get('unfold') or _bent_wall(w):
            return False
    return True


def regenerate_tab_walls(bodies, walls):
    """Ścianki na noski od nowa (ta sama kolejność, id, nazwy): każda na swojej krawędzi płyty, z zapamiętanymi ustawieniami."""
    current = list(bodies)
    for w in walls:
        from . import sheetjoints as joints
        old_state=(w.meta or {}).get('sheet') or {}
        auto=joints.baseline(old_state) if old_state else None
        removed,added=she._diff(auto,w.shape) if auto is not None else (None,None)
        tab = w.meta['ply']['tab']
        parent = _body(current, tab['sheet'])
        frame = _sheet_frame(parent)
        a = (frame @ np.append(np.array(tab['seg'][0], float), 1.0))[:3]
        b = (frame @ np.append(np.array(tab['seg'][1], float), 1.0))[:3]
        index = _edge_on_segment(parent.shape, a, b)
        if index is None:
            raise kernel.CadError(f'{w.name}: nie znaleziono krawędzi blachy pod ścianką na noski po nowym gięciu - cofnij gięcie.')
        rec = dict(tab['recipe'], type='sheet_tabwall', id=parent.id, edges=edge_refs(parent.shape, [index]), out=[w.id], group=w.group)
        current = run_sheet_tabwall(current, rec)
        new = _body(current, w.id)
        if (old_state.get('recipe') or {}).get('flanges'):
            nominal=_wall_bend_recipe(old_state['recipe'],new.meta['sheet']['recipe']['base'])
            current=_sheet_result(current,new,'build',new.meta['sheet'],nominal)
            new=_body(current,w.id)
        shape=new.shape
        if removed is not None and she._volume(removed)>1e-7:shape=kernel.boolean('subtract',shape,[removed])
        if added is not None and she._volume(added)>1e-7:shape=kernel.boolean('union',shape,[added])
        if len(shape.Solids())!=1:raise kernel.CadError(f'{w.name}: zmiany użytkownika rozdzieliły ściankę.')
        new=replace(new.changed(shape),name=w.name,visible=w.visible)
        current = [new if x.id == w.id else x for x in current]
    return current


def _wall_bend_recipe(old, base):
    import copy
    out=copy.deepcopy(old);out['base']=base
    before=old['base']
    axes=np.column_stack([before[k] for k in ('x','y','z')])
    target=np.column_stack([base[k] for k in ('x','y','z')])
    for f in out['flanges']:
        if f['kind']!='base':continue
        for key in ('p0','p1'):
            uv=axes.T@(np.asarray(f[key])-np.asarray(before['o']))
            uv*=np.array([base['lx']/before['lx'],base['ly']/before['ly'],base['lz']/before['lz']])
            f[key]=(np.asarray(base['o'])+target@uv).tolist()
        for key in ('n','m'):f[key]=(target@axes.T@np.asarray(f[key])).tolist()
    return out


def _edge_on_segment(shape, a, b):
    """Prosta krawędź bryły leżąca na odcinku a-b (ta sama prosta), z największą wspólną długością."""
    d = b - a
    L = float(np.linalg.norm(d))
    if L < 1e-9:
        return None
    u = d / L
    best = None
    for i, e in enumerate(shape.Edges()):
        if e.geomType() != 'LINE':
            continue
        p, q = np.array(e.startPoint().toTuple(), float), np.array(e.endPoint().toTuple(), float)
        v = q - p
        if np.linalg.norm(v) < 1e-9 or abs(abs(float(_unit(v) @ u)) - 1) > 1e-6:
            continue
        off = (p - a) - u * float((p - a) @ u)
        if np.linalg.norm(off) > 1e-4:
            continue
        s0, s1 = sorted((float((p - a) @ u), float((q - a) @ u)))
        common = min(s1, L) - max(s0, 0.0)
        if common > 1e-6 and (best is None or common > best[0]):
            best = (common, i)
    return None if best is None else best[1]


def run_sheetmode(bodies,recipe):
    bodies=ensure_sheet_joints(bodies,recipe['id'])
    body=_body(bodies,recipe['id'])
    source=(body.meta or {}).get('sheet') or recipe['state']
    if not source.get('flat') and not source.get('assembly') and any(_bent_wall(w) for w in sheet_tab_walls(bodies,body.id)):
        from . import sheetassembly
        if not (body.meta or {}).get('sheet'):
            body=replace(body,meta=_with_sheet(body,source));bodies=ensure_sheet_joints(_replace(bodies,body),body.id)
        bodies=sheetassembly.rebuild(bodies,dict(source['recipe'],id=body.id))
        body=_body(bodies,body.id)
    source=(body.meta or {}).get('sheet') or recipe['state']
    out=_sheet_result(bodies, body, 'mode', source, (recipe['flat'], recipe.get('sync', False)))
    if source.get('assembly'):
        b=_body(out,body.id);out=_replace(out,replace(b,meta=_with_sheet(b,dict(b.meta['sheet'],assembly=source['assembly']))))
    tabs=((body.meta or {}).get('sheet') or {}).get('tabs')
    if tabs and not recipe.get('sync'):
        # zapis „blacha ma tylko gniazda ścianek na noski” przechodzi przez rozłożenie i zgięcie (ścianki dalej
        # przeliczają się po kolejnych gięciach)
        new=_body(out, body.id)
        if recipe['flat']:
            info=dict(tabs, matched=tabs.get('volume') is not None and abs(body.shape.Volume()-float(tabs['volume']))<=max(1e-6, 1e-7*body.shape.Volume()))
        else:
            info=dict(tabs, volume=float(new.shape.Volume())) if tabs.get('matched', True) else dict(tabs, clean=False)
        out=_replace(out, replace(new, meta=dict(new.meta, sheet=dict(new.meta['sheet'], tabs=info))))
    if recipe.get('sync'):
        return out
    return sheet_tabs_switch(out, body, _body(out, body.id), bool(recipe['flat']))


def sheet_tab_walls(bodies, sheet_id):
    """Ścianki na noski blachy (także ścianki na ściankach) - najpierw te bliżej blachy."""
    children = {}
    for b in bodies:
        tab = ((b.meta or {}).get('ply') or {}).get('tab')
        if tab and tab.get('sheet'):
            children.setdefault(tab['sheet'], []).append(b)
    out, queue = [], [sheet_id]
    while queue:
        for c in children.get(queue.pop(0), ()):
            if c not in out:
                out.append(c)
                queue.append(c.id)
    return out


def _sheet_frame(sheet):
    from . import plywood as pw
    base = (((sheet.meta or {}).get('sheet') or {}).get('recipe') or {}).get('base')
    return pw.frame_matrix(base['o'], base['x'], base['y'], base['z']) if base else np.eye(4)


def _np44(matrix):
    return np.array([[matrix[r, c] for c in range(4)] for r in range(4)], float)


def _bent_wall(w):
    """Ścianka na noski z własnymi gięciami (kołnierz / zawinięcie na niej) - rozkłada się jak blacha."""
    state = (w.meta or {}).get('sheet') or {}
    return bool((state.get('recipe') or {}).get('flanges'))


def sheet_tab_matrices(bodies, before, after, flat):
    """Rozkładanie (flat=True) / składanie ścianek na noski blachy: {id: (macierz 4x4, płaski kształt lokalny albo None)}.
    Rozkładanie: ścianka kładzie się płasko obok płyty, na której stoi (obrót na zawiasie), i jedzie razem z tą płytą
    do rozwinięcia (ta sama macierz co płyta blachy). Ścianka z własnymi gięciami najpierw sama się rozkłada (jak
    blacha), a jej rozwinięcie trafia w to samo miejsce. Składanie: zapamiętane położenie, z przesunięciem blachy."""
    from . import plywood as pw
    walls = sheet_tab_walls(bodies, before.id)
    if not walls:
        return {}
    out = {}
    if flat:
        state = (before.meta or {}).get('sheet') or {}
        if state.get('flat'):
            return {}
        t = float(state['recipe']['t'])
        models = {before.id: she.layout(state['recipe'])}
        local = {before.id: np.eye(4)}           # rozwinięcie (układ lokalny) -> położenie płaskie na polu roboczym
        rigid = {}
        folded = {b.id: b for b in walls}
        for w in walls:
            if w.meta['ply'].get('tab', {}).get('unfold'):
                continue
            parent = w.meta['ply']['tab']['sheet']
            wt = float(w.meta['ply'].get('t') or t)
            shape = shm.base_solid(w.meta['sheet']['recipe']['base']) if _bent_wall(w) else w.shape
            if parent in models:
                panel = min(models[parent].panels, key=lambda p: p.folded.distance(shape))
                place = local[parent] @ _np44(panel.flat_frame) @ np.linalg.inv(_np44(panel.folded_frame))
                T = place @ pw.hinge_matrix(shape, panel.folded, wt)
            elif parent in rigid and parent in folded:
                T = rigid[parent] @ pw.hinge_matrix(shape, folded[parent].shape, wt)
            else:
                continue
            if _bent_wall(w):
                flat_shape, flat_state = she.switch(w.shape, w.meta['sheet'], True)
                wb = w.meta['sheet']['recipe']['base']
                M = T @ pw.frame_matrix(wb['o'], wb['x'], wb['y'], wb['z'])
                models[w.id] = she.layout(w.meta['sheet']['recipe'])
                local[w.id] = M
                out[w.id] = (M, flat_shape, flat_state)
            else:
                rigid[w.id] = T
                out[w.id] = (T, None, None)
        return out
    for w in walls:
        info = w.meta['ply'].get('tab', {}).get('unfold')
        if not info:
            continue
        if info.get('bent'):
            back = pw._mat(info['M']) @ np.linalg.inv(pw._mat(info.get('acc')))       # na polu -> układ rozwinięcia
            local_flat = pw.apply_matrix(w.shape, back)
            shape, state = she.switch(local_flat, w.meta['sheet'], False)
            out[w.id] = (None, shape, state)
            continue
        ref = pw._mat(info.get('ref'))
        sheet_move = _sheet_frame(after) @ np.linalg.inv(ref)
        out[w.id] = (sheet_move @ pw._mat(info['M']) @ np.linalg.inv(pw._mat(info.get('acc'))), None, None)
    return out


def sheet_tabs_switch(bodies, before, after, flat):
    """Blacha rozłożona / zgięta: jej ścianki na noski rozkładają się / składają razem z nią."""
    from . import plywood as pw
    moves = sheet_tab_matrices(bodies, before, after, flat)
    if not moves:
        return bodies
    ref = pw._lst(_sheet_frame(after))
    result = []
    for b in bodies:
        item = moves.get(b.id)
        if item is None:
            result.append(b)
            continue
        m, local, state = item
        meta = dict(b.meta)
        ply = dict(meta['ply'])
        tab = dict(ply['tab'])
        if flat:
            tab['unfold'] = dict(M=pw._lst(np.linalg.inv(m)), acc=pw._lst(np.eye(4)), ref=ref, bent=local is not None)
        else:
            tab.pop('unfold', None)
        ply['tab'] = tab
        meta['ply'] = ply
        if local is not None:                       # ścianka z gięciami: rozwinięcie / zgięcie jak blacha
            shape = pw.apply_matrix(local, m) if m is not None else local
            meta['sheet'] = dict(state, dirty=True) if state else meta.get('sheet')
            result.append(replace(b, shape=shape, mesh=_deferred_or_mesh(shape), meta=meta))
            continue
        shape = pw.apply_matrix(b.shape, m)
        if meta.get('sheet'):
            meta['sheet'] = she.placed_state(meta['sheet'], m[:3, :4])      # przepis płyty jedzie razem ze ścianką
        result.append(replace(b, shape=shape, mesh=kernel.mesh_moved(b.mesh, m) if b.mesh is not None else _deferred_or_mesh(shape),
                              meta=meta))
    return result


def run_text(bodies, recipe):
    """Dodaje szkic z tekstem (litery i ich otwory jako osobne druty) w zapisanej płaszczyźnie."""
    plane = plane_from_json(recipe['plane'])
    q = recipe['params']
    shapes = kernel.text_shape(plane, q['text'], *q['anchor'], size=q['size'], font=q['font'], bold=q['bold'], italic=q['italic'], angle=q['angle'])
    ids = list(recipe.get('out', ()))
    group = text_group_of(ids[0]) if ids else None
    if group:      # identyfikatory liter wynikają z grupy napisu, więc po zmianie treści kolejne kroki nadal je znajdują
        ids = text_ids(group, len(shapes))
    else:
        ids = pad_ids(ids, len(shapes), ids[0] if ids else None)
    folder = unique_folder(bodies, text_folder(q['text']))        # napis od razu jako własna grupa na liście obiektów
    surface = recipe.get('surface')
    target = next((b for b in bodies if surface and b.id == surface['target']), None)
    made = []
    for i, sh in enumerate(shapes):
        body = Body(recipe['name'], sh, 'sketch', plane, id=ids[i], folder=folder, meta={'surface': surface} if surface else None).prepared()
        if target is not None and body.mesh is not None:
            body = replace(body, mesh=kernel.project_surface_mesh(body.mesh, target.shape, surface['normal'], origin=kernel.plane_origin(plane)))
        made.append(body)
    return [*bodies, *made]


def gear_name(params):
    """Nazwa bryły koła: „Koło z20 m2” / „Wieniec z60 m2” (koło wewnętrzne)."""
    return f'{"Wieniec" if params.internal else "Koło"} z{params.teeth} m{float(params.module):g}'


_GEAR_SHAPES = {}          # parametry koła (JSON) -> bryła: niezmienione koła nie są budowane drugi raz (przeliczanie historii)


def gear_shape(params):
    """Bryła koła z generatora (oś Z w początku układu) - z pamięci, gdy te same parametry były już liczone."""
    from .gears import GearError
    from .gears import occ as gear_occ
    key = json.dumps(params.to_dict(), sort_keys=True)
    shape = _GEAR_SHAPES.get(key)
    if shape is None:
        try:
            shape = gear_occ.gear_solid(params)
        except GearError as exc:
            raise kernel.CadError(str(exc)) from None
        if len(_GEAR_SHAPES) >= 24:
            _GEAR_SHAPES.pop(next(iter(_GEAR_SHAPES)))
        _GEAR_SHAPES[key] = shape
    return shape


_GEAR_MESHES = {}         # bryła koła z pamięci (id) -> jej dokładna siatka: to samo koło nie jest drugi raz triangulowane


def gear_body(name, params, place=None, **fields):
    """Bryła koła (Body) z pamięci brył i siatek: koło w położeniu place (3x4) dostaje przesuniętą siatkę i prostopadłościan
    ze wzoru zamiast liczonych od nowa (przy kilkuset zębach - sekundy)."""
    from .gears import occ as gear_occ
    shape = gear_shape(params)
    entry = _GEAR_MESHES.get(id(shape))
    mesh = entry[1] if entry is not None and entry[0] is shape else None
    if mesh is None and not kernel.mesh_deferred():
        fresh = Body(name, shape, 'solid').prepared().mesh
        if fresh is not None and fresh.fine:
            if len(_GEAR_MESHES) >= 24:
                _GEAR_MESHES.pop(next(iter(_GEAR_MESHES)))
            _GEAR_MESHES[id(shape)] = (shape, fresh)
        mesh = fresh
    if place is not None:
        matrix = np.asarray(place, float)[:3, :4]
        shape = apply_placement(shape, matrix)
        gear_occ.remember_box(shape, params, matrix)
        if mesh is not None:
            mesh = kernel.placed_mesh(mesh, matrix)
    body = Body(name, shape, 'solid', mesh=mesh, **fields)
    return body if mesh is not None or kernel.mesh_deferred() else body.prepared()


def run_gear(bodies, recipe):
    """Koło zębate walcowe z parametrów (Przekładnie → Koła walcowe): bryła B-Rep (silnik rccad.gears), oś Z,
    wieniec od z = 0, pierwszy ząb na osi +X - potem położenie jak każdej bryły (Przesuń / Obróć, Dopasowanie).
    Parametry zostają w meta['gear'] bryły, położenie względem koła z generatora w meta['gear_place'].
    recipe['replace']: przebudowa istniejącego koła (np. wstawionego z biblioteki, bez kroku tworzącego) - nowa bryła
    w tym samym położeniu (recipe['place']), z tym samym identyfikatorem, nazwą, kolorem i grupą."""
    from .gears import GearParams
    params = GearParams.from_dict(recipe['params'])
    target = recipe.get('replace')
    if target:
        body = _body(bodies, target)
        place = recipe.get('place')
        old = (body.meta or {}).get('gear')
        name = body.name
        if old is not None and name == gear_name(GearParams.from_dict(old)):
            name = recipe.get('name') or gear_name(params)       # nazwa nadana przez generator - idzie za parametrami
        meta = {k: v for k, v in (body.meta or {}).items() if k not in ('gear', 'gear_place')}
        meta['gear'] = params.to_dict()
        if place:
            meta['gear_place'] = [[float(c) for c in row] for row in np.asarray(place, float)[:3, :4]]
        made = gear_body(name, params, np.asarray(place, float) if place else None)
        return _replace(bodies, replace(body, name=name, shape=made.shape, mesh=made.mesh, meta=meta, threads=()))
    ids = list(recipe.get('out') or ())
    body = gear_body(recipe.get('name') or gear_name(params), params, id=ids[0] if ids else uuid.uuid4().hex,
                     meta={'gear': params.to_dict()})
    return [*bodies, body]


def fastener_parts(params):
    """Części zestawu śruba / nakrętka z parametrów (rccad.fasteners) - w procesie liczącym, gdy są gotowe."""
    from . import fasteners, workers
    try:
        if workers.ready():
            try:
                return workers.call_any(fasteners.build_parts, params)
            except workers.Unavailable:
                pass
        return fasteners.build_parts(params)
    except fasteners.FastenerError as exc:
        raise kernel.CadError(str(exc)) from None


def fastener_placed(params):
    """[(nazwa, kształt w położeniu, gwinty w położeniu, 'bolt' / 'nut')] - części ustawione w wybranej osi i punkcie."""
    from . import fasteners
    from . import threads as th
    p = fasteners.merged(params)
    matrix = fasteners.placement(p)
    m4 = np.eye(4)
    m4[:3, :4] = matrix
    out = []
    for part in fastener_parts(p):
        out.append((part['name'], apply_placement(part['shape'], matrix), tuple(th.transformed(t, m4) for t in part['threads']), part['part']))
    return out


def run_fastener(bodies, recipe):
    """ŚRUBY I NAKRĘTKI (zakładka Bryła): komplet albo osobno - bryły B-Rep z gwintem kosmetycznym (albo prawdziwymi zwojami),
    w osi i punkcie z parametrów. Parametry zostają w meta['fastener'] każdej bryły."""
    ids = list(recipe.get('out') or ())
    made = []
    for i, (label, shape, threads, part) in enumerate(fastener_placed(recipe['params'])):
        made.append(Body(label, shape, 'solid', id=ids[i] if i < len(ids) else uuid.uuid4().hex, threads=threads,
                         meta={'fastener': dict(recipe['params'], part=part)}).prepared())
    return [*bodies, *made]


def jar_parts(params):
    """Części pojemnika z gwintem (rccad.jars) - w procesie liczącym, gdy są gotowe."""
    from . import jars, workers
    try:
        if workers.ready():
            try:
                return workers.call_any(jars.build_parts, params)
            except workers.Unavailable:
                pass
        return jars.build_parts(params)
    except (jars.JarError, kernel.CadError) as exc:
        raise kernel.CadError(str(exc)) from None


def jar_placed(params):
    """[(nazwa, kształt w położeniu, gwinty, 'base' / 'lid')] - części ustawione w punkcie (x, y, z)."""
    from . import jars
    p = jars.merged(params)
    matrix = jars.placement(p)
    return [(part['name'], apply_placement(part['shape'], matrix), (), part['part']) for part in jar_parts(p)]


def run_jar(bodies, recipe):
    """POJEMNIKI Z GWINTEM (zakładka Bryła): podstawa i wieczko z prawdziwym gwintem (opcjonalnie z teksturą), w układzie z parametrów.
    Parametry zostają w meta['jar'] każdej bryły."""
    ids = list(recipe.get('out') or ())
    made = []
    for i, (label, shape, threads, part) in enumerate(jar_placed(recipe['params'])):
        made.append(Body(label, shape, 'solid', id=ids[i] if i < len(ids) else uuid.uuid4().hex,
                         meta={'jar': dict(recipe['params'], part=part)}).prepared())
    return [*bodies, *made]


def run_gear_pair(bodies, recipe):
    """Para kół walcowych (Przekładnie → Para kół): oba koła z silnika (gears.pair - korekcje, odległość osi, kierunki
    skrętu) ustawione w zazębieniu, jako dwie bryły w jednej grupie listy obiektów. Każde koło ma swoje parametry
    (meta['gear']), położenie (meta['gear_place']) i przynależność do pary (meta['gear_pair'])."""
    from .gears import GearError, pair
    params = pair.PairParams.from_dict(recipe['params'])
    try:
        result = pair.solve(params)
    except GearError as exc:
        raise kernel.CadError(str(exc)) from None
    errors = [c for c in result.checks if c.level == 'error']
    if errors:
        raise kernel.CadError(errors[0].message)
    ids = list(recipe.get('out') or ())
    ids += [uuid.uuid4().hex for _ in range(2 - len(ids))]
    folder = unique_folder(bodies, f'Para kół z{params.teeth1}/z{result.z2}')
    made = []
    for which, gp, place in ((1, result.gear1, result.place1), (2, result.gear2, result.place2)):
        meta = {'gear': gp.to_dict(), 'gear_place': [[float(c) for c in row] for row in place],
                'gear_pair': {'role': which, 'pair': ids[0] + ids[1]}}
        made.append(gear_body(gear_name(gp), gp, place, id=ids[which - 1], folder=folder, meta=meta))
    return [*bodies, *made]


def run_gear_system(bodies, recipe):
    """Układ przekładni (Przekładnie → Układy): planetarna, koło z zębatką, para jodełkowa, stożkowa, ślimakowa - wszystkie części
    z silnika gears.systems w położeniu zazębienia, jako osobne bryły w jednej grupie. Parametry układu zostają w meta['gear_system']."""
    from .gears import GearError, systems
    params = systems.SystemParams.from_dict(recipe['params'])
    try:
        result = systems.build(params)
    except GearError as exc:
        raise kernel.CadError(str(exc)) from None
    ids = list(recipe.get('out') or ())
    folder = unique_folder(bodies, systems.name_of(params))
    made = []
    for i, part in enumerate(result.parts):
        made.append(Body(part.name, part.shape, 'solid', id=ids[i] if i < len(ids) else uuid.uuid4().hex, folder=folder,
                         meta={'gear_system': {'kind': params.kind, 'part': part.name}}).prepared())
    recipe['out'] = [b.id for b in made]
    return [*bodies, *made]


def text_folder(text):
    text = ' '.join(str(text).split())
    return f'Tekst „{text[:28]}{"…" if len(text) > 28 else ""}”'


def unique_folder(bodies, name):
    """Nazwa nowej grupy na liście obiektów, jeszcze niezajęta: każdy osobno dodany napis i każdy nowy szyk to osobna
    grupa, także przy tej samej treści / tym samym obiekcie źródłowym („… (2)”, „… (3)”). Zajęta jest też nazwa, od której
    zaczyna się grupa brył z niej wyciągniętych („… — bryły”)."""
    taken = {b.folder for b in bodies if b.folder}
    used = lambda n: any(f == n or f.startswith(n + ' — ') for f in taken)
    if not used(name):
        return name
    k = 2
    while used(f'{name} ({k})'):
        k += 1
    return f'{name} ({k})'


def run_delete(bodies, recipe):
    gone = set(recipe['ids'])
    return [b for b in bodies if b.id not in gone]


def run_color(bodies, recipe):
    """Kolory brył (okno Kolor → Zapisz): id -> [R, G, B] albo None (kolor domyślny projektu)."""
    from .document import parse_color
    colors = recipe.get('colors') or {}
    return [replace(b, color=parse_color(colors[b.id])) if b.id in colors else b for b in bodies]


def run_rename(bodies, recipe):
    body = _body(bodies, recipe['id'])
    return _replace(bodies, replace(body, name=recipe['name']))


def run_thread(bodies, recipe):
    """Gwinty na walcach brył (jeden albo kilka naraz - items): opcjonalnie otwór / wałek na właściwą średnicę;
    gwint kosmetyczny (opis przy bryle) albo od razu prawdziwe zwoje (real)."""
    from . import threads as th
    out = list(bodies)
    for item in recipe.get('items') or [recipe]:
        body = _body(out, item['id'])
        c = item['cylinder']
        info = th.find_cylinder(body.shape, c['origin'], c['axis'], c['radius'])
        if info is None:          # otwór zmieniony wcześniej w historii (średnica, położenie): gwint idzie za nim
            info = th.find_cylinder_near(body.shape, c['origin'], c['axis'], c['radius'], c.get('internal'))
        if info is None:
            raise kernel.CadError('Nie znaleziono otworu / wałka pod gwint.')
        info['internal'] = bool(c.get('internal', info['internal']))
        spec = item['spec']
        _, d, pitch = th.size(spec['standard'], spec['size'])
        shape = body.shape
        want = th.bore(spec['standard'], d, pitch, info['internal'])
        if item.get('adjust') and abs(want - 2 * info['radius']) > 1e-3:
            shape = th.set_diameter(shape, info, want)
        thread = th.make_thread(info, spec['standard'], spec['size'], spec.get('hand', 'right'), spec['start'], spec['end'],
                                spec.get('clearance', 0.0), spec.get('starts', 1))
        if recipe.get('real'):
            out = _replace(out, body.changed(th.real_shape(shape, [thread])))       # od razu prawdziwe zwoje
        else:
            new = body.changed(shape) if shape is not body.shape else body
            out = _replace(out, replace(new, threads=(*body.threads, thread)))
    return out


def run_thread_real(bodies, recipe):
    """Gwint kosmetyczny zamieniony na prawdziwe zwoje (ten sam rozmiar, zakres i kierunek)."""
    from . import threads as th
    body = _body(bodies, recipe['id'])
    index = th.thread_index(body.threads, recipe['thread'])
    if index is None:
        raise kernel.CadError('Ta bryła nie ma już tego gwintu.')
    thread = body.threads[index]
    shape = th.real_shape(body.shape, [thread])
    rest = tuple(t for k, t in enumerate(body.threads) if k != index)
    return _replace(bodies, replace(body.changed(shape), threads=rest))


# ---------- sklejka: płyty, ścianki, półki, połączenia ----------
def _next_names(bodies, base, count):
    """Kolejne wolne nazwy „Płyta 1”, „Płyta 2”…"""
    used = {b.name for b in bodies}
    out, k = [], 1
    while len(out) < count:
        name = f'{base} {k}'
        if name not in used:
            out.append(name)
        k += 1
    return out


def _ply_bodies(bodies, shapes, base, recipe, folder=''):
    from . import plywood as pw
    ids = pad_ids(recipe.get('out', ()), len(shapes), (recipe.get('out') or [None])[0])
    names = _next_names(bodies, base, len(shapes))
    meta = pw.ply_meta(recipe['t'], recipe.get('method', 'cnc'))
    return prepared_many(Body(names[i], shp, id=ids[i], meta=meta, folder=folder) for i, shp in enumerate(shapes))


def run_ply_panel(bodies, recipe):
    """Płyty ze szkiców / ścian: profil wyciągnięty na grubość sklejki (d - grubość ze znakiem strony)."""
    sources = [src for spec in recipe['profiles'] for src in resolve_profiles(bodies, spec)]
    if not sources:
        raise kernel.CadError('Brak profilu płyty.')
    shapes = [make_tool(src, float(recipe['d']), 0.0, 'one') for src in sources]
    spent = set(recipe.get('spent', ()))
    for src in sources:
        spent |= set(src.get('spent', ()))
    fade = [replace(b, visible=False) if b.id in spent else b for b in bodies]
    return [*fade, *_ply_bodies(bodies, shapes, 'Płyta', recipe)]


def _ply_trim(shape, others):
    """Nowa płyta bez części nachodzących na inne płyty - tylko się z nimi styka (połączenia dodaje osobny krok)."""
    for other in others:
        bb, ob = shape.BoundingBox(), other.BoundingBox()
        if bb.xmax < ob.xmin or ob.xmax < bb.xmin or bb.ymax < ob.ymin or ob.ymax < bb.ymin or bb.zmax < ob.zmin or ob.zmax < bb.zmin:
            continue
        try:
            if shape.intersect(other).Volume() > 1e-6:
                shape = kernel.boolean('subtract', shape, [other])
        except kernel.CadError:
            pass
    if shape.Solids():
        shape = max(shape.Solids(), key=lambda x: x.Volume())
    return kernel.valid(shape)


def _ply_others(bodies, skip=()):
    from . import plywood as pw
    return [b.shape for b in bodies if b.kind == 'solid' and b.visible and b.id not in skip and pw.is_panel(b)]


def _flat_pieces(sheet):
    """Płaskie części zgiętej blachy (podstawa i ramiona kołnierzy) w obecnym położeniu; [] gdy to nie blacha."""
    state = (sheet.meta or {}).get('sheet') or {}
    if not state.get('recipe') or state.get('flat'):
        return []
    try:
        return [p.folded for p in she.layout(state['recipe']).panels]
    except Exception:
        return []


def _bend_pieces(sheet):
    state = (sheet.meta or {}).get('sheet') or {}
    if not state.get('recipe') or state.get('flat'):
        return []
    try:
        return list(she.layout(state['recipe']).folded_bends)
    except Exception:
        return []


def _nominal_edge(sheet, edge):
    """Krawędź płyty bazowej blachy w pełnej długości (z zapisu blachy): gniazda wycięte wcześniej przy narożniku
    (noski sąsiedniej ścianki) nie skracają nowej ścianki. Inne krawędzie (kołnierz, ścianka) - bez zmian.
    Zwraca (krawędź, płyta albo None)."""
    state = ((sheet.meta or {}).get('sheet') or {}).get('recipe')
    if not state or edge.geomType() != 'LINE':
        return edge, None
    try:
        base = shm.base_solid(state['base'])
    except Exception:
        return edge, None
    a, b = np.array(edge.startPoint().toTuple(), float), np.array(edge.endPoint().toTuple(), float)
    d = _unit(b - a)
    for e in base.Edges():
        if e.geomType() != 'LINE':
            continue
        p, q = np.array(e.startPoint().toTuple(), float), np.array(e.endPoint().toTuple(), float)
        u = _unit(q - p)
        if abs(abs(float(u @ d)) - 1) > 1e-6:
            continue
        off = (a - p) - u * float((a - p) @ u)
        if np.linalg.norm(off) > 1e-4:
            continue
        lo, hi = sorted((0.0, float((q - p) @ u)))
        s0, s1 = sorted((float((a - p) @ u), float((b - p) @ u)))
        if not (s0 >= lo - 1e-4 and s1 <= hi + 1e-4):
            continue
        # pełna krawędź płyty bazowej: ścianka dochodzi do sąsiednich kołnierzy (gięcia wycina docięcie do blachy,
        # a noski powstają tylko na płaskich częściach)
        return e, base
    return edge, None


def scaled_body(body, factors, center):
    """Obiekt przeskalowany wokół center. Szkic: płaszczyzna razem z nim. Blacha (skala jednakowa): przepis gięć też,
    więc dalej się rozkłada i zgina; skala różna w osiach zamienia ją w zwykłą bryłę. Płyta: nowa grubość."""
    from . import plywood as pw
    f = [float(v) for v in factors]
    uniform = max(f) - min(f) < 1e-12
    if body.kind == 'image':          # obraz-podkład: skala jednakowa zmienia szerokość i środek (proporcje obrazu są stałe)
        if not uniform:
            raise kernel.CadError(f'{body.name}: obraz skaluje się jednakowo we wszystkich osiach.')
        from . import imagebg
        c = np.asarray(body.meta['image']['center'], float)
        c2 = np.asarray(center, float) + (c - np.asarray(center, float)) * f[0]
        return imagebg.with_settings(body, width=float(body.meta['image']['width']) * f[0], plane=None, center=c2)
    m = kernel.scale_matrix(f, center)
    shape = kernel.scaled(body.shape, f, center)
    meta = dict(body.meta) if body.meta else None
    plane = body.plane
    if body.kind == 'sketch':
        frame = kernel.frame_of(body.plane)
        o = m[:3, :3] @ np.asarray(frame.origin, float) + m[:3, 3]
        x = _unit(m[:3, :3] @ np.asarray(frame.xdir, float))
        n = _unit(np.linalg.inv(m[:3, :3]).T @ np.asarray(frame.normal, float))
        if isinstance(body.plane, str) and np.allclose(n, frame.normal, atol=1e-9) and abs(float((o - np.asarray(frame.origin, float)) @ n)) < 1e-9:
            plane = body.plane
        else:
            plane = kernel.Frame(tuple(float(v) for v in o), tuple(float(v) for v in x), tuple(float(v) for v in n))
    if meta and meta.get('sheet'):
        state = meta['sheet']
        if state.get('flat'):
            raise kernel.CadError(f'{body.name}: najpierw zegnij blachę, potem ją skaluj.')
        if uniform:
            meta['sheet'] = dict(she.scaled_state(state, f[0], center), dirty=state.get('dirty', False))
            if state.get('tabs'):
                tabs = dict(state['tabs'])
                if tabs.get('volume') is not None:
                    tabs['volume'] = float(shape.Volume()) if abs(body.shape.Volume() - float(tabs['volume'])) <= 1e-6 else -1.0
                meta['sheet']['tabs'] = tabs
        else:
            meta.pop('sheet')                        # różna skala w osiach: blacha przestaje być blachą (zwykła bryła)
    if meta and meta.get('ply'):
        ply = dict(meta['ply'])
        if (ply.get('tab') or {}).get('unfold'):
            raise kernel.CadError(f'{body.name}: najpierw zegnij blachę ze ściankami, potem ją skaluj.')
        try:
            ply['t'] = float(ply['t']) * f[0] if uniform and ply.get('t') else pw.panel_info(shape)['t']
        except Exception:
            pass
        if ply.get('fold'):
            ply['fold'] = pw.fold_placed(ply['fold'], m[:3, :4])     # rozłożenie / złożenie skaluje się razem z płytą
        if ply.get('tab') and uniform:
            tab = dict(ply['tab'], length=float(ply['tab'].get('length', 0)) * f[0])
            if tab.get('seg'):
                tab['seg'] = [[float(v) * f[0] for v in q] for q in tab['seg']]      # w układzie płyty: skaluje się wprost
            if tab.get('recipe'):
                r = dict(tab['recipe'])
                for key in ('t', 'length', 'width'):
                    if r.get(key):
                        r[key] = float(r[key]) * f[0]
                tab['recipe'] = r
            ply['tab'] = tab
        elif ply.get('tab'):
            ply['tab'] = {k: v for k, v in ply['tab'].items() if k not in ('recipe', 'seg')}
        meta['ply'] = ply
    threads = body.threads if all(abs(v - 1) < 1e-12 for v in f) else ()      # gwint normowy nie pasuje do przeskalowanego otworu
    mesh = kernel.mesh_moved(body.mesh, m) if body.mesh is not None else None
    if mesh is not None:
        mesh = replace(mesh, size=float(mesh.size) * max(f))
    return replace(body, shape=shape, plane=plane, meta=meta, threads=threads, mesh=mesh if mesh is not None else _deferred_or_mesh(shape))


def run_scale(bodies, recipe):
    """Skalowanie: obiekty (np. cała grupa) zmieniają rozmiar wokół wspólnego punktu (recipe['center'])."""
    ids = set(recipe['ids'])
    f = [float(v) for v in recipe['f']]
    return [scaled_body(b, f, recipe['center']) if b.id in ids else b for b in bodies]


def _box_of(shape, t, up=None):
    """Prostopadłościan płyty w jej własnych osiach (x wzdłuż najdłuższej krawędzi, z - grubość) obejmujący kształt."""
    return shm.base_solid(_wall_base(shape, t, up))


def _wall_base(box, t, up=None):
    """Opis płyty bazowej blachy (jak przy Konwertuj na blachę) dla prostopadłościennej ścianki: x wzdłuż krawędzi,
    z w grubości."""
    from . import plywood as pw
    info = pw.panel_info(box, t)
    z = info['n']
    best, length = None, 0.0
    for e in box.Edges():
        a, b = np.array(e.startPoint().toTuple(), float), np.array(e.endPoint().toTuple(), float)
        d = b - a
        if abs(float(_unit(d) @ z)) < 1e-6 and np.linalg.norm(d) > length:
            best, length = _unit(d), float(np.linalg.norm(d))
    x = best
    y = np.cross(z, x)
    if up is not None and float(y @ np.asarray(up, float)) < 0:
        x, y = -x, -y                       # y od płyty, z której wychodzi ścianka (stały układ jej blachy)
    pts = pw._points(box)
    o = x * float((pts @ x).min()) + y * float((pts @ y).min()) + z * float((pts @ z).min())
    span = lambda v: float((pts @ v).max() - (pts @ v).min())
    return dict(o=[float(c) for c in o], x=[float(c) for c in x], y=[float(c) for c in y], z=[float(c) for c in z],
                lx=span(x), ly=span(y), lz=float(t))


SHEET_GROUP = 'sheet-'      # grupa blachy ze ściankami na noski (nie łączy pozycji listy Obiekty w jedną)


def run_sheet_tabwall(bodies, recipe):
    """Kołnierz na noski (Blacha): płaska ścianka zamiast gięcia na krawędzi blachy (albo innej takiej ścianki), połączona
    noskami z płytą, z której wychodzi, i z sąsiednimi ściankami na noski. Blacha dostaje gniazda / noski jak przy
    zwykłym cięciu (zmiana kształtu blachy), ścianka jest osobną płytą (do cięcia jak płyty ze Sklejki)."""
    from . import plywood as pw
    if not recipe.get('_legacy'):bodies=ensure_sheet_joints(bodies,recipe['id'])
    originals={b.id:b for b in bodies}
    sheet = _body(bodies, recipe['id'])
    index = edge_indices(sheet.shape, recipe['edges'])[0]
    edge = sheet.shape.Edges()[index]
    t = float(recipe['t'])
    try:
        flat_region, _n = pw.edge_plate(sheet.shape, edge, t)      # płaska część płyty: tylko tu wolno ciąć gniazda
    except kernel.CadError:
        flat_region = None
    edge, plate = _nominal_edge(sheet, edge)
    wall, plate, up = pw.tab_wall(sheet.shape, edge, t, float(recipe['length']), recipe.get('measure', 'outer'), bool(recipe.get('flip')), plate)
    root=sheet_root(bodies,sheet.id)
    if not recipe.get('_legacy') and any(_bent_wall(w) for w in sheet_tab_walls(bodies,root.id)):
        from . import sheetassembly,sheetjoints
        wid=(recipe.get('out') or [uuid.uuid4().hex])[0] if isinstance(recipe.get('out'),list) else recipe.get('out') or uuid.uuid4().hex
        frame=np.linalg.inv(_sheet_frame(sheet))
        seg=[(frame@np.append(np.array(q.toTuple()),1.))[:3].tolist() for q in (edge.startPoint(),edge.endPoint())]
        meta=pw.ply_meta(t,'laser')
        meta['ply']['tab']=dict(sheet=sheet.id,length=float(recipe['length']),measure=recipe.get('measure','outer'),seg=seg,
                               recipe={key:recipe.get(key) for key in ('t','length','measure','flip','width','fit','corner')})
        nominal=dict(base=_wall_base(wall,t,up),t=t,flanges=[],rules={})
        meta['sheet']=sheetjoints.remember(wall,she.state(nominal))
        new=Body(_next_names(bodies,'Ścianka blachy',1)[0],wall,id=wid,meta=meta,group=root.group,folder=root.folder or root.name)
        return sheetassembly.rebuild([*bodies,new],dict(root.meta['sheet']['recipe'],id=root.id))
    box_wall = wall
    pieces = _flat_pieces(sheet)            # płaskie części blachy (podstawa, ramiona kołnierzy) - tylko tam noski i gniazda
    neighbours = [b for b in bodies if b.kind == 'solid' and b.visible and b.id != sheet.id and pw.is_panel(b) and pw._boxes_near(wall, b.shape)]
    seam_joined = []
    if recipe.get('corner'):
        # nakładające się ścianki w jednej płaszczyźnie: narożnik Równolegle / Blacharskie z noskami w płaszczyźnie
        others = [(b.id, b.shape, (b.meta or {}).get('ply', {}).get('t')) for b in neighbours]
        wall, seamed, seam_joined = pw.resolve_overlaps(wall, t, others, recipe['corner'], float(recipe.get('width') or 0),
                                                        float(recipe.get('fit', 0.0)))
        neighbours = [b.changed(seamed[b.id]) if b.id in seamed else b for b in neighbours]
        bodies = [next((n for n in neighbours if n.id == b.id), b) for b in bodies]
    # docięcie także do innych blach w pobliżu (np. kołnierz gięty blachy, na której stoi ścianka pod tym wywinięciem)
    solids = [b.shape for b in bodies if b.kind == 'solid' and b.visible and b.id != sheet.id and not pw.is_panel(b)
              and (b.meta or {}).get('sheet') and pw._boxes_near(wall, b.shape)]
    wall = _ply_trim(wall, [sheet.shape, *[b.shape for b in neighbours], *solids])
    box_wall = _box_of(wall, t, up)              # płyta ścianki (bez nosków) - opis blachy ścianki
    wid = (recipe.get('out') or [uuid.uuid4().hex])[0] if isinstance(recipe.get('out'), list) else (recipe.get('out') or uuid.uuid4().hex)
    wp = dict(id=wid, shape=wall, **pw.panel_info(wall, t))
    # styki z płaskimi częściami blachy: płyta, na której stoi ścianka, i ramiona sąsiednich kołnierzy giętych
    contacts = []
    plates = pieces if pieces else [plate]
    platen = None
    for k, piece in enumerate(plates):
        if not pw._boxes_near(wall, piece) or wall.distance(piece) > 1e-4:
            continue
        try:
            pp = dict(id=f'{sheet.id}~{k}', shape=piece, **pw.panel_info(piece, t))
        except kernel.CadError:
            continue
        for c in pw.find_contacts([wp, pp])[0]:
            c = dict(c, a=sheet.id if c['a'] == pp['id'] else c['a'], b=sheet.id if c['b'] == pp['id'] else c['b'])
            c['key'] = f"{c['a']}:{c['b']}:{k}"
            contacts.append(c)
            platen = platen if platen is not None else pp['n']
    if not contacts and pieces:
        pp = dict(id=f'{sheet.id}~p', shape=plate, **pw.panel_info(plate, t))
        for c in pw.find_contacts([wp, pp])[0]:
            c = dict(c, a=sheet.id if c['a'] == pp['id'] else c['a'], b=sheet.id if c['b'] == pp['id'] else c['b'])
            c['key'] = f"{c['a']}:{c['b']}:p"
            contacts.append(c)
            platen = pp['n']
    if not contacts:
        raise kernel.CadError('Ścianka nie styka się z płytą blachy - sprawdź krawędź i stronę.')
    platep = dict(n=platen)
    near = [dict(id=b.id, shape=b.shape, **pw.panel_info(b.shape, (b.meta or {}).get('ply', {}).get('t'))) for b in neighbours]
    for c in pw.find_contacts([wp, *near])[0]:
        if wid in (c['a'], c['b']):
            contacts.append(c)
    meth = 'laser'
    for c in contacts:
        c['joint'] = pw.joint_for(meth, c['kind'])
    shapes = {wid: (wall, wp['n']), sheet.id: (sheet.shape, platep['n'])}
    for p in near:
        shapes[p['id']] = (p['shape'], p['n'])
    failures = []
    out = pw.apply_joints(shapes, contacts, dict(method=meth, width=float(recipe.get('width') or 0), fit=float(recipe.get('fit', 0.0))),
                          failures=failures)
    failed = {k for k, _ in failures}
    mains = [c.get('key') for c in contacts if sheet.id in (c['a'], c['b'])]
    if mains and all(k in failed for k in mains):
        raise kernel.CadError('Nie udało się połączyć ścianki z blachą noskami: ' + next(m for k, m in failures if k in mains))
    partners = {wid: set(seam_joined)}
    for j in seam_joined:
        partners.setdefault(j, set()).add(wid)
    for c in contacts:
        key = c.get('key', f"{c['a']}:{c['b']}")
        if key in failed:
            continue
        other = c['b'] if c['a'] == wid else c['a']
        partners[wid].add(other)
        partners.setdefault(other, set()).add(wid)
    if sheet.id in out and (sheet.meta or {}).get('sheet') and (pieces or flat_region is not None):
        # gniazda (z luzem) tylko w płaskich częściach blachy - nie w łukach gięć; dodane noski blachy nie dotykają gięć
        regions = pieces or [flat_region]
        bends = _bend_pieces(sheet)
        try:
            removed = kernel.boolean('subtract', sheet.shape, [out[sheet.id]])
        except kernel.CadError:
            removed = None
        try:
            added = kernel.boolean('subtract', out[sheet.id], [sheet.shape])
        except kernel.CadError:
            added = None
        new_shape = sheet.shape
        if removed is not None and removed.Solids():
            cuts = [c for c in (pw._common(removed, r) for r in regions) if c is not None]
            if cuts:
                new_shape = kernel.boolean('subtract', new_shape, cuts)
        if added is not None and added.Solids():
            keep = [x for x in added.Solids() if x.Volume() > 1e-6 and all(x.distance(b) > 1e-4 for b in bends)]
            if keep:
                new_shape = kernel.boolean('union', new_shape, keep)
        out[sheet.id] = new_shape
    if wid in out and sheet.id in out:
        # nosek ścianki w miejscu, gdzie blacha nie ma gniazda (gięcie) - ścianka docięta do blachy, nic nie nachodzi
        try:
            trimmed = kernel.boolean('subtract', out[wid], [out[sheet.id]])
            out[wid] = pw._main_solid(trimmed)
        except kernel.CadError:
            pass
    # blacha i jej ścianki na noski - jedna grupa (jeden element: zaznaczanie, przesuwanie, biblioteka)
    root = sheet
    seen = set()
    while ((root.meta or {}).get('ply') or {}).get('tab') and root.id not in seen:
        seen.add(root.id)
        parent = next((b for b in bodies if b.id == root.meta['ply']['tab'].get('sheet')), None)
        if parent is None:
            break
        root = parent
    members = {root.id, sheet.id, *(b.id for b in sheet_tab_walls(bodies, root.id))}
    group = root.group or sheet.group or recipe.get('group') or sheet.id
    if not group.startswith(SHEET_GROUP) and all(b.id in members for b in bodies if b.group == group):
        group = SHEET_GROUP + group           # grupa blachy: zaznaczanie razem, na liście Obiekty osobne pozycje
    folder = root.folder or root.name     # wspólna grupa (folder) na liście Obiekty
    result = []
    for b in bodies:
        if b.id in members and (b.group != group or b.folder != folder):
            b = replace(b, group=group, folder=folder)
        if b.id in out and b.id != wid:
            before = b
            b = b.changed(out[b.id])
            if (b.meta or {}).get('sheet') and not ((b.meta or {}).get('ply') or {}).get('tab'):
                # blacha z noskami ścianek: czy poza nimi ma inne zmiany (wtedy ścianek nie da się przeliczyć od nowa)
                info = dict((before.meta['sheet'] or {}).get('tabs') or {'clean': not before.meta['sheet'].get('dirty')})
                if info.get('volume') is not None and abs(before.shape.Volume() - info['volume']) > 1e-6:
                    info['clean'] = False
                info['volume'] = float(b.shape.Volume())
                b = replace(b, meta=dict(b.meta, sheet=dict(b.meta['sheet'], tabs=info)))
        if b.id != wid and pw.is_panel(b) and b.id in partners and partners[b.id]:
            ply = dict(b.meta['ply'], joined=sorted(set(b.meta['ply'].get('joined', ())) | partners[b.id]))
            b = replace(b, meta=dict(b.meta, ply=ply))
        result.append(b)
    meta = pw.ply_meta(t, meth)
    meta['ply']['joined'] = sorted(partners[wid])
    seg = [np.array(edge.startPoint().toTuple(), float), np.array(edge.endPoint().toTuple(), float)]
    to_local = np.linalg.inv(_sheet_frame(sheet))
    meta['ply']['tab'] = dict(sheet=sheet.id, length=float(recipe['length']), measure=recipe.get('measure', 'outer'),
                              # przepis ścianki - po nowym gięciu blachy ścianka liczy się od nowa (krawędź w układzie płyty)
                              recipe={k: recipe.get(k) for k in ('t', 'length', 'measure', 'flip', 'width', 'fit', 'corner')},
                              seg=[[float(v) for v in (to_local @ np.append(q, 1.0))[:3]] for q in seg])
    # ścianka jest też blachą (płyta bazowa = płyta ścianki): można na niej giąć kołnierze i zawinięcia; noski i docięcia
    # to zmiany na tej płycie (zachowywane przy kolejnych gięciach, rozkładaniu i zginaniu)
    try:
        meta['sheet'] = dict(she.state(dict(base=_wall_base(box_wall, t, up), t=t, flanges=[], rules={})), dirty=True)
    except Exception:
        pass
    name = _next_names(bodies, 'Ścianka blachy', 1)[0]
    new = Body(name, out.get(wid, wall), id=wid, meta=meta, folder=folder, group=group).prepared()
    from . import sheetjoints as joints
    return [joints.updated(originals.get(b.id),b) if b is new or (b.id in out and b.id!=wid) else b for b in [*result,new]]


def _wall_params(recipe):
    return dict(t=float(recipe['t']), h=float(recipe['h']), side=recipe.get('side', 'on'), flip=bool(recipe.get('flip')))


def ply_neighbour_walls(bodies, base, indices, recipe):
    """Ścianki tej samej podstawy (jeszcze bez połączeń, z tymi samymi ustawieniami): przeliczane razem z nowymi
    (wszystkie, nie tylko sąsiednie - każda ścianka zachowuje skosy z obu stron), żeby ścianki dodawane po jednej
    schodziły się tak samo jak dodane naraz.
    Zwraca {indeks krawędzi: id ścianki}."""
    from . import plywood as pw
    params = _wall_params(recipe)
    edges = base.shape.Edges()
    ends = []
    for i in indices:
        e = edges[i]
        ends += [np.array(e.startPoint().toTuple(), float), np.array(e.endPoint().toTuple(), float)]
    out = {}
    for b in bodies:
        ply = (b.meta or {}).get('ply') or {}
        info = ply.get('wall')
        if b.kind != 'solid' or not info or info.get('base') != base.id or ply.get('joined') or ply.get('fold'):
            continue
        if any(abs(float(info.get(k, 0)) - float(params[k])) > 1e-9 for k in ('t', 'h')) or info.get('side') != params['side'] \
                or bool(info.get('flip')) != params['flip']:
            continue
        try:
            j = edge_indices(base.shape, [info['edge']])[0]
        except Exception:
            continue
        if j in indices:
            continue
        out[j] = b.id          # wszystkie ścianki tej podstawy: skosy z obu stron każdej ścianki jak przy dodaniu naraz
    return out


def ply_walls(bodies, base, indices, recipe, neighbours=None):
    """Ścianki na krawędziach płyty-podstawy. Najdłuższe krawędzie najpierw: w narożnikach prostych dłuższe ścianki biegną
    przez całą długość, krótsze mieszczą się między nimi; w narożnikach pod innym kątem ścianki schodzą się na skos.
    Kolejne ścianki i inne płyty nie nachodzą na siebie. neighbours ({indeks: id}) - istniejące ścianki przeliczane
    razem z nowymi; zwraca wtedy (nowe ścianki, {id: nowy kształt sąsiada})."""
    from . import plywood as pw
    edges = base.shape.Edges()
    base_t = (base.meta or {}).get('ply', {}).get('t') if base.meta else None
    redo = dict(neighbours or {})
    others = _ply_others(bodies, {base.id, *recipe.get('ignore', ()), *redo.values()})     # płyty ukryte na liście obiektów - pomijane
    every = [*indices, *redo]
    order = sorted(every, key=lambda i: -edges[i].Length())
    made = pw.edge_walls(base.shape, [edges[i] for i in order], float(recipe['t']), float(recipe['h']), recipe.get('side', 'on'),
                         bool(recipe.get('flip')), base_t)
    shapes = {i: wall for i, (wall, _) in zip(order, made)}
    done = []
    result = {}
    trim_others = [] if recipe.get('corner') else others      # z zasadą narożników: najpierw narożniki, potem przycięcie
    for i in order:
        result[i] = _ply_trim(shapes[i], [*trim_others, *done])
        done.append(result[i])
    walls = [result[i] for i in sorted(indices, key=lambda i: -edges[i].Length())]
    if neighbours is None:
        return walls
    return walls, {bid: result[i] for i, bid in redo.items()}


def ply_wall_overlaps(bodies, walls, recipe, skip):
    """Nowe ścianki nakładające się na ścianki innych płyt (np. ścianki na ściankach skierowane w tę samą stronę):
    narożnik Równolegle / Blacharskie z noskami w płaszczyźnie. Zwraca (ścianki, {id: zmieniona płyta}, {indeks: [id]})."""
    from . import plywood as pw
    rule = recipe.get('corner')
    if not rule:
        return walls, {}, {}
    ignore = set(recipe.get('ignore', ())) | set(skip)
    others = [b for b in bodies if b.kind == 'solid' and b.visible and pw.is_panel(b) and b.id not in ignore]
    current = {b.id: b.shape for b in others}
    joined = {}
    out = []
    for k, wall in enumerate(walls):
        near = [(b.id, current[b.id], b.meta['ply'].get('t')) for b in others if pw._boxes_near(wall, current[b.id], 0.0)]
        wall, changed, ids = pw.resolve_overlaps(wall, float(recipe['t']), near, rule, float(recipe.get('width') or 0), float(recipe.get('fit', 0.0)))
        current.update(changed)
        joined[k] = ids
        wall = _ply_trim(wall, [current[b.id] for b in others if pw._boxes_near(wall, current[b.id], 0.0)])
        out.append(wall)
    return out, {i: current[i] for i in current if any(current[i] is not b.shape for b in others if b.id == i)}, joined


def ply_folder(bodies, base):
    """Grupa pudełka na liście obiektów: grupa podstawy albo nowa „Pudełko N”."""
    if base.folder:
        return base.folder
    used = {b.folder for b in bodies if b.folder}
    k = 1
    while f'Pudełko {k}' in used:
        k += 1
    return f'Pudełko {k}'


def run_ply_wall(bodies, recipe):
    """Ścianki; podstawa i ścianki trafiają do jednej grupy (całe pudełko razem na liście obiektów). Ścianki pamiętają
    krawędź podstawy, z której powstały - kolejne ścianki dodane obok przeliczają ich narożniki (jak przy dodaniu naraz)."""
    base = _body(bodies, recipe['base'])
    indices = edge_indices(base.shape, recipe['edges'])
    neighbours = ply_neighbour_walls(bodies, base, indices, recipe)
    walls, redone = ply_walls(bodies, base, indices, recipe, neighbours)
    walls, touched, seams = ply_wall_overlaps(bodies, walls, recipe, {base.id, *neighbours.values()})
    folder = recipe.get('folder') or ply_folder(bodies, base)
    order = sorted(indices, key=lambda i: -base.shape.Edges()[i].Length())
    made = _ply_bodies(bodies, walls, 'Ścianka', recipe, folder)
    partners = {}
    for k, ids in seams.items():
        for j in ids:
            partners.setdefault(made[k].id, set()).add(j)
            partners.setdefault(j, set()).add(made[k].id)

    def mark(b):
        if b.id in partners and (b.meta or {}).get('ply'):
            ply = dict(b.meta['ply'], joined=sorted(set(b.meta['ply'].get('joined', ())) | partners[b.id]))
            return replace(b, meta=dict(b.meta, ply=ply))
        return b
    kept = []
    for b in bodies:
        if b.id == base.id:
            b = replace(b, folder=folder)
        elif b.id in redone:
            b = b.changed(redone[b.id])
        elif b.id in touched:
            b = b.changed(touched[b.id])
        kept.append(mark(b))
    info = _wall_params(recipe)
    tagged = []
    for body, i in zip(made, order):
        ply = dict(body.meta['ply'], wall=dict(info, base=base.id, edge=edge_refs(base.shape, [i])[0]))
        tagged.append(mark(replace(body, meta=dict(body.meta, ply=ply))))
    return [*kept, *tagged]


def ply_between_shapes(bodies, recipe):
    from . import plywood as pw
    a, b = _body(bodies, recipe['a']['id']), _body(bodies, recipe['b']['id'])
    fa, na = match_face(a.shape, recipe['a'])
    fb, _ = match_face(b.shape, recipe['b'])
    pa = np.array(fa.Center().toTuple(), float)
    pb = np.array(fb.Center().toTuple(), float)
    return pw.between_panels(fa, pa, na, fb, pb, float(recipe['t']), recipe.get('pos'), int(recipe.get('count', 1)), bool(recipe.get('turn')))


def ply_between_fit(bodies, shapes, recipe):
    """Nowe półki / przegrody wpasowane między istniejące płyty: przechodzące na wylot przez prostopadłą płytę dostają
    z nią nacięcia krzyżowe, a z pozostałymi tylko się stykają (przycięte). Płyty ukryte na liście obiektów (recipe['ignore'])
    są dla nowych płyt niewidoczne - nowe dodają się tak, jakby ich nie było.
    Zwraca (kształty nowych płyt, {id: zmieniona istniejąca płyta}, {id: id płyt połączonych krzyżowo})."""
    from . import plywood as pw
    ignore = set(recipe.get('ignore', ()))
    panels = [b for b in bodies if b.kind == 'solid' and b.visible and pw.is_panel(b) and b.id not in ignore]
    current = {b.id: b.shape for b in panels}
    joined = {}
    out = []
    for k, shp in enumerate(shapes):
        others = [(b.id, current[b.id], b.meta['ply'].get('t')) for b in panels]
        shp, changed, crossed = pw.cross_new(shp, float(recipe['t']), others, recipe.get('method', 'cnc'), recipe.get('fit'),
                                              recipe.get('tool'), recipe.get('corner', 'dog'))
        current.update(changed)
        joined[k] = crossed
        rest = [current[b.id] for b in panels if b.id not in crossed]
        before = shp.Volume()
        shp = _ply_trim(shp, rest)
        if shp.Volume() < .2 * before:
            raise kernel.CadError('W tym miejscu jest już płyta - nowa by się w niej zmieściła.')
        out.append(shp)
    changed = {pid: shape for pid, shape in current.items() if shape is not next(b.shape for b in panels if b.id == pid)}
    return out, changed, joined


def run_ply_between(bodies, recipe):
    shapes, _ = ply_between_shapes(bodies, recipe)
    shapes, changed, joined = ply_between_fit(bodies, shapes, recipe)
    a, b = _body(bodies, recipe['a']['id']), _body(bodies, recipe['b']['id'])
    folder = a.folder or b.folder                     # półka w grupie szafki / pudełka
    made = _ply_bodies(bodies, shapes, 'Półka' if not recipe.get('turn') else 'Przegroda', recipe, folder)
    partners = {}
    for k, crossed in joined.items():
        for oid in crossed:
            partners.setdefault(oid, set()).add(made[k].id)
            partners.setdefault(made[k].id, set()).add(oid)
    out = []
    for body in [*bodies, *made]:
        if body.id in changed:
            body = body.changed(changed[body.id])
        if body.id in partners:
            ply = dict(body.meta['ply'])
            ply['joined'] = sorted(set(ply.get('joined', ())) | partners[body.id])
            body = replace(body, meta={**(body.meta or {}), 'ply': ply})
        out.append(body)
    return out


def ply_contacts(bodies, recipe):
    """Styki płyt z kroku połączeń z wybranym połączeniem (zapisane dla pary albo domyślne dla metody)."""
    from . import plywood as pw
    ids = set(recipe['ids'])
    panels = pw.panels_of([b for b in bodies if b.id in ids])
    contacts, skipped = pw.find_contacts(panels)
    chosen = recipe.get('joints') or {}
    meth = recipe.get('params', {}).get('method', 'cnc')
    for c in contacts:
        c['joint'] = pw.joint_for(meth, c['kind'], chosen.get(c['key']))
    return panels, contacts, skipped


def run_ply_fold(bodies, recipe):
    """Rozłóż płyty (flat=True) / Złóż płyty (flat=False). Płyty tylko się przesuwają i obracają, więc siatki są
    przekształcane, a nie liczone od nowa."""
    from . import plywood as pw
    ids = list(recipe['ids'])
    items = []
    for i in ids:
        b = _body(bodies, i)
        ply = (b.meta or {}).get('ply') or {}
        items.append(dict(id=b.id, shape=b.shape, t=ply.get('t'), fold=ply.get('fold')))
    moves, states = pw.fold_targets(items, bool(recipe['flat']), key=recipe.get('key'))
    if not moves:
        raise kernel.CadError('Płyty są już ' + ('rozłożone.' if recipe['flat'] else 'złożone (albo nigdy nie były rozkładane).'))
    out = []
    for b in bodies:
        m = moves.get(b.id)
        if m is None:
            out.append(b)
            continue
        shape = pw.apply_matrix(b.shape, m)
        meta = dict(b.meta or {})
        meta['ply'] = dict(meta.get('ply') or {}, fold=states[b.id])
        out.append(replace(b, shape=shape, mesh=kernel.mesh_moved(b.mesh, m) if b.mesh is not None else _deferred_or_mesh(shape),
                           meta=meta, threads=b.threads))
    return tuple(out)


def _deferred_or_mesh(shape):
    from .document import _mesh
    return _mesh(shape)


def run_ply_joints(bodies, recipe, failures=None):
    """Połączenia sklejki. Styk, którego nie da się połączyć, jest pomijany (reszta się wykonuje), a opis trafia do failures."""
    from . import plywood as pw
    panels, contacts, _ = ply_contacts(bodies, recipe)
    if not contacts:
        raise kernel.CadError('Płyty się nie stykają - nie ma czego połączyć.')
    params = recipe.get('params', {})
    failed = [] if failures is None else failures
    shapes = pw.apply_joints({p['id']: (p['shape'], p['n']) for p in panels}, contacts, params, failed)
    bad = {key for key, _ in failed}
    if contacts and all(c['key'] in bad or c['joint'] == 'none' for c in contacts) and bad:
        raise kernel.CadError('Nie udało się wykonać żadnego połączenia: ' + failed[0][1])
    partners = {}
    for c in contacts:
        if c['joint'] != 'none' and c['key'] not in bad:
            partners.setdefault(c['a'], set()).add(c['b'])
            partners.setdefault(c['b'], set()).add(c['a'])
    out = []
    for b in bodies:
        if b.id in shapes or b.id in partners:
            ply = dict(b.meta['ply'])
            ply['method'] = params.get('method', ply.get('method', 'cnc'))
            ply['joined'] = sorted(set(ply.get('joined', ())) | partners.get(b.id, set()))
            nb = b.changed(shapes[b.id]) if b.id in shapes else b
            out.append(replace(nb, meta={**(b.meta or {}), 'ply': ply}))
        else:
            out.append(b)
    return out


def ply_joints_preview_job(bodies, recipe):
    """W procesie liczącym (osobny rdzeń): połączenia sklejki do podglądu - tylko zmienione płyty, razem z siatkami,
    żeby okno nie liczyło niczego samo."""
    from . import plywood as pw
    panels, contacts, _ = ply_contacts(bodies, recipe)
    if not contacts:
        return {}, []
    failed = []
    shapes = pw.apply_joints({p['id']: (p['shape'], p['n']) for p in panels}, contacts, recipe.get('params', {}), failed)
    return {pid: (shape, kernel.display_mesh(shape)) for pid, shape in shapes.items()}, failed


def ply_detect_job(bodies, ids):
    """W procesie liczącym: styki płyt (do listy połączeń) - bez kształtów w wyniku (lekkie do przesłania)."""
    from . import plywood as pw
    panels = pw.panels_of([b for b in bodies if b.id in set(ids)])
    contacts, skipped = pw.find_contacts(panels)
    light_contacts = [{k: v for k, v in c.items() if k != 'ends'} for c in contacts]
    return [p['id'] for p in panels], {p['id']: p['name'] for p in panels}, {p['id']: p['method'] for p in panels}, light_contacts, skipped


def run_multi(bodies, recipe):
    """Ta sama operacja na kilku zaznaczonych obiektach (lustro, szyk, przecięcie, skorupa...): kolejne kroki po kolei,
    jako jeden krok historii."""
    out = list(bodies)
    for step in recipe['steps']:
        out = list(run_recipe(out, step))
    return out


def run_folder(bodies, recipe):
    """Grupa (folder) na liście obiektów: przeniesienie do grupy, wyjęcie z niej (pusta nazwa) albo zmiana nazwy."""
    ids, folder = set(recipe['ids']), str(recipe.get('folder') or '')[:60]
    return [replace(b, folder=folder) if b.id in ids else b for b in bodies]


def link_of(body):
    """Identyfikator połączenia (Edycja → Połącz), do którego należy obiekt, albo ''."""
    link = ((body.meta or {}).get('link') or {}) if body is not None else {}
    return link.get('id', '') if isinstance(link, dict) else ''


def run_link(bodies, recipe):
    """Połącz: obiekty zachowują się jak jeden (zaznaczanie, przesuwanie, cięcie innych brył), ale pozostają osobnymi
    bryłami; trafiają do wspólnej grupy na liście Obiekty (poprzednia grupa każdego zapamiętana). Rozłącz: każdy obiekt
    wraca do swojej grupy, połączenie znika."""
    if recipe.get('action') == 'split':
        links = set(recipe.get('links') or ())
        out = []
        for b in bodies:
            link = (b.meta or {}).get('link') if b.meta else None
            if isinstance(link, dict) and link.get('id') in links:
                meta = {k: v for k, v in b.meta.items() if k != 'link'} or None
                b = replace(b, meta=meta, folder=str(link.get('folder') or ''))
            out.append(b)
        return out
    ids, lid, folder = set(recipe['ids']), recipe['link'], str(recipe.get('folder') or '')
    if not ids or any(_body(bodies, i) is None for i in ids):
        raise kernel.CadError('Obiekt połączony w tym kroku już nie istnieje.')
    out = []
    for b in bodies:
        if b.id in ids:
            old = (b.meta or {}).get('link') if b.meta else None
            keep = old.get('folder', '') if isinstance(old, dict) else b.folder      # wcześniejsza grupa (także sprzed starszego połączenia)
            b = replace(b, meta=dict(b.meta or {}, link={'id': lid, 'folder': keep}), folder=folder)
        out.append(b)
    return out


def run_sketchmeta(bodies, recipe):
    body = _body(bodies, recipe['id'])
    meta = recipe['meta']
    shape = meta_shape(body.plane, meta)
    return _replace(bodies, replace(body, shape=shape, mesh=kernel.display_mesh(shape), meta=meta))


def run_sketch_fillet(bodies, recipe):
    """Zaokrąglenie albo faza narożników szkicu (zakładka Szkic): recipe['items'] - [{id, corners (punkty 3D)}],
    kind 'fillet' (size - promień) albo 'chamfer' (size - odległość od narożnika). Kształt szkicu dostaje nowe krawędzie
    (łuki / odcinki fazy), ten sam identyfikator i nazwę."""
    kind, size = recipe.get('kind', 'fillet'), float(recipe['size'])
    changed = {}
    for item in recipe['items']:
        body = _body(bodies, item['id'])
        if body.kind != 'sketch':
            raise kernel.CadError('Zaokrąglać można tylko narożniki szkicu.')
        if (body.meta or {}).get('surface'):
            raise kernel.CadError('Szkic owinięty na powierzchni - narożniki zaokrąglij przed owinięciem.')
        current = kernel.sketch_corners(body.shape)
        corners = []
        for j, c in enumerate(item['corners']):
            c = np.asarray(c, float)
            index = (item.get('index') or [None] * len(item['corners']))[j]
            if any(float(np.linalg.norm(q - c)) < 1e-4 for q in current):
                corners.append(c)
            elif index is not None and 0 <= index < len(current):      # szkic zmieniony wcześniej w historii (np. inny wymiar):
                corners.append(np.asarray(current[index], float))       # ten sam narożnik po kolejności obchodzenia
            else:
                raise kernel.CadError('Wybranego narożnika nie ma już na szkicu - wybierz narożniki jeszcze raz.')
        wire = kernel.sketch_fillet(body.shape, body.plane, corners, size, kind)
        changed[body.id] = body.changed(wire)
    return [changed.get(b.id, b) for b in bodies]


def run_sketch_join(bodies, recipe):
    """Połącz szkice (zakładka Szkic): kilka szkiców w jednej płaszczyźnie staje się jednym szkicem - stykające się końce
    linii (np. cztery osobne boki kwadratu) tworzą ciągły obrys, więc Ofset, zaokrąglenie i wyciągnięcie działają na całość.
    Identyfikator, nazwę i grupę dostaje pierwszy szkic; pozostałe znikają z listy obiektów."""
    ids = list(dict.fromkeys(recipe['ids']))
    parts = [_body(bodies, i) for i in ids]
    if len(parts) < 2:
        raise kernel.CadError('Zaznacz co najmniej dwa szkice do połączenia.')
    if any(b.kind != 'sketch' for b in parts):
        raise kernel.CadError('Połączyć można tylko szkice.')
    if any((b.meta or {}).get('surface') for b in parts):
        raise kernel.CadError('Szkic owinięty na powierzchni nie łączy się z innymi.')
    key = plane_key(kernel.actual_frame(parts[0].shape, parts[0].plane))
    if any(plane_key(kernel.actual_frame(b.shape, b.plane)) != key for b in parts[1:]):
        raise kernel.CadError('Szkice leżą w różnych płaszczyznach - połączyć można tylko szkice z jednej płaszczyzny.')
    shape = kernel.sketch_join([b.shape for b in parts], float(recipe.get('tol', 1e-3)))
    first = parts[0]
    joined = replace(first, shape=shape, mesh=None, meta=None).prepared()
    gone = {b.id for b in parts[1:]}
    return [joined if b.id == first.id else b for b in bodies if b.id not in gone]


def run_sketch_mirror(bodies, recipe):
    """Lustro szkicu: odbicie kształtów szkicu względem linii w płaszczyźnie szkicu (płaszczyzna lustra: origin, normal -
    prostopadła do szkicu i zawiera linię). keep - oryginał zostaje, a odbicie jest nowym szkicem (out - jego id); otwarty
    kształt, który z odbiciem tworzy zamknięty obrys (połowa profilu), łączy się z nim w jeden szkic."""
    normal, origin = recipe['normal'], recipe['origin']
    keep = recipe.get('keep', True)
    ids = list(dict.fromkeys(recipe['ids']))
    outs = pad_ids(recipe.get('out', ()), len(ids), ids[0] + 'mirror') if keep else ids
    out = list(bodies)
    for n, ident in enumerate(ids):
        body = _body(out, ident)
        if body.kind != 'sketch':
            raise kernel.CadError('Lustro szkicu odbija tylko kształty szkicu.')
        if (body.meta or {}).get('surface'):
            raise kernel.CadError('Szkic owinięty na powierzchni - odbij go przed owinięciem.')
        shape = kernel.mirror_plane(body.shape, normal, origin)
        if not keep:
            out = [replace(body, shape=shape, mesh=None, meta=None).prepared() if b.id == body.id else b for b in out]
            continue
        copy = Body(body.name + ' — odbicie', shape, 'sketch', body.plane, id=outs[n], color=body.color,
                    folder=body.folder).prepared()
        if kernel.closed_groups([body.shape.Edges(), shape.Edges()]):
            try:          # połowa profilu + odbicie = zamknięty obrys: jeden szkic
                wire = cq.Wire.assembleEdges([*body.shape.Edges(), *shape.Edges()])
                out = [replace(body, shape=wire, mesh=None, meta=None).prepared() if b.id == body.id else b for b in out]
                continue
            except Exception:
                pass
        at = next(i for i, b in enumerate(out) if b.id == body.id)
        out.insert(at + 1, copy)
    return out


def run_trim(bodies, recipe):
    """Nożyczki: usuwa kawałek szkicu (między przecięciami z innymi szkicami) najbliższy zapisanemu punktowi."""
    body = _body(bodies, recipe['id'])
    plane = kernel.actual_frame(body.shape, body.plane)
    group = sketch_groups(bodies).get(plane_key(plane))
    if group is None or body not in group[1]:
        raise kernel.CadError('Szkic nie jest już widoczny w tej płaszczyźnie.')
    members = group[1]
    pieces = kernel.trim_pieces([b.shape.Edges() for b in members], members.index(body))
    if not pieces:
        raise kernel.CadError('Brak kawałków do przycięcia.')
    mid = np.array(recipe['mid'], float)
    index = min(range(len(pieces)), key=lambda i: float(np.linalg.norm(np.array(pieces[i].positionAt(.5).toTuple()) - mid)))
    wires = kernel.trim_result(pieces, index)
    ids = pad_ids(recipe.get('out', ()), len(wires), (recipe.get('out') or [body.id])[0])
    made = [Body(body.name, w, 'sketch', body.plane, id=ids[i]).prepared() for i, w in enumerate(wires)]
    out = []
    for b in bodies:
        out.extend(made if b.id == body.id else [b])
    return merge_closed(out, plane)


def merge_closed(bodies, plane):
    """Otwarte kawałki szkiców w jednej płaszczyźnie, które razem tworzą zamknięty obrys, stają się jednym szkicem
    (na liście obiektów jedna pozycja). Nazwę i numer dostaje najstarszy z nich."""
    group = sketch_groups(bodies).get(plane_key(plane))
    if group is None:
        return bodies
    members = [b for b in group[1] if b.kind == 'sketch']
    joined = kernel.closed_groups([b.shape.Edges() for b in members])
    if not joined:
        return bodies
    replace_by, gone = {}, set()
    for indices in joined:
        parts = [members[i] for i in indices]
        try:
            wire = cq.Wire.assembleEdges([e for b in parts for e in b.shape.Edges()])
        except Exception:
            continue
        first = parts[0]
        replace_by[first.id] = replace(first, shape=wire, mesh=None, meta=None).prepared()
        gone |= {b.id for b in parts[1:]}
    return [replace_by.get(b.id, b) for b in bodies if b.id not in gone]


def place_bodies(bodies, ids, move=(0, 0, 0), rotate=(0, 0, 0)):
    """Przesuwa i obraca (wokół wspólnego środka) wskazane obiekty: edycja położenia obiektów dodanych w kroku bez przepisu."""
    ids = set(ids)
    group = [b for b in bodies if b.id in ids]
    if not group:
        return tuple(bodies)
    center = np.mean([b.shape.Center().toTuple() for b in group], axis=0)
    out = []
    for b in bodies:
        if b.id not in ids:
            out.append(b)
            continue
        shape = b.shape
        for axis, angle in zip(((1, 0, 0), (0, 1, 0), (0, 0, 1)), rotate):
            if angle:
                shape = shape.rotate(tuple(float(c) for c in center), tuple(float(center[i] + axis[i]) for i in range(3)), float(angle))
        out.append(replace(b.changed(shape.translate(tuple(float(c) for c in move))), meta=None))
    return tuple(out)


RUNNERS = {'multi': run_multi, 'ply_panel': run_ply_panel, 'ply_wall': run_ply_wall, 'ply_between': run_ply_between, 'ply_joints': run_ply_joints, 'ply_fold': run_ply_fold, 'sheet_tabwall': run_sheet_tabwall, 'scale': run_scale, 'delete': run_delete, 'rename': run_rename, 'color': run_color, 'folder': run_folder, 'thread': run_thread, 'thread_real': run_thread_real, 'sketchmeta': run_sketchmeta, 'trim': run_trim, 'text': run_text, 'extrude': run_extrude, 'revolve': run_revolve, 'sweep': run_sweep, 'loft': run_loft, 'pattern': run_pattern, 'mod': run_mod, 'web': run_web, 'coil': run_coil, 'offplane': run_offplane, 'shell': run_shell, 'transform': run_transform, 'mirror': run_mirror, 'split': run_split, 'bool': run_bool, 'sheet': run_sheet, 'flange': run_flange, 'sheetbuild': run_sheetbuild, 'sheetmode':run_sheetmode, 'mate': run_mate, 'featmove': run_featmove, 'tilt': run_tilt, 'link': run_link, 'gear': run_gear, 'gear_pair': run_gear_pair, 'gear_system': run_gear_system, 'fastener': run_fastener, 'jar': run_jar, 'sketch_fillet': run_sketch_fillet, 'sketch_join': run_sketch_join, 'sketch_mirror': run_sketch_mirror, 'reblend': run_reblend, 'enclosure': run_enclosure, 'enc_hole': run_enc_hole, 'enc_vent': run_enc_vent, 'enc_rib': run_enc_rib, 'enc_ext': run_enc_ext, 'enc_part': run_enc_part, 'enc_panel': run_enc_panel, 'enc_cable': run_enc_cable, 'enc_opt': run_enc_opt, 'enc_fit': run_enc_fit, 'vent': run_vent, 'tex': run_tex, 'enc_regen': run_enc_regen, 'enc_mode': run_enc_mode, 'enc_convert': run_enc_convert, 'twist': run_twist}


_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow,
           ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}
_FUNCTIONS = {'sqrt': math.sqrt, 'sin': lambda x: math.sin(math.radians(x)), 'cos': lambda x: math.cos(math.radians(x)),
              'tan': lambda x: math.tan(math.radians(x)), 'abs': abs, 'min': min, 'max': max, 'round': round}


def _decimal(text):
    text = str(text).strip()
    return text if re.search(r'\b(min|max|round)\s*\(', text) else text.replace(',', '.')


def evaluate(text, variables=None):
    """Bezpieczne wyliczenie wyrażenia (liczby, + - * / ** %, nawiasy, zmienne, sqrt / sin / cos / tan / abs / min / max / round, pi)."""
    names = dict(variables or {})
    names.setdefault('pi', math.pi)

    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in names:
            return float(names[node.id])
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return float(_BINARY[type(node.op)](walk(node.left), walk(node.right)))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -walk(node.operand) if isinstance(node.op, ast.USub) else walk(node.operand)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS and not node.keywords:
            return float(_FUNCTIONS[node.func.id](*[walk(a) for a in node.args]))
        raise ValueError(ast.dump(node)[:40])

    try:
        value = walk(ast.parse(_decimal(text), mode='eval'))
    except Exception as exc:
        raise kernel.CadError(f'Nieprawidłowe wyrażenie: {text}') from exc
    if not math.isfinite(value):
        raise kernel.CadError(f'Wyrażenie nie daje liczby: {text}')
    return value


def variable_values(variables):
    """Zmienne projektu (nazwa -> wyrażenie) policzone po kolei: późniejsze mogą korzystać z wcześniejszych."""
    out = {}
    for name, expr in (variables or {}).items():
        out[name] = evaluate(expr, out)
    return out


def has_expr(obj):
    if isinstance(obj, dict):
        return ('expr' in obj and len(obj) == 1) or any(has_expr(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(has_expr(v) for v in obj)
    return False


def resolve(obj, values):
    """Zamienia {'expr': '...'} w przepisie na liczby (według zmiennych projektu)."""
    if isinstance(obj, dict):
        if len(obj) == 1 and 'expr' in obj:
            return evaluate(obj['expr'], values)
        return {k: resolve(v, values) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [resolve(v, values) for v in obj]
    return obj


class Context:
    """Więzy, zmienne i znacznik zmiany zmiennych przekazywane do przeliczania."""

    def __init__(self, constraints=(), values=None, force=False):
        self.constraints, self.values, self.force = list(constraints or ()), dict(values or {}), force


def _ctx(value):
    return value if isinstance(value, Context) else Context(value or ())


def changed_ids(before, current):
    """Identyfikatory obiektów, które różnią się między dwoma stanami (inny kształt, widoczność, nazwa albo brak po jednej stronie)."""
    bm, cm = {b.id: b for b in before}, {b.id: b for b in current}
    return {i for i in bm.keys() | cm.keys()
            if i not in bm or i not in cm or bm[i].shape is not cm[i].shape or bm[i].visible != cm[i].visible or bm[i].name != cm[i].name
            or bm[i].color != cm[i].color}


def reads(recipe, current):
    """Zbiór obiektów, od których zależy wynik kroku (None = nie wiadomo, trzeba liczyć od nowa)."""
    kind = recipe['type']
    if kind == 'multi':
        ids = set()
        for step in recipe['steps']:
            got = reads(step, current)
            if got is None:
                return None
            ids |= got
        return ids
    sketches = {b.id for b in current if b.kind == 'sketch'}
    if kind in ('extrude', 'revolve', 'sweep', 'loft'):
        ids = set(recipe.get('spent', ())) | set(recipe.get('join_to', ()))
        if kind == 'sweep':
            ids.add(recipe['path']['id'])
        for spec in recipe['profiles']:
            if spec['k'] in ('region', 'textgroup'):
                ids |= sketches
            elif spec['k'] == 'surfacetext':          # napis na powierzchni: jego litery i bryła pod nim
                members = [b for b in current if b.kind == 'sketch' and text_group_of(b.id) == spec['group']]
                ids |= {b.id for b in members} | {(b.meta or {}).get('surface', {}).get('target') for b in members} - {None}
            elif 'id' in spec:
                ids.add(spec['id'])
            else:
                return None
        return ids
    if kind == 'transform':
        return set(recipe.get('ids') or [recipe['id']])
    if kind == 'mod' and recipe.get('items'):
        return {item['id'] for item in recipe['items']}
    if kind in ('mod', 'shell', 'mirror', 'pattern', 'sketchmeta', 'rename', 'sheet', 'flange', 'sheetbuild', 'sheetmode', 'featmove', 'tilt', 'twist'):
        return {recipe['id']}
    if kind == 'web':
        return {recipe['body'], *recipe['sketches']}
    if kind == 'offplane':
        return {recipe['source']['id']} if recipe['source']['kind'] == 'plane' else set()
    if kind == 'coil':
        return {recipe['body']} if recipe.get('body') and recipe.get('op', 'join') != 'new' else set()
    if kind == 'bool':
        return {recipe['base'], *recipe['tools'], *(recipe.get('bases') or ())}
    if kind == 'mate':
        return {recipe['id']} if recipe.get('plane') else {recipe['id'], recipe['target']}
    if kind == 'split':
        return {recipe['id'], *([recipe['tool']] if recipe.get('tool') else [])}
    if kind in ('delete', 'folder', 'ply_fold', 'scale'):
        return set(recipe['ids'])
    if kind == 'color':
        return set(recipe.get('colors') or ())
    if kind == 'link':
        if recipe.get('action') == 'split':
            links = set(recipe.get('links') or ())
            return {b.id for b in current if link_of(b) in links}
        return set(recipe['ids'])
    if kind == 'sheet_tabwall':
        return None
    if kind == 'thread':
        return {item['id'] for item in recipe.get('items') or [recipe]}
    if kind == 'thread_real':
        return {recipe['id']}
    if kind == 'trim':
        return {recipe['id']} | sketches
    if kind == 'sketch_fillet':
        return {item['id'] for item in recipe.get('items') or ()}
    if kind in ('sketch_join', 'sketch_mirror'):
        return set(recipe['ids'])
    if kind == 'reblend':
        return {recipe['id']}
    if kind == 'enclosure':
        spec = recipe.get('spec') or {}
        face = (spec.get('frame') or {}).get('face') or {}
        cut = ((spec.get('split') or {}).get('face') or {}) if (spec.get('split') or {}).get('enabled') else {}
        return {s['id'] for s in spec.get('sources', [])} | {f['id'] for f in (face, cut) if f.get('id')}
    if kind == 'enc_vent':
        return {recipe['target']}
    if kind == 'vent':
        ex = {z.get('id') for z in recipe.get('exclusions') or [] if z.get('id')}
        sk = {(a.get('region') or {}).get('sketch') for a in recipe.get('areas') or [] if (a.get('region') or {}).get('sketch')}
        return {recipe['target'], *ex, *sk, *(recipe.get('out_ids') or [])}
    if kind == 'tex':
        p = recipe.get('p') or {}
        ex = {z.get('id') for z in recipe.get('exclusions') or [] if z.get('id')}
        sk = {(recipe.get('region') or {}).get('sketch'), p.get('custom_body'), *(g.get('curve') for g in p.get('gradients') or [])} - {None}
        return {recipe['target'], *ex, *sk, *(recipe.get('out_ids') or [])}
    if kind == 'enc_fit':
        return {*(recipe.get('sources') or []), *(recipe.get('out_ids') or [])}
    if kind == 'enc_opt':
        return set(recipe.get('reads') or []) or None
    if kind == 'enc_cable':
        return {recipe['target'], *(recipe.get('out_ids') or []), *(recipe.get('reads') or []),
                *(ep['comp'] for ep in (recipe.get('start') or {}, recipe.get('end') or {}) if ep.get('comp'))}
    if kind == 'enc_panel':
        return {recipe['target'], *(recipe.get('out_ids') or []), *(it['bore_sketch'] for it in recipe.get('items') or [] if it.get('bore_sketch'))}
    if kind == 'enc_part':
        return {recipe['target'], *(recipe.get('out_ids') or []), *([recipe['params']['sketch']] if (recipe.get('params') or {}).get('sketch') else [])}
    if kind == 'enc_ext':
        return {recipe['target'], *(recipe.get('out_ids') or []), *([recipe['params']['sketch']] if (recipe.get('params') or {}).get('sketch') else [])}
    if kind == 'enc_rib':
        return {recipe['target'], *([recipe['params']['sketch']] if (recipe.get('params') or {}).get('sketch') else [])}
    if kind in ('enc_regen', 'enc_mode', 'enc_convert'):
        return None                                   # zależy od całej grupy obudowy i jej elementów - liczone od nowa
    if kind == 'enc_hole':
        return {recipe['target'], *([recipe['whole']] if recipe.get('whole') else []), *(f[0] for f in recipe.get('faces') or []),
                *([recipe['sketch']] if recipe.get('sketch') else [])}
    if kind == 'gear':
        return {recipe['replace']} if recipe.get('replace') else set()
    if kind in ('gear_pair', 'gear_system'):
        return set()
    if kind == 'fastener':
        return set()
    if kind == 'jar':
        return set()
    if kind == 'text':
        return set()
    if kind == 'ply_panel':
        ids = set(recipe.get('spent', ()))
        for spec in recipe['profiles']:
            ids |= sketches if spec['k'] in ('region', 'textgroup') else {spec['id']}
        return ids
    if kind == 'ply_between':
        return None                      # przycina się do innych płyt i nacina krzyżowo istniejące - zależy od wszystkich
    if kind == 'ply_joints':
        return set(recipe['ids'])
    return None


def run_recipe(bodies, recipe, values=None):
    if values is not None and has_expr(recipe):
        recipe = resolve(recipe, values)
    return tuple(RUNNERS[recipe['type']](bodies, recipe))


def diff_apply(old_prev, old_cur, new_prev):
    """Ogólny krok bez przepisu: przenosi różnicę (dodane / usunięte / zmienione obiekty) na nowy stan poprzedni.
    Zwraca (bryły, czy_się_udało)."""
    prev, cur = {b.id: b for b in old_prev}, {b.id: b for b in old_cur}
    merged = {b.id: b for b in new_prev}
    ok = True
    for i in prev:
        if i not in cur:
            merged.pop(i, None)
    for i, b in cur.items():
        if i not in prev:
            merged.setdefault(i, b)
            continue
        ob, nb = prev[i], merged.get(i)
        if nb is None:
            continue
        if b.shape is not ob.shape:
            if nb.shape is ob.shape:
                merged[i] = replace(nb, shape=b.shape, mesh=b.mesh, meta=b.meta, name=b.name, visible=b.visible, plane=b.plane)
            else:
                ok = False          # ten obiekt zmienił się na wcześniejszym kroku, a ten krok nie ma przepisu
            continue
        changes = {f: getattr(b, f) for f in ('name', 'visible', 'plane', 'color', 'folder', 'group') if getattr(b, f) != getattr(ob, f)}
        if b.meta is not ob.meta and link_of(b) != link_of(ob):
            changes['meta'] = dict(nb.meta or {}, link=b.meta['link']) if link_of(b) else ({k: v for k, v in (nb.meta or {}).items() if k != 'link'} or None)   # połączenie (Edycja → Połącz) zmienione w tym kroku
        if changes:
            merged[i] = replace(nb, **changes)
    for i, b in cur.items():         # szkic dodany w tym kroku na ścianie bryły, która wcześniej się zmieniła: idzie za ścianą
        if i not in prev and merged.get(i) is b:
            moved = follow_surface(b, cur, merged)
            if moved is not None:
                merged[i] = moved
    order = [i for i in cur if i in merged] + [i for i in merged if i not in cur]
    return [merged[i] for i in order], ok


def surface_offset(shape, origin, normal, reach=None):
    """Przesunięcie wzdłuż normalnej od punktu origin do najbliższej ściany bryły zwróconej w tę samą stronę (None - brak)."""
    from OCP.IntCurvesFace import IntCurvesFace_Intersector
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
    n = np.asarray(normal, float)
    n = n / max(np.linalg.norm(n), 1e-12)
    box = kernel.bounds(shape)
    span = reach or max(box.xlen, box.ylen, box.zlen) * 1.5 + 1.0
    ray = gp_Lin(gp_Pnt(*[float(v) for v in origin]), gp_Dir(*[float(v) for v in n]))
    best = None
    for face in shape.Faces():
        inter = IntCurvesFace_Intersector(face.wrapped, 1e-6)
        inter.Perform(ray, -span, span)
        for j in range(1, inter.NbPnt() + 1):
            hit = inter.Pnt(j)
            try:
                facing = float(np.dot(np.asarray(face.normalAt(cq.Vector(hit.X(), hit.Y(), hit.Z())).toTuple(), float), n))
            except Exception:
                continue
            t = float(inter.WParameter(j))
            if facing > .5 and (best is None or abs(t) < abs(best)):
                best = t
    return best


def _resting_on(body, original):
    """Bryła, na której ścianie leży początek płaszczyzny szkicu (szkic narysowany na ścianie): {target, normal} albo None."""
    origin = cq.Vertex.makeVertex(*[float(c) for c in body.plane.origin])
    for other in original.values():
        if other.kind != 'solid':
            continue
        try:
            if other.shape.distance(origin) >= 1e-5:
                continue
            for face in other.shape.Faces():
                if face.distance(origin) < 1e-5:
                    n = np.array(face.normalAt(cq.Vector(*body.plane.origin)).toTuple(), float)     # na zewnątrz bryły
                    if abs(float(n @ np.asarray(body.plane.normal, float))) > .999:
                        return dict(target=other.id, normal=[float(c) for c in n])
        except Exception:
            continue
    return None


def follow_offset(body, surface, old_shape, new_shape):
    """O ile (wzdłuż normalnej ściany) przesunęła się ściana pod szkicem: różnica odległości od środka szkicu do najbliższej
    ściany zwróconej w tę samą stronę przed zmianą bryły i po niej (środek szkicu, nie początek jego płaszczyzny - początek
    może leżeć za inną częścią bryły). None - nie da się wyznaczyć."""
    n = surface.get('normal') or body.plane.normal
    try:
        point = np.array(body.shape.Center().toTuple(), float)
        before = surface_offset(old_shape, point, n)
        after = surface_offset(new_shape, point, n)
    except Exception:
        return None
    if after is None:
        return None
    return after - (before or 0.0)


def follow_plane(plane, point, normal, old_shape, new_shape):
    """Płaszczyzna szkicu (Frame) przesunięta za ścianą bryły, na której leży punkt `point` (np. napis po zmianie wysokości
    bryły). None - bez zmian."""
    if not isinstance(plane, kernel.Frame):
        return None
    try:
        before = surface_offset(old_shape, point, normal)
        after = surface_offset(new_shape, point, normal)
    except Exception:
        return None
    if before is None or after is None or abs(after - before) < 1e-6:
        return None
    n = np.asarray(normal, float)
    n = n / max(np.linalg.norm(n), 1e-12)
    move = n * (after - before)
    return kernel.Frame(tuple(float(a + b) for a, b in zip(plane.origin, move)), tuple(plane.xdir), tuple(plane.normal))


def follow_surface(body, original, current):
    """Szkic na ścianie bryły (meta surface) po zmianie tej bryły we wcześniejszym kroku: przesuwa się wzdłuż normalnej
    na nowe położenie ściany (np. wyższa bryła - szkic na górze idzie w górę, większy promień - szkic na walcu na zewnątrz).
    None - nic do zmiany."""
    meta = body.meta or {}
    surface = (meta.get('surface') or meta.get('support')) if body.kind == 'sketch' else None
    if not surface and body.kind == 'sketch' and isinstance(body.plane, kernel.Frame):
        surface = _resting_on(body, original)        # starsze projekty: szkic leżący na płaskiej ścianie bryły
    if not surface or not isinstance(body.plane, kernel.Frame):
        return None
    old_target, new_target = original.get(surface.get('target')), current.get(surface.get('target'))
    if old_target is None or new_target is None or old_target.shape is new_target.shape:
        return None
    t = follow_offset(body, surface, old_target.shape, new_target.shape)
    if t is None or abs(t) < 1e-6:
        return None
    n = np.asarray(surface.get('normal') or body.plane.normal, float)
    n = n / max(np.linalg.norm(n), 1e-12)
    move = tuple(float(c) for c in n * t)
    plane = kernel.Frame(tuple(float(a + b) for a, b in zip(body.plane.origin, move)), tuple(body.plane.xdir), tuple(body.plane.normal))
    return replace(body, shape=body.shape.translate(cq.Vector(*move)), plane=plane, mesh=None)


def meta_shape(plane, meta):
    t = meta['tool']
    pts = [tuple(p) for p in meta['points']]
    if t == 'line':
        return kernel.polyline(plane, pts, False)
    if t == 'arc':
        return kernel.arc3(plane, pts)
    if t == 'rect3':
        return kernel.rect3(plane, pts)
    return kernel.sketch_shape(t, plane, pts, meta.get('sides', 5))


def apply_constraints(bodies, constraints):
    """Więzy wymiarów: wymiar bi szkicu b = k * wymiar ai szkicu a albo = wyrażenie ze zmiennych projektu. Brak szkicu - więz pomijany."""
    ctx = _ctx(constraints)
    if not ctx.constraints:
        return tuple(bodies)
    bodies = list(bodies)
    for _ in range(len(ctx.constraints) + 1):      # kilka przebiegów: łańcuch więzów (A -> B -> C) ustala się niezależnie od kolejności
      changed = False
      for c in ctx.constraints:
          index = {b.id: i for i, b in enumerate(bodies)}
          if c['b'] not in index:
              continue
          b = bodies[index[c['b']]]
          if not (b.meta and b.meta.get('tool') in sm.EDITABLE):
              continue
          try:
              if 'expr' in c:
                  target = evaluate(c['expr'], ctx.values)
              else:
                  if c['a'] not in index:
                      continue
                  a = bodies[index[c['a']]]
                  if not (a.meta and a.meta.get('tool') in sm.EDITABLE):
                      continue
                  target = float(sm.values(a.meta)[c['ai']].replace(',', '.')) * float(c.get('k', 1.0))
              values = [float(x.replace(',', '.')) for x in sm.values(b.meta)]
              if abs(values[c['bi']] - target) < 1e-6:
                  continue
              values[c['bi']] = target
              meta = sm.apply_values(b.meta, values)
              shape = meta_shape(b.plane, meta)
              bodies[index[c['b']]] = Body(b.name, shape, b.kind, b.plane, b.id, b.visible, meta=meta).prepared()
              changed = True
          except Exception:
              continue
      if not changed:
        break
    return tuple(bodies)


def constraint_cycle(constraints):
    """True, gdy więzy wymiarów tworzą pętlę zależności (wymiar zależy od samego siebie przez inne)."""
    graph = {}
    for c in constraints:
        if 'a' in c:
            graph.setdefault((c['a'], c['ai']), set()).add((c['b'], c['bi']))
    state = {}

    def visit(node):
        state[node] = 1
        for nxt in graph.get(node, ()):
            if state.get(nxt) == 1 or (nxt not in state and visit(nxt)):
                return True
        state[node] = 2
        return False
    return any(node not in state and visit(node) for node in list(graph))


def rebuild(base, steps, constraints=(), job=None):
    ctx = _ctx(constraints)
    """Wykonuje kolejno kroki na stanie `base`. steps: lista (stan_przed_oryginalny, stan_po_oryginalny, info[, info_oryginalny]).
    Szybkie ścieżki: stan wejściowy nie zmienił się względem oryginału -> wynik oryginalny; krok niezależny od zmienionych obiektów ->
    przeniesienie różnicy bez ponownych obliczeń. Krok wyłączony ('off') niczego nie zmienia; nieprzeliczalny dostaje 'stale'.
    job: słownik {'cancel', 'i', 'n'} do przerywania i paska postępu. Zwraca (lista (bryły, info), liczba nieprzeliczonych)."""
    with kernel.deferred_mesh():          # stany pośrednie bez siatek: siatkuje się tylko stan, który potem widać
        return _rebuild(base, steps, ctx, job)


def _sheet_flanges(bodies, body_id):
    body = next((b for b in bodies if b.id == body_id), None)
    recipe = (((body.meta or {}).get('sheet') or {}).get('recipe') or {}) if body is not None else {}
    return list(recipe.get('flanges') or []) if recipe else None


def _rebase_sheet(recipe, before, current):
    """Krok blachy zapisuje całą listę kołnierzy. Po zmianie wcześniejszego kołnierza (edycja kroku) ten krok dokłada
    tylko swoje kołnierze do aktualnej listy - inaczej przywróciłby stare wartości wcześniejszych kołnierzy."""
    if recipe.get('type') != 'sheetbuild':
        return recipe
    old = _sheet_flanges(before, recipe['id'])
    new = _sheet_flanges(current, recipe['id'])
    flanges = list(recipe.get('flanges') or [])
    if old is None or new is None or old == new or len(flanges) < len(old):
        return recipe
    strip = lambda f: {k: v for k, v in f.items() if k != 'outside'}
    if any(strip(a) != strip(b) for a, b in zip(flanges, old)):
        return recipe            # krok zmienił wcześniejsze kołnierze - zostaje jak był
    return dict(recipe, flanges=[*new, *flanges[len(old):]])


# ---------- przeliczanie lokalne: krok w innym miejscu bryły niż wcześniejsza zmiana ----------
LOCAL_TYPES = {'thread', 'thread_real', 'mod', 'featmove', 'shell', 'tilt', 'extrude', 'revolve', 'sweep', 'loft', 'pattern', 'mirror'}
_SIG_CACHE = {}


def _face_signatures(shape):
    """Podpisy ścian bryły (rodzaj powierzchni, liczba krawędzi, pudełko) z pudełkami - do szybkiego porównania dwóch
    wersji bryły bez operacji logicznych."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopTools import TopTools_IndexedMapOfShape
    hit = _SIG_CACHE.get(id(shape))
    if hit is not None and hit[0]() is shape:
        return hit[1]
    out = {}
    for f in shape.Faces():
        box = Bnd_Box()
        BRepBndLib.Add_s(f.wrapped, box, False)
        if box.IsVoid():
            continue
        lo, hi = box.CornerMin(), box.CornerMax()
        edges = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(f.wrapped, TopAbs_EDGE, edges)
        key = (f.geomType(), edges.Extent(), *(round(v, 4) for v in (lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z())))
        out.setdefault(key, []).append((lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z()))
    if len(_SIG_CACHE) > 256:
        _SIG_CACHE.clear()
    _SIG_CACHE[id(shape)] = (weakref.ref(shape), out)
    return out


_VOL_CACHE = {}


def _volume(shape):
    """Objętość bryły zapamiętana dla kształtu (te same bryły porównywane są przy wielu krokach)."""
    hit = _VOL_CACHE.get(id(shape))
    if hit is not None and hit[0]() is shape:
        return hit[1]
    value = float(shape.Volume())
    if len(_VOL_CACHE) > 512:
        _VOL_CACHE.clear()
    _VOL_CACHE[id(shape)] = (weakref.ref(shape), value)
    return value


def _changed_box(a, b):
    """Pudełko obejmujące ściany, które różnią się między dwiema wersjami bryły (None - brak różnic)."""
    sa, sb = _face_signatures(a), _face_signatures(b)
    boxes = []
    for key in sa.keys() | sb.keys():
        na, nb = sa.get(key, []), sb.get(key, [])
        if len(na) != len(nb):
            boxes += na + nb
    if not boxes:
        return None
    arr = np.array(boxes, float)
    return np.concatenate([arr[:, :3].min(axis=0), arr[:, 3:].max(axis=0)])


def local_replay(before, after, current, recipe):
    """Krok, który zmienia jedną bryłę, a wcześniejsza zmiana tej bryły leży w innym miejscu niż obszar tego kroku:
    wynik kroku nie jest liczony od nowa - jego fragment (z poprzedniego wyniku) trafia do nowej bryły, a reszta bryły
    pochodzi z nowej wersji. Dwie szybkie operacje z prostopadłościanem zamiast np. kilkunastosekundowego gwintu.
    None - nie da się (wtedy zwykłe przeliczenie)."""
    if recipe.get('type') not in LOCAL_TYPES:
        return None
    try:
        touched = changed_ids(before, after)
        if len(touched) != 1:
            return None
        (bid,) = touched
        old_in = next((b for b in before if b.id == bid), None)
        old_out = next((b for b in after if b.id == bid), None)
        new_in = next((b for b in current if b.id == bid), None)
        if old_in is None or old_out is None or new_in is None or old_in.kind != 'solid' or new_in.kind != 'solid':
            return None
        if new_in.shape is old_in.shape:
            return None
        deps = reads(recipe, current)
        if deps is None or (deps - {bid}) & changed_ids(before, current):
            return None
        if len(old_in.shape.Solids()) != 1 or len(new_in.shape.Solids()) != 1 or len(old_out.shape.Solids()) != 1:
            return None
        step_box = _changed_box(old_in.shape, old_out.shape)        # gdzie ten krok zmienił bryłę
        edit_box = _changed_box(old_in.shape, new_in.shape)         # gdzie wcześniejsza zmiana zmieniła bryłę
        if step_box is None or edit_box is None:
            return None
        size = np.maximum(step_box[3:] - step_box[:3], 0)
        pad = max(1.0, 0.05 * float(size.max()))
        lo, hi = step_box[:3] - pad, step_box[3:] + pad
        if np.all(edit_box[:3] <= hi + 1e-6) and np.all(edit_box[3:] >= lo - 1e-6):
            return None                     # zmiana sięga obszaru tego kroku - trzeba liczyć od nowa
        cage = cq.Solid.makeBox(*(hi - lo), cq.Vector(*lo))
        outside = new_in.shape.cut(cage)
        inside = old_out.shape.intersect(cage)
        shape = kernel.boolean('union', outside, [inside])
        if len(shape.Solids()) != 1 or not shape.isValid():
            return None
        expect = _volume(new_in.shape) + _volume(old_out.shape) - _volume(old_in.shape)
        if abs(_volume(shape) - expect) > 1e-5 * max(1.0, abs(expect)) + 1e-3:
            return None
        body = old_out.changed(shape, None)
        body = replace(body, name=new_in.name, folder=new_in.folder, color=old_out.color, visible=old_out.visible, group=new_in.group)
        return tuple(body if b.id == bid else b for b in current)
    except Exception:
        return None


def _replay_step(current, recipe, values):
    """Krok przeliczany ponownie (w wątku przeliczania; proces liczący okazał się dwa razy wolniejszy - przesyłanie
    dużych brył tam i z powrotem kosztuje więcej niż samo liczenie)."""
    return run_recipe(current, recipe, values)


def _mod_units(recipe):
    """Pojedyncze elementy kroku zaokrąglenia / fazy (każda krawędź osobno, narożniki obiektu razem)."""
    units = []
    if recipe.get('groups'):
        for g, group in enumerate(recipe['groups']):
            units += [('groups', g, e) for e in range(len(group.get('edges') or ()))]
    elif recipe.get('items'):
        for n, item in enumerate(recipe['items']):
            units += [('items', n, e) for e in range(len(item.get('edges') or ()))]
            if item.get('verts'):
                units.append(('items', n, 'verts'))
    else:
        units += [('edges', None, e) for e in range(len(recipe.get('edges') or ()))]
        if recipe.get('verts'):
            units.append(('verts', None, None))
    return units


def _mod_subset(recipe, keep):
    """Przepis kroku zaokrąglenia ograniczony do elementów `keep` (None - nic nie zostało)."""
    keep = set(keep)
    out = dict(recipe)
    if recipe.get('groups'):
        groups = []
        for g, group in enumerate(recipe['groups']):
            edges = [r for e, r in enumerate(group.get('edges') or ()) if ('groups', g, e) in keep]
            if edges:
                groups.append(dict(group, edges=edges))
        if not groups:
            return None
        out['groups'] = groups
        return out
    if recipe.get('items'):
        items = []
        for n, item in enumerate(recipe['items']):
            edges = [r for e, r in enumerate(item.get('edges') or ()) if ('items', n, e) in keep]
            verts = ('items', n, 'verts') in keep
            if edges or verts:
                items.append(dict(item, edges=edges, **({} if verts else {'verts': [], 'vrefs': []})))
        if not items:
            return None
        out['items'] = items
        return out
    edges = [r for e, r in enumerate(recipe.get('edges') or ()) if ('edges', None, e) in keep]
    verts = ('verts', None, None) in keep
    if not edges and not verts:
        return None
    out['edges'] = edges
    if not verts:
        out['verts'], out['vrefs'] = [], []
    return out


def mod_partial(current, recipe, values=None):
    """Zaokrąglenie / faza, które po zmianie wcześniejszego kroku nie da się już policzyć w całości (np. otwór przesunięty
    tak, że nachodzi na inny): zostają krawędzie, które nadal pasują. (wynik, okrojony przepis, ile odpadło) albo
    (None, None, wszystkie) - żadna krawędź już nie pasuje (krok trzeba usunąć)."""
    units = _mod_units(recipe)
    if len(units) > 40:
        return None
    alone = []
    for u in units:
        try:
            run_recipe(current, _mod_subset(recipe, [u]), values)
            alone.append(u)
        except Exception:
            pass
    kept = []
    result = None
    for u in alone:
        trial = _mod_subset(recipe, kept + [u])
        try:
            result = run_recipe(current, trial, values)
            kept.append(u)
        except Exception:
            continue
    if not kept:
        return None, None, len(units)
    recipe = _mod_subset(recipe, kept)
    return run_recipe(current, recipe, values), recipe, len(units) - len(kept)


def _follow_recipe_plane(recipe, before, after, current):
    """Napis narysowany na ścianie bryły: gdy ta bryła zmieniła się we wcześniejszym kroku (np. jest niższa), płaszczyzna
    napisu idzie za ścianą - tak jak zwykłe szkice na ścianie."""
    if recipe.get('type') != 'text' or recipe.get('surface') or not isinstance(recipe.get('plane'), dict):
        return recipe
    try:
        plane = plane_from_json(recipe['plane'])
        known = {b.id for b in before}
        made = [b for b in after if b.id not in known and b.kind == 'sketch']
        if not made:
            return recipe
        point = np.array(kernel.compound([b.shape for b in made]).Center().toTuple(), float)
        vertex = cq.Vertex.makeVertex(*point)
        now = {b.id: b for b in current}
        for old in before:
            new = now.get(old.id)
            if old.kind != 'solid' or new is None or new.shape is old.shape or old.shape.distance(vertex) > 1e-4:
                continue
            face = min(old.shape.Faces(), key=lambda f: f.distance(vertex))
            normal = np.array(face.normalAt(cq.Vector(*point)).toTuple(), float)
            moved = follow_plane(plane, point, normal, old.shape, new.shape)
            return recipe if moved is None else dict(recipe, plane=plane_to_json(moved))
    except Exception:
        return recipe
    return recipe


def _rebuild(base, steps, ctx, job):
    out, failed, current = [], 0, tuple(base)
    for n, step in enumerate(steps):
        before, after, info = step[:3]
        original = step[3] if len(step) > 3 else info
        if job is not None:
            if job.get('cancel'):
                raise kernel.CadError('Przeliczanie przerwane.')
            job['i'], job['n'] = n, len(steps)
        info = {key: v for key, v in info.items() if key != 'stale'}
        original = {key: v for key, v in original.items() if key != 'stale'}
        recipe = info.get('op')
        result, why = None, None
        diff = changed_ids(before, current)
        expr_step = bool(recipe) and ctx.force and has_expr(recipe)
        if info == original and not diff and not expr_step:
            result = tuple(after)
        elif info.get('off'):
            result = current
        elif recipe and recipe.get('type') in RUNNERS:
            dependencies = reads(recipe, current) if (info == original and not expr_step) else None
            if dependencies is not None and not (dependencies & diff):
                merged, ok = diff_apply(before, after, current)
                result = tuple(merged) if ok else None
            if result is None:
                try:
                    recipe = _rebase_sheet(recipe, before, current)
                    if recipe is not info.get('op'):
                        info = dict(info, op=recipe)
                    recipe = _follow_recipe_plane(recipe, before, after, current)
                    if recipe is not info.get('op'):
                        info = dict(info, op=recipe)
                    result = None if (info != original or expr_step) else local_replay(before, after, current, recipe)
                    if result is None:
                        result = _replay_step(current, recipe, ctx.values)
                    elif job is not None:
                        job['local'] = job.get('local', 0) + 1
                except Exception as exc:
                    result, why = None, str(exc) or exc.__class__.__name__
                    if recipe.get('type') == 'mod' and not failed:      # wcześniejszy krok nie wyszedł: to on jest przyczyną, nie zaokrąglenie
                        try:
                            partial = mod_partial(current, recipe, ctx.values)
                        except Exception:
                            partial = None
                        if partial is not None:
                            what = 'Faza' if recipe.get('kind') == 'chamfer' else 'Zaokrąglenie'
                            notes = job.setdefault('notes', []) if job is not None else []
                            if partial[0] is None:          # żadna krawędź już nie pasuje: krok znika z historii
                                notes.append(f'{what} (krok {n + 1} przeliczania) już nie pasuje do bryły - usunięto je z historii.')
                                continue
                            result, recipe, lost = tuple(partial[0]), partial[1], partial[2]
                            info = dict(info, op=recipe)
                            notes.append(f'{what}: {lost} krawędzi już nie pasuje do bryły - usunięto je z kroku.')
        else:
            merged, ok = diff_apply(before, after, current)
            result = tuple(merged) if ok else None
            if not ok:
                why = 'Ten krok zmienił obiekt, który wcześniej został zmieniony, a krok nie ma przepisu do ponownego wykonania.'
        info.pop('why', None)
        if result is None:
            failed += 1
            info['stale'] = True
            info['why'] = why or 'Nie udało się przeliczyć tego kroku.'
            result = current
        result = apply_constraints(result, ctx)
        out.append((result, info))
        current = result
    return out, failed


def _steps(states, indices):
    return [(states[j - 1][0], states[j][0], states[j][1]) for j in indices]


def recompute(states, k, edited_bodies, constraints=(), job=None):
    """Po edycji kroku k (jego nowy wynik: edited_bodies) przelicza kolejne kroki. Zwraca (nowe stany, liczba nieprzeliczonych kroków)."""
    edited_bodies = apply_constraints(edited_bodies, constraints)
    head = list(states[:k]) + [(tuple(edited_bodies), {key: v for key, v in states[k][1].items() if key not in ('stale', 'why')})]
    tail, failed = rebuild(edited_bodies, _steps(states, range(k + 1, len(states))), constraints, job)
    return head + tail, failed


def blend_step(states, body_id, point, tol=1e-3):
    """Krok zaokrąglenia / fazy, który utworzył ścianę bryły w punkcie `point` (kliknięte zaokrąglenie) albo None."""
    point = np.asarray(point, float)
    for j in range(len(states) - 1, 0, -1):
        op = states[j][1].get('op') or {}
        if op.get('type') == 'transform' and body_id in (op.get('ids') or [op.get('id')]) and not states[j][1].get('off'):
            before = next((b for b in states[j - 1][0] if b.id == body_id), None)
            if before is None:
                return None
            v = tuple(float(c) for c in op['v'])
            tr, rot = (v, (0, 0, 0)) if op['mode'] == 'move' else ((0, 0, 0), v)
            m = np.asarray(kernel.transform_matrix(before.shape, tr, rot, op.get('center')), float)
            point = np.linalg.solve(m[:3, :3], point - m[:3, 3])      # punkt w położeniu bryły sprzed przesunięcia
            continue
        if op.get('type') != 'mod' or states[j][1].get('off'):
            continue
        vertex = cq.Vertex.makeVertex(*[float(c) for c in point])
        ids = {op.get('id')} | {item['id'] for item in op.get('items') or ()}
        if body_id not in ids:
            continue
        before = next((b for b in states[j - 1][0] if b.id == body_id), None)
        after = next((b for b in states[j][0] if b.id == body_id), None)
        if before is None or after is None:
            continue
        try:
            if any(f.distance(vertex) < tol for f in kernel.new_faces(before.shape, after.shape)):
                return j
        except Exception:
            continue
    return None


def change_step(states, body_id):
    """Krok, który ostatnio zmienił kształt obiektu (narysowanie szkicu albo zmiana jego wymiarów), jeśli zmianę obiektu
    można w nim zapisać: krok bez przepisu (rysowanie) albo zmiana wymiarów tego szkicu. None - nie można."""
    for j in range(len(states) - 1, 0, -1):
        before = next((b for b in states[j - 1][0] if b.id == body_id), None)
        after = next((b for b in states[j][0] if b.id == body_id), None)
        if after is None:
            return None
        if before is None or before.shape is not after.shape or before.plane != after.plane:
            op = states[j][1].get('op')
            if op is None or (op.get('type') == 'sketchmeta' and op.get('id') == body_id):
                return j
            return None
    return None


def amend(states, changes, constraints=(), job=None):
    """Zmiana istniejących obiektów zapisana w krokach, które je utworzyły (zamiast nowego kroku): changes {id: nowa wersja}.
    Dalsze kroki przeliczają się na zmienionych obiektach. Zwraca (nowe stany, liczba nieprzeliczonych) albo None."""
    targets = {}
    for body_id in changes:
        j = change_step(states, body_id)
        if j is None:
            return None
        targets.setdefault(j, []).append(body_id)
    ctx = _ctx(constraints)
    first = min(targets)
    out, failed, current = list(states[:first]), 0, tuple(states[first - 1][0])
    with kernel.deferred_mesh():
        for j in range(first, len(states)):
            if job is not None:
                if job.get('cancel'):
                    raise kernel.CadError('Przeliczanie przerwane.')
                job['i'], job['n'] = j - first, len(states) - first
            local = {}
            tail, bad = _rebuild(current, [(states[j - 1][0], states[j][0], states[j][1])], ctx, local)
            if job is not None and local.get('notes'):
                job.setdefault('notes', []).extend(local['notes'])
            if not tail:              # krok usunięty przy przeliczaniu (zaokrąglenie, które już nie pasuje)
                continue
            bodies, info = tail[0]
            failed += bad
            if j in targets:
                info = dict(info)
                patched = []
                for b in bodies:
                    new = changes.get(b.id) if b.id in targets[j] else None
                    if new is not None:
                        b = replace(b, shape=new.shape, mesh=new.mesh, meta=new.meta, plane=new.plane)
                        if (info.get('op') or {}).get('type') == 'sketchmeta':
                            info['op'] = dict(info['op'], meta=new.meta)
                    patched.append(b)
                bodies = apply_constraints(tuple(patched), ctx)
            out.append((tuple(bodies), info))
            current = tuple(bodies)
    return out, failed


def fold_point(states, ids, match):
    """Krok, do którego można dopisać kolejną taką samą zmianę tych obiektów (przesunięcie, obrót, skala, kolor, nazwa):
    ostatni krok spełniający `match`, po którym żaden krok nie korzysta z tych obiektów ani ich nie zmienia.
    Indeks kroku albo None (wtedy zwykły nowy krok)."""
    ids = set(ids)
    for j in range(len(states) - 1, 0, -1):
        info = states[j][1]
        op = info.get('op') or {}
        if info.get('off'):
            continue
        if not info.get('stale') and match(op):
            return j
        if changed_ids(states[j - 1][0], states[j][0]) & ids:
            return None
        if op.get('type') in RUNNERS:
            try:
                got = reads(op, states[j - 1][0])
            except Exception:
                got = None
            if got is None or got & ids:
                return None
    return None


def extrude_fold(states, recipe):
    """Kolejne wyciągnięcie (dodaj / wytnij) tej samej płaskiej ściany, która powstała w poprzednim wyciągnięciu (zmiana wymiaru
    bryły kolejnym pociągnięciem): (indeks kroku, łączny przepis) - to jedno wyciągnięcie o sumie odległości - albo None."""
    import numpy as np
    profiles = recipe.get('profiles') or []
    if recipe.get('mode') not in ('join', 'cut') or recipe.get('dir') != 'one' or len(profiles) != 1 or profiles[0].get('k') != 'face':
        return None
    new = profiles[0]
    n = np.array(new['normal'], float)
    c = np.array(new['centroid'], float)

    def match(op):
        if op.get('type') != 'extrude' or op.get('mode') != recipe['mode'] or op.get('dir') != 'one' or op.get('upto'):
            return False
        old = op.get('profiles') or []
        if len(old) != 1 or old[0].get('k') != 'face' or old[0].get('id') != new.get('id') or op.get('skip') != recipe.get('skip'):
            return False
        on = np.array(old[0]['normal'], float)
        if float(np.dot(on, n)) < 1 - 1e-6:
            return False
        end = np.array(old[0]['centroid'], float) + on * float(op['d1'])
        return float(np.linalg.norm(end - c)) < 1e-3 and abs(old[0].get('area', 0) - new.get('area', -1)) < 1e-3 * max(1.0, new.get('area', 1))

    j = fold_point(states, [new.get('id')], match)
    if j is None:
        return None
    old = states[j][1]['op']
    return j, dict(old, d1=float(old['d1']) + float(recipe['d1']))


def replace_step_op(states, j, op, constraints=(), job=None, label=None):
    """Krok j z nowym przepisem (np. łączne przesunięcie) i przeliczone dalsze kroki: (nowa oś czasu, nieprzeliczone)."""
    info = {k: v for k, v in states[j][1].items() if k not in ('stale', 'why')}
    info['op'] = op
    if label:
        info['label'] = label
    steps = [(states[j - 1][0], states[j][0], info, states[j][1]), *_steps(states, range(j + 1, len(states)))]
    tail, failed = rebuild(states[j - 1][0], steps, constraints, job)
    return list(states[:j]) + tail, failed


def toggle_step(states, j, constraints=(), job=None):
    """Wyłącza / włącza krok j (stan go pomija) i przelicza resztę."""
    info = dict(states[j][1])
    if info.get('off'):
        info.pop('off')
    else:
        info['off'] = True
    steps = [(states[j - 1][0], states[j][0], info, states[j][1]), *_steps(states, range(j + 1, len(states)))]
    tail, failed = rebuild(states[j - 1][0], steps, constraints, job)
    return list(states[:j]) + tail, failed


def cancel_ply_wall(states,body_id,constraints=(),job=None):
    """Remove just one wall insertion and replay later corner construction."""
    import copy
    for index in range(len(states)-1,0,-1):
        original=states[index][1];op=original.get('op') or {}
        if op.get('type')!='ply_wall' or body_id not in op.get('out',[]):continue
        outputs=list(op['out']);position=outputs.index(body_id)
        if len(outputs)==1:
            result,failed=delete_step(states,index,constraints,job)
        else:
            recipe=copy.deepcopy(op);base=_body(states[index-1][0],op['base'])
            indices=edge_indices(base.shape,op['edges']);order=sorted(indices,key=lambda i:-base.shape.Edges()[i].Length())
            removed=order[position]
            recipe['edges']=[ref for ref,i in zip(op['edges'],indices) if i!=removed]
            recipe['out']=[v for v in outputs if v!=body_id]
            info=dict(original,op=recipe)
            steps=[(states[index-1][0],states[index][0],info,original),*_steps(states,range(index+1,len(states)))]
            tail,failed=rebuild(states[index-1][0],steps,constraints,job)
            result=list(states[:index])+tail
        if failed:raise kernel.CadError('Od tej ścianki zależą późniejsze operacje. Najpierw cofnij zależne kroki; model pozostał bez zmian.')
        return result,failed
    raise kernel.CadError('Nie znaleziono wstawienia tej ścianki w bieżącej historii.')


def related_steps(states, ids):
    """Kroki osi czasu, które dotyczą WYŁĄCZNIE usuwanych obiektów `ids` (utworzyły je albo zmieniły - przesunięcie, zaokrąglenie, kolor...
    i niczego innego nie ruszają). Kroki wspólne z innymi obiektami (np. suma z innym obiektem) zostają."""
    ids = set(ids)
    out = []
    for j in range(1, len(states)):
        before = {b.id: b for b in states[j - 1][0]}
        after = {b.id: b for b in states[j][0]}
        changed = {i for i, b in after.items() if before.get(i) is not b}
        gone = set(before) - set(after)
        if (changed or gone) and changed | gone <= ids and not (gone and not changed and not (gone <= ids)):
            out.append(j)
    return out


def bake_dependents(states, remove, ids):
    """Kroki, które NIE są usuwane, ale czytają usuwane obiekty `ids` (np. wyciągnięcie ze szkicu, który ma zniknąć): tracą przepis
    i zostają jako zwykła zmiana „przenieś wynik”, więc to, co powstało ze szkicu (bryła), zostaje po usunięciu szkicu z historii."""
    remove, ids = set(remove), set(ids)
    out = list(states)
    for j in range(1, len(states)):
        if j in remove:
            continue
        op = states[j][1].get('op')
        if not op or op.get('type') not in RUNNERS:
            continue
        try:
            read = reads(op, states[j - 1][0])
        except Exception:
            read = None
        if read and read & ids:
            out[j] = (states[j][0], {k: v for k, v in states[j][1].items() if k != 'op'})
    return out


def purge_steps(states, remove, constraints=(), job=None):
    """Wycina kroki `remove` z osi czasu i przelicza następne (niezależne kroki są przenoszone bez ponownych obliczeń)."""
    remove = set(remove)
    first = min(remove)
    steps = _steps(states, [j for j in range(first + 1, len(states)) if j not in remove])
    tail, failed = rebuild(states[first - 1][0], steps, constraints, job)
    return list(states[:first]) + tail, failed


def delete_step(states, j, constraints=(), job=None):
    """Usuwa krok j z osi czasu i przelicza następne."""
    tail, failed = rebuild(states[j - 1][0], _steps(states, range(j + 1, len(states))), constraints, job)
    return list(states[:j]) + tail, failed


def move_step(states, j, constraints=(), job=None):
    """Zamienia miejscami kroki j i j+1 (krok j przesuwa się później) i przelicza od j."""
    steps = [(states[j][0], states[j + 1][0], states[j + 1][1]), (states[j - 1][0], states[j][0], states[j][1]),
             *_steps(states, range(j + 2, len(states)))]
    tail, failed = rebuild(states[j - 1][0], steps, constraints, job)
    return list(states[:j]) + tail, failed



_MOD_CACHE = {}          # w procesie roboczym: bryła i wycięty fragment ostatnio podglądanego zaokrąglenia


def mod_preview(shape, ids, points, size, kind, margin, cache=None):
    """Dokładny podgląd zaokrąglenia / fazy: tylko nowo powstała powierzchnia (siatka). Duża bryła -> fragment wokół
    całego zakresu operacji (zaznaczone krawędzie + krawędzie styczne dołączane przez OpenCascade - podgląd pokazuje
    dokładnie to, co zrobi Zastosuj). Wynik na całej bryle zostaje w pamięci procesu (mod_final_job go oddaje)."""
    local_ids = ids
    full = True
    scope = set(ids or ())
    if points is None and ids:
        scope = kernel.blend_scope(shape, ids, kind)[0] or set(ids)
    try:
        if len(shape.Faces()) > 10:
            key = (None if ids is None else frozenset(scope), kind,
                   None if points is None else tuple(tuple(np.round(q, 3)) for q in points), round(margin, 3))
            hit = cache.get('piece') if cache is not None else None
            if hit and hit[0] == key:
                piece, mapped = hit[1], hit[2]
            else:
                piece = kernel.local_piece(shape, sorted(scope) if points is None else None, points, margin)
                mapped = None if (piece is None or points is not None) else kernel.map_edges(shape, piece, sorted(ids))
                if cache is not None:
                    cache['piece'] = (key, piece, mapped)
            if piece is not None and (points is not None or mapped is not None):
                shape, local_ids, full = piece, (None if points is not None else set(mapped)), False
    except Exception:
        local_ids = ids
    if points is not None:
        result = kernel.blend_vertices(shape, points, size, kind)
        made = kernel.new_faces(shape, result)
    else:
        try:
            result, made, _scope = kernel.blend_full(shape, local_ids, size, kind)
        except kernel.CadError:
            if kind == 'fillet':
                raise
            result = kernel.blend(shape, local_ids, size, kind)       # faza klinem (krawędź kończy się na zaokrągleniach)
            made = kernel.new_faces(shape, result)
        if full and cache is not None:
            cache['final'] = ((frozenset(ids), float(size), kind), result)
    mesh = kernel.display_mesh(kernel.compound(made), .3) if made else kernel.display_mesh(result, .3)
    if cache is not None:
        cache['scope'] = sorted(scope)
    return mesh


def mod_preview_scoped(shape, ids, points, size, kind, margin, cache=None):
    """(siatka podglądu, pełny zakres krawędzi) - zakres z OpenCascade (krawędzie styczne dołączone automatycznie)."""
    cache = {} if cache is None else cache
    mesh = mod_preview(shape, ids, points, size, kind, margin, cache)
    return mesh, cache.get('scope', sorted(ids or ()))


def mod_preview_job(token, shape, ids, points, size, kind, margin):
    """W procesie roboczym. Bryłę wysyła się tylko raz (token); kolejne wartości przy przeciąganiu idą bez niej."""
    if shape is None:
        if _MOD_CACHE.get('token') != token:
            raise LookupError('brak bryły w pamięci procesu')
        shape = _MOD_CACHE['shape']
    elif _MOD_CACHE.get('token') != token:
        _MOD_CACHE.clear()
        _MOD_CACHE.update(token=token, shape=shape)
    return mod_preview_scoped(shape, ids, points, size, kind, margin, _MOD_CACHE)


def mod_final_job(token, ids, size, kind):
    """W procesie roboczym (tym samym co podgląd): wynik zaokrąglenia / fazy całej bryły + siatka. Gdy podgląd policzył
    już dokładnie ten wynik na całej bryle - bez liczenia drugi raz. Brak bryły w pamięci -> LookupError."""
    if _MOD_CACHE.get('token') != token:
        raise LookupError('brak bryły w pamięci procesu')
    shape = _MOD_CACHE['shape']
    key = (frozenset(ids), float(size), kind)
    hit = _MOD_CACHE.get('final')
    result = hit[1] if hit and hit[0] == key else kernel.blend(shape, set(ids), size, kind)
    _MOD_CACHE['final'] = (key, result)
    return result, kernel.display_mesh(result, coarse=kernel.heavy(result))


# ---------- podglądy liczone w procesach roboczych (okno nie czeka na OpenCascade) ----------
def background(function, *args):
    """Zadanie podglądu w procesie roboczym; gdy procesów nie ma albo czegoś nie da się przesłać - tutaj (w wątku)."""
    from . import workers
    try:
        return workers.call_any(function, *args)
    except workers.Unavailable:
        return function(*args)


def light(bodies):
    """Bryły bez siatek - do przesłania do procesu (siatki są tam niepotrzebne, a ważą najwięcej)."""
    return [replace(b, mesh=None) for b in bodies]


def preview_meshes(makers, tol):
    """Siatki brył-narzędzi (wyciągnięcie, obrót, przeciągnięcie...): `makers` to funkcje z argumentami (functools.partial)."""
    from .linearpreview import preview
    out=[]
    for make in makers:
        mesh=preview(make,tol)
        out.append(mesh if mesh is not None else kernel.display_mesh(make(),tol))
    return out


def mesh_of(function, args, tol):
    return kernel.display_mesh(function(*args), tol)


def split_preview(bodies, recipe, tol):
    parts = split_shapes(bodies, recipe)
    keep = recipe['keep']
    extra = []
    joint = _joint_spec(recipe) if keep == 'both' else None
    if joint is not None:
        from . import joints
        n = np.array(recipe['normal'], float)
        n = n / np.linalg.norm(n)
        parts, dowels, _ = joints.apply(parts, n, np.array(recipe['origin'], float) + n * float(recipe.get('offset', 0.0)), joint)
        extra = [(kernel.display_mesh(d, tol), 2, True) for d in dowels]
    meshes = [(kernel.display_mesh(shape, tol), side, keep == 'both' or str(side) == keep) for shape, side in parts] + extra
    cut = None
    if recipe['method'] in ('plane', 'face'):
        body = next(b for b in bodies if b.id == recipe['id'])
        n = np.array(recipe['normal'], float)
        n = n / np.linalg.norm(n)
        cut = kernel.display_mesh(kernel.cut_plane_face(body.shape, n, np.array(recipe['origin'], float) + n * recipe['offset'], 1.15))
    return meshes, cut


def recipe_body_mesh(bodies, recipe, tol):
    with kernel.deferred_mesh():
        moved = next(b for b in run_recipe(bodies, recipe) if b.id == recipe['id'])
    return kernel.display_mesh(moved.shape, tol)


def history_preview(bodies, recipe, values, tol):
    with kernel.deferred_mesh():       # potrzebne same kształty: podgląd ma własną, rzadszą siatkę
        result = run_recipe(bodies, recipe, values)
    return [kernel.display_mesh(b.shape, tol) for b in result if b.kind == 'solid' and b.visible]


def sweep_profile(src, path):
    return kernel.sweep_face(profile_outer(src), path)


def face_indices(shape, faces):
    """Numery ścian bryły - ściany przesłane osobno do procesu tracą powiązanie z bryłą, numery nie."""
    own = shape.Faces()
    out = []
    for face in faces:
        index = next((i for i, f in enumerate(own) if f.wrapped.IsSame(face.wrapped)), None)
        if index is None:
            raise kernel.CadError('Wybrana ściana nie należy już do bryły.')
        out.append(index)
    return out


def shell_indexed(shape, indices, thickness, inward):
    faces = shape.Faces()
    return kernel.shell_solid(shape, [faces[i] for i in indices], thickness, inward)
