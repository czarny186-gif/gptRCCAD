"""ZWÓJ (zakładka Bryła): spirala (sprężyna, gwint śrubowy) albo rowkowanie (pierścienie, nie spiralne) z profilu o wybranym kształcie.

Mixin okna Studio: panel z suwakiem (typ, średnica, obroty, skok, kierunek obrotu, kształt, położenie, wielkość, operacja), wybór bryły
i położenia kliknięciem (płaszczyzna, płaska ściana - zwój leży na niej na płasko, ściana walcowa - oś zwoju = oś walca), podświetlanie
pod kursorem, podgląd na żywo i krok historii 'coil' (history.run_coil). Geometria: rccad/coil.py."""
from __future__ import annotations

import uuid
from dataclasses import replace

import numpy as np
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QPushButton

from . import coil
from . import history as hist
from . import kernel
from . import shell_ui as ui


class CoilTools:
    def _build_coil_panel(self):
        from .studio import _label, _spin
        self.coil_panel, lay = self._panel(320, 'Zwój', 'x_coil', 'Spirala albo rowkowanie na bryle', plain=True, scroll=True)
        info = _label('Spirala (sprężyna, gwint śrubowy) albo rowkowanie (pierścienie, nie spiralne). Zwój leży na płasko na płaszczyźnie '
                      'albo ścianie bryły; na ścianie walcowej jego oś pokrywa się z osią walca.', 'help')
        info.setWordWrap(True)
        lay.addWidget(info)
        self.coil_step1 = ui.StepRow(1, 'x_object', 'Bryła', plain=True)
        self.coil_step2 = ui.StepRow(2, 'x_area', 'Położenie (płaszczyzna lub ściana)', plain=True)
        lay.addWidget(self.coil_step1)
        lay.addWidget(self.coil_step2)
        self.coil_change_body = QPushButton('Zmień bryłę')
        self.coil_change_body.setObjectName('chip')
        self.coil_change_body.clicked.connect(lambda _=False: self._coil_reset_body())
        lay.addWidget(self.coil_change_body)

        self.coil_kind = QComboBox()
        for text, key in coil.KINDS:
            self.coil_kind.addItem(text, key)
        self.coil_kind.setToolTip('Spirala - jeden ciągły zwój po helisie. Rowkowanie - osobne pierścienie w równych odstępach (bez skoku spiralnego).')
        self._field(lay, 'Rodzaj', self.coil_kind)
        self.coil_op = ui.Segmented([('Nowa', 'new', 'new'), ('Połącz', 'join', 'join'), ('Wytnij', 'cut', 'cut'), ('Wspólna', 'intersect', 'intersect')], 32)
        self.coil_op.setCurrentIndex(1)
        self._field(lay, 'Operacja', self.coil_op)
        self.coil_dir = QComboBox()
        for text, key in coil.DIRS:
            self.coil_dir.addItem(text, key)
        self.coil_dir.setToolTip('Jak w wyciągnięciu: Jedna strona - zwój idzie od położenia w jedną stronę; Symetrycznie - po połowie na obie strony; '
                                 'Dwie strony - osobna liczba obrotów w każdą stronę.')
        self._field(lay, 'Typ', self.coil_dir)
        self.coil_diameter = _spin(20.0, .01, 100000.0, 3, 1.0)
        self.coil_diameter.setSuffix(' mm')
        self.coil_diameter.setToolTip('Średnica osi zwoju (środka przekroju). Na ścianie walcowej ustawia się sama na średnicę walca.')
        self._field(lay, 'Średnica', self.coil_diameter)
        self.coil_turns_label = _label('Obroty')
        self.coil_turns = _spin(5.0, .05, coil.MAX_TURNS, 2, 1.0)
        lay.addWidget(self.coil_turns_label)
        lay.addWidget(self.coil_turns)
        self.coil_turns2_label = _label('Obroty w drugą stronę')
        self.coil_turns2 = _spin(2.0, .0, coil.MAX_TURNS, 2, 1.0)
        lay.addWidget(self.coil_turns2_label)
        lay.addWidget(self.coil_turns2)
        self.coil_pitch_label = _label('Skok')
        self.coil_pitch = _spin(4.0, .01, 100000.0, 3, .5)
        self.coil_pitch.setSuffix(' mm')
        lay.addWidget(self.coil_pitch_label)
        lay.addWidget(self.coil_pitch)
        self.coil_hand_label = _label('Kierunek obrotu')
        self.coil_hand = QComboBox()
        for text, key in coil.HANDS:
            self.coil_hand.addItem(text, key)
        lay.addWidget(self.coil_hand_label)
        lay.addWidget(self.coil_hand)
        self.coil_shape = QComboBox()
        for text, key in coil.SHAPES:
            self.coil_shape.addItem(text, key)
        self._field(lay, 'Kształt przekroju', self.coil_shape)
        self.coil_size_label = _label('Wielkość')
        self.coil_size = _spin(2.0, .01, 100000.0, 3, .5)
        self.coil_size.setSuffix(' mm')
        lay.addWidget(self.coil_size_label)
        lay.addWidget(self.coil_size)
        self.coil_size2_label = _label('Wysokość przekroju')
        self.coil_size2 = _spin(2.0, .01, 100000.0, 3, .5)
        self.coil_size2.setSuffix(' mm')
        lay.addWidget(self.coil_size2_label)
        lay.addWidget(self.coil_size2)
        lay.addWidget(_label('Położenie'))
        self.coil_u = _spin(0.0, -1e6, 1e6, 3, 1.0)
        self.coil_v = _spin(0.0, -1e6, 1e6, 3, 1.0)
        self.coil_w = _spin(0.0, -1e6, 1e6, 3, 1.0)
        self.coil_angle = _spin(0.0, -360, 360, 1, 15.0)
        for text, spin, suffix in (('Przesunięcie poziomo', self.coil_u, ' mm'), ('Przesunięcie pionowo', self.coil_v, ' mm'),
                                   ('Przesunięcie wzdłuż osi', self.coil_w, ' mm'), ('Obrót początku', self.coil_angle, '°')):
            spin.setSuffix(suffix)
            self._field(lay, text, spin)
        self.coil_reverse = QCheckBox('Odwróć kierunek osi')
        self.coil_reverse.setToolTip('Zwój idzie od położenia w stronę normalnej ściany (na zewnątrz bryły). Odwrócenie wprowadza go w głąb bryły - '
                                     'przy operacji Wytnij ustawia się samo dla płaskiej ściany.')
        lay.addWidget(self.coil_reverse)
        self.coil_status = _label('', 'status')
        self.coil_status.setWordWrap(True)
        lay.addWidget(self.coil_status)
        self.coil_apply, _ = self._buttons(self.coil_panel.footer, 'Zastosuj', 'Zamknij', self.apply_coil, lambda: self.set_mode(None))

        self.coil_body, self.coil_frame, self.coil_src = None, None, None
        self._coil_rev_manual = False
        self._coil_timer = QTimer(self)
        self._coil_timer.setSingleShot(True)
        self._coil_timer.setInterval(150)
        self._coil_timer.timeout.connect(self._coil_preview)
        for name, w in (('diameter', self.coil_diameter), ('turns', self.coil_turns), ('turns2', self.coil_turns2), ('pitch', self.coil_pitch),
                        ('size', self.coil_size), ('size2', self.coil_size2), ('u', self.coil_u), ('v', self.coil_v), ('w', self.coil_w),
                        ('angle', self.coil_angle)):
            w.valueChanged.connect(lambda *_, n=name: self._coil_changed(field=n))
        for w in (self.coil_kind, self.coil_dir, self.coil_shape):
            w.currentIndexChanged.connect(lambda *_: self._coil_changed())
        self.coil_hand.currentIndexChanged.connect(lambda *_: self._coil_changed())
        self.coil_op.currentIndexChanged.connect(lambda *_: self._coil_changed(op=True))
        self.coil_reverse.toggled.connect(lambda *_: (setattr(self, '_coil_rev_manual', True), self._coil_changed()))

    # ------------------------------------------------------------------ wejście / wybór
    def _coil_enter(self):
        self.coil_panel.show()
        self.view.setCursor(Qt.PointingHandCursor)
        self.coil_body, self.coil_frame, self.coil_src = None, None, None
        self._coil_rev_manual = False
        for i in self.selected:
            b = self.document.get(i)
            if b is not None and b.kind == 'solid' and self.coil_body is None:
                self.coil_body = i
        self._coil_auto_body()
        self._coil_sync()
        self.hint('Zwój: kliknij bryłę (a w niej ścianę lub płaszczyznę, na której ma leżeć zwój). Enter zatwierdza, Esc zamyka.')

    def _coil_leave(self):
        self._coil_timer.stop()
        self._coil_done = None
        self.override = {}
        self.view.set_preview_mesh(None)
        self.view.set_hover_mesh(None)
        self.view.set_handles([])
        self._coil_drag = None
        self.view._highlight_plane(None)
        self._hover_one_key = None

    def _coil_auto_body(self):
        if self.coil_body is None or self.document.get(self.coil_body) is None:
            solids = [b for b in self.document.bodies if b.kind == 'solid']
            self.coil_body = solids[0].id if len(solids) == 1 else None

    def _coil_reset_body(self):
        self.coil_body = None
        self._coil_sync()

    def _coil_needs_body(self):
        return self.coil_op.currentData() != 'new'

    def _coil_face_placement(self, body, hit):
        """(układ, źródło, średnica albo None) dla kliknięcia w ścianę bryły: płaska - zwój na płasko; walcowa - oś walca."""
        face, normal = self.view.face_at(body, hit, curved=True)
        if kernel.is_planar_face(face):
            return kernel.face_frame(hit[2], normal), 'face', None
        try:
            cyl = kernel.cylinder_info(face, body.shape)
        except kernel.CadError:
            raise kernel.CadError('Ta ściana nie jest ani płaska, ani walcowa. Wskaż płaską ścianę, walec albo płaszczyznę.')
        axis = np.asarray(cyl['axis'], float)
        axis = axis / np.linalg.norm(axis)
        rel = np.asarray(hit[2], float) - np.asarray(cyl['origin'], float)
        along = float(rel @ axis)
        radial = rel - axis * along
        origin = np.asarray(cyl['origin'], float) + axis * along
        xdir = radial / np.linalg.norm(radial) if np.linalg.norm(radial) > 1e-9 else np.asarray(cyl['xdir'], float)
        frame = kernel.Frame(tuple(round(float(c), 9) for c in origin), tuple(round(float(c), 9) for c in xdir), tuple(round(float(c), 9) for c in axis))
        return frame, 'cylinder', 2 * float(cyl['radius'])

    def pick_coil(self, x, y, shift=False):
        hit = self.view.pick_face(x, y)
        body = self.document.get(hit[0]) if hit else None
        if body is not None and body.kind == 'solid':
            try:
                frame, src, diameter = self._coil_face_placement(body, hit)
            except kernel.CadError as exc:
                self.toast(str(exc), 6000)
                return
            if self.coil_body is None and self._coil_needs_body():
                self.coil_body = body.id
            self.coil_frame, self.coil_src = frame, src
            if diameter is not None:
                self.coil_diameter.blockSignals(True)
                self.coil_diameter.setValue(diameter)
                self.coil_diameter.blockSignals(False)
            self._coil_rev_manual = False
            self._coil_sync()
            return
        name = self.view.plane_at(x, y) if self._planes_visible else None
        if name is not None:
            self.coil_frame, self.coil_src = kernel.frame_of(name), 'plane'
            self._coil_rev_manual = False
            self._coil_sync()
            return
        self.toast('Kliknij bryłę, jej ścianę albo płaszczyznę.')

    def coil_hover(self, x, y):
        hit = self.view.pick_face(x, y)
        body = self.document.get(hit[0]) if hit else None
        over_solid = body is not None and body.kind == 'solid'
        if over_solid and self.coil_body is None and self._coil_needs_body():
            self.view.set_hover_mesh(None)
            self._hover_one_key = None
            self._hover_shell_solid(x, y)          # etap 1: cała bryła pod kursorem na niebiesko
            if self._planes_visible:
                self.view._highlight_plane(None)
            return
        if over_solid:
            self._hover_key = None
            self.view.set_preview_mesh(None) if not self._coil_has_preview() else None
            self._hover_one_face(x, y)             # etap 2: ściana, na której zwój stanie
            if self._planes_visible:
                self.view._highlight_plane(None)
            return
        self.view.set_hover_mesh(None)
        self._hover_one_key = None
        name = self.view.plane_at(x, y) if self._planes_visible else None
        if self._planes_visible:
            self.view._highlight_plane(name)
        self.view.setCursor(Qt.PointingHandCursor)

    def _coil_has_preview(self):
        return bool(self.override) or getattr(self, '_coil_new_preview', False)

    def _coil_sync(self):
        need = self._coil_needs_body()
        body = self.document.get(self.coil_body) if self.coil_body else None
        if not need:
            self.coil_step1.set_state('done', 'Nie potrzeba (nowa bryła)')
        else:
            self.coil_step1.set_state('done' if body else 'active', body.name if body else 'Kliknij bryłę')
        place = {'face': 'Płaska ściana', 'plane': 'Płaszczyzna', 'cylinder': 'Oś walca'}.get(self.coil_src)
        self.coil_step2.set_state('done' if self.coil_frame is not None else ('active' if (body or not need) else 'pending'),
                                  place or 'Kliknij ścianę albo płaszczyznę')
        self.coil_change_body.setVisible(need and body is not None)
        self.selected = [body.id] if body is not None and need else []
        self.refresh()
        self._coil_changed()

    def _coil_clamp(self, field=None):
        """Wartości poza granicami zatrzymują się na najmniejszej / największej dozwolonej (bez błędów): edytowane pole wraca do granicy."""
        fitted = coil.fit(self.coil_params(), (field,) if field else ())
        for name, widget in (('diameter', self.coil_diameter), ('turns', self.coil_turns), ('turns2', self.coil_turns2), ('pitch', self.coil_pitch),
                             ('size', self.coil_size), ('size2', self.coil_size2)):
            if abs(float(widget.value()) - fitted[name]) > 1e-9:
                widget.blockSignals(True)
                widget.setValue(fitted[name])
                widget.blockSignals(False)

    def _coil_changed(self, op=False, field=None):
        self._coil_clamp(field)
        grooves = self.coil_kind.currentData() == 'grooves'
        two = self.coil_dir.currentData() == 'two'
        shape = self.coil_shape.currentData()
        self.coil_turns_label.setText('Liczba rowków' if grooves else 'Obroty')
        self.coil_turns.setDecimals(0 if grooves else 2)
        self.coil_turns2_label.setText('Rowki w drugą stronę' if grooves else 'Obroty w drugą stronę')
        self.coil_turns2.setDecimals(0 if grooves else 2)
        self.coil_pitch_label.setText('Rozstaw rowków' if grooves else 'Skok')
        self.coil_turns2_label.setVisible(two)
        self.coil_turns2.setVisible(two)
        self.coil_hand_label.setVisible(not grooves)
        self.coil_hand.setVisible(not grooves)
        self.coil_size_label.setText('Średnica przekroju' if shape == 'round' else ('Bok przekroju' if shape == 'square' else 'Szerokość przekroju'))
        self.coil_size2_label.setVisible(shape not in ('round', 'square'))
        self.coil_size2.setVisible(shape not in ('round', 'square'))
        if op:
            if not self._coil_rev_manual:
                self.coil_reverse.blockSignals(True)
                self.coil_reverse.setChecked(self.coil_op.currentData() == 'cut' and self.coil_src == 'face')
                self.coil_reverse.blockSignals(False)
            need = self._coil_needs_body()
            if need and self.coil_body is None:
                self._coil_auto_body()
            self._coil_sync_steps_only()
        elif not self._coil_rev_manual and self.coil_src is not None:
            self.coil_reverse.blockSignals(True)
            self.coil_reverse.setChecked(self.coil_op.currentData() == 'cut' and self.coil_src == 'face')
            self.coil_reverse.blockSignals(False)
        self._coil_timer.start()
        self._coil_place_handles()

    def _coil_sync_steps_only(self):
        need = self._coil_needs_body()
        body = self.document.get(self.coil_body) if self.coil_body else None
        if not need:
            self.coil_step1.set_state('done', 'Nie potrzeba (nowa bryła)')
        else:
            self.coil_step1.set_state('done' if body else 'active', body.name if body else 'Kliknij bryłę')
        self.coil_change_body.setVisible(need and body is not None)

    # ------------------------------------------------------------------ przepis / podgląd
    def coil_params(self):
        shape = self.coil_shape.currentData()
        return dict(kind=self.coil_kind.currentData(), dir=self.coil_dir.currentData(), diameter=float(self.coil_diameter.value()),
                    turns=float(self.coil_turns.value()), turns2=float(self.coil_turns2.value()), pitch=float(self.coil_pitch.value()),
                    hand=self.coil_hand.currentData(), shape=shape, size=float(self.coil_size.value()), size2=float(self.coil_size2.value()),
                    u=float(self.coil_u.value()), v=float(self.coil_v.value()), w=float(self.coil_w.value()), angle=float(self.coil_angle.value()),
                    reverse=self.coil_reverse.isChecked())

    def coil_recipe(self):
        op = self.coil_op.currentData()
        body = self.document.get(self.coil_body) if self.coil_body else None
        if self.coil_frame is None or (op != 'new' and body is None):
            return None
        f = self.coil_frame
        return dict(type='coil', op=op, body=body.id if op != 'new' else None, frame=[list(map(float, f.origin)), list(map(float, f.xdir)), list(map(float, f.normal))],
                    params=coil.fit(self.coil_params()))

    def _coil_preview(self):
        if self.mode != 'coil':
            return
        recipe = self.coil_recipe()
        if recipe is None:
            self.override = {}
            self._coil_new_preview = False
            self.view.set_preview_mesh(None)
            self.refresh()
            self.coil_status.setText('Wskaż bryłę i miejsce (płaszczyznę albo ścianę), na którym ma stanąć zwój.' if self.coil_frame is None or self.coil_body is None else '')
            return
        body = self.document.get(recipe['body']) if recipe['body'] else None
        base = body.shape if body is not None else None
        frame = tuple(tuple(v) for v in recipe['frame'])
        sig = repr((recipe, id(base)))
        self._coil_sig = sig

        def compute():
            return hist.offloaded_shape(coil.build_result, base, recipe['op'], frame, recipe['params'])

        def show(value, error):
            if self.mode != 'coil' or getattr(self, '_coil_sig', None) != sig:
                return
            if error or value is None:
                self.coil_status.setText('Dla tych wymiarów nie udało się policzyć zwoju - zostaje ostatni poprawny podgląd. Zmień wymiar.' if error else '')
                return                              # zwój nie znika: zostaje ostatni poprawny podgląd
            shape, mesh = value
            self._coil_done = (sig, shape, mesh)          # zatwierdzenie użyje tego wyniku zamiast liczyć zwój drugi raz
            if body is None:
                self.override = {}
                self._coil_new_preview = True
                self.view.set_preview_mesh(mesh if mesh is not None else kernel.display_mesh(shape), color=(.35, .8, .45, .55), line_color=(.1, .5, .2, 1), width=2)
                self.refresh()
                self.coil_status.setText('Nowa bryła zwoju. Zastosuj / Enter zapisuje.')
                return
            self._coil_new_preview = False
            self.view.set_preview_mesh(None)
            self.override = {body.id: replace(body, shape=shape, mesh=mesh if mesh is not None else kernel.display_mesh(shape))}
            self.refresh()
            self.coil_status.setText(coil.note(base, recipe['op'], shape) or 'Podgląd wyniku. Zastosuj / Enter zapisuje.')

        self.run_preview('coil', compute, show)

    def apply_coil(self):
        if self.busy or self.mode != 'coil':
            return
        recipe = self.coil_recipe()
        if recipe is None:
            self.toast('Wskaż bryłę i położenie zwoju (płaszczyznę albo ścianę).')
            return
        self._coil_timer.stop()
        body = self.document.get(recipe['body']) if recipe['body'] else None
        sig = repr((recipe, id(body.shape if body is not None else None)))
        done = getattr(self, '_coil_done', None)
        ready = (done[1], done[2]) if done is not None and done[0] == sig else None      # ten sam zwój co w podglądzie
        recipe['out'] = uuid.uuid4().hex
        existing = list(self.document.bodies)
        label = 'Rowkowanie' if recipe['params']['kind'] == 'grooves' else 'Zwój'

        def build():
            return list(hist.run_coil(existing, recipe, ready))

        def apply(bodies):
            self.document.pending_op = recipe
            self.document.pending_label = label
            self.document.pending_icon = 'coil'
            self.document.commit(bodies)
            self.selected = [recipe['body'] or recipe['out']]

        self.run_operation(label, build, apply, after=lambda: self.set_mode(None))

    # ------------------------------------------------------------------ strzałki na polu roboczym
    def _coil_place_handles(self):
        """Strzałki ustawiane myszką w czasie rzeczywistym: średnica, obroty (liczba rowków), skok i wielkość przekroju."""
        if getattr(self, '_coil_drag', None) is not None or self.mode != 'coil':
            return
        if self.coil_frame is None:
            self.view.set_handles([])
            return
        p = coil.fit(self.coil_params())
        f = self.coil_frame
        origin, X, Y, Z = coil.local_frame((f.origin, f.xdir, f.normal), p)
        R, size = p['diameter'] / 2, p['size']
        z_low, z_high = coil.z_range(p)
        z0 = z_low
        side = -1.0 if p['hand'] == 'left' and p['kind'] == 'helix' else 1.0
        length = max(8.0, p['diameter'] * .35)
        at = lambda a, b, c: origin + X * a + Y * b + Z * c
        orange, green, blue = (.94, .6, .13, 1), (.18, .65, .43, 1), (.2, .5, .9, 1)
        top = z_high + (size / 2 if p['kind'] == 'grooves' else 0.0)
        handles = [
            dict(id='coil:turns', start=at(0, 0, top), tip=at(0, 0, top + length), dir=Z, label='Liczba rowków' if p['kind'] == 'grooves' else 'Obroty', min_px=40, color=orange),
            dict(id='coil:diam', start=at(-(R + size / 2), 0, z0), tip=at(-(R + size / 2) - length * .8, 0, z0), dir=-X, label='Średnica', min_px=36, color=blue),
            dict(id='coil:size', start=at(R + size / 2, 0, z0), tip=at(R + size / 2 + length * .6, 0, z0), dir=X, label='Wielkość', min_px=30, color=green)]
        if p['kind'] == 'helix':
            handles.append(dict(id='coil:pitch', start=at(0, side * (R + size / 2), z0 + p['pitch'] / 4), tip=at(0, side * (R + size / 2), z0 + p['pitch'] / 4 + length * .7), dir=Z,
                                label='Skok', min_px=34, color=(.6, .35, .85, 1)))
        else:
            handles.append(dict(id='coil:pitch', start=at(0, R + size / 2, z0 + p['pitch']), tip=at(0, R + size / 2, z0 + p['pitch'] + length * .7), dir=Z,
                                label='Rozstaw', min_px=34, color=(.6, .35, .85, 1)))
        self.view.set_handles(handles)

    def coil_handle_dragged(self, hid, delta):
        drag = getattr(self, '_coil_drag', None)
        if drag is None or drag['id'] != hid:
            drag = self._coil_drag = dict(id=hid, p=coil.fit(self.coil_params()))
        p, d = drag['p'], float(delta)
        if hid == 'coil:diam':
            self.coil_diameter.setValue(round(p['diameter'] + 2 * d, 2))
        elif hid == 'coil:size':
            self.coil_size.setValue(round(p['size'] + 2 * d, 2))
        elif hid == 'coil:pitch':
            self.coil_pitch.setValue(round(p['pitch'] + (4 * d if p['kind'] == 'helix' else d), 2))
        elif hid == 'coil:turns':
            gain = 2 if p['dir'] == 'sym' else 1
            if p['kind'] == 'grooves':
                self.coil_turns.setValue(round(p['turns'] + gain * d / max(p['pitch'], 1e-6)))
            else:
                self.coil_turns.setValue(round(p['turns'] + gain * d / max(p['pitch'], 1e-6), 2))

    def coil_handle_released(self, hid):
        self._coil_drag = None
        self._coil_place_handles()
