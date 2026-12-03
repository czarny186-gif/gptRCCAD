"""PŁASZCZYZNA ODSUNIĘTA (zakładka Szkic): nowa płaszczyzna odniesienia równoległa do wskazanej płaszczyzny (XY / XZ / YZ), płaskiej ściany bryły
albo innej płaszczyzny odniesienia, odsunięta o zadaną odległość (ujemna - w drugą stronę). Powstaje obiekt rodzaju 'plane' (lista Obiekty →
Płaszczyzny): półprzezroczysty kwadrat, który można ukryć, usunąć, zaznaczyć i wybrać do szkicu oraz kolejnego odsunięcia.

Mixin okna Studio: panel, wybór kliknięciem (podświetlanie pod kursorem), podgląd na żywo i krok historii 'offplane' (history.run_offplane)."""
from __future__ import annotations

import uuid

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QPushButton

from . import history as hist
from . import kernel
from . import shell_ui as ui

PREVIEW = dict(color=(1, .6, .15, .35), line_color=(.95, .42, .02, 1), width=3.0)
DEFAULT_SIZE = 100.0


class OffsetPlaneTools:
    def _build_offplane_panel(self):
        from .studio import _label, _spin
        self.opl_panel, lay = self._panel(300, 'Płaszczyzna odsunięta', 'x_offplane', 'Płaszczyzna → odległość', plain=True, scroll=True)
        info = _label('Nowa płaszczyzna odniesienia równoległa do wskazanej płaszczyzny, ściany albo płaszczyzny stycznej do zakrzywionej powierzchni '
                      '(w klikniętym punkcie), odsunięta o zadaną odległość. Odległość i rozmiar ustawisz też strzałkami na polu roboczym. '
                      'Można na niej szkicować i odsuwać kolejne.', 'help')
        info.setWordWrap(True)
        lay.addWidget(info)
        self.opl_step1 = ui.StepRow(1, 'x_area', 'Płaszczyzna, płaska ściana albo płaszczyzna odniesienia', plain=True)
        lay.addWidget(self.opl_step1)
        self.opl_dist = _spin(10.0, -100000.0, 100000.0, 3, 1.0)
        self.opl_dist.setSuffix(' mm')
        self.opl_dist.setToolTip('Odległość od wskazanej płaszczyzny wzdłuż jej normalnej (dla ściany bryły - na zewnątrz). Wartość ujemna odsuwa w drugą stronę.')
        self._field(lay, 'Odległość', self.opl_dist)
        self.opl_flip = QPushButton('⇅ Odwróć kierunek')
        self.opl_flip.setObjectName('chip')
        self.opl_flip.clicked.connect(lambda _=False: self.opl_dist.setValue(-self.opl_dist.value()))
        lay.addWidget(self.opl_flip)
        self.opl_size = _spin(DEFAULT_SIZE, 1.0, 100000.0, 2, 10.0)
        self.opl_size.setSuffix(' mm')
        self.opl_size.setToolTip('Bok wyświetlanego kwadratu płaszczyzny (płaszczyzna jest nieskończona - rozmiar to tylko wygląd i miejsce do klikania).')
        self._field(lay, 'Rozmiar wyświetlania', self.opl_size)
        self.opl_sketch = QCheckBox('Od razu zacznij szkic na tej płaszczyźnie')
        lay.addWidget(self.opl_sketch)
        self.opl_status = _label('', 'status')
        self.opl_status.setWordWrap(True)
        lay.addWidget(self.opl_status)
        self._buttons(self.opl_panel.footer, 'Zastosuj', 'Zamknij', self.apply_offplane, lambda: self.set_mode(None))
        self.opl_src, self.opl_frame, self.opl_label = None, None, ''
        self.opl_dist.valueChanged.connect(lambda *_: self._opl_preview())
        self.opl_size.valueChanged.connect(lambda *_: self._opl_preview())

    # ------------------------------------------------------------------ wejście / wybór
    def _offplane_enter(self):
        self.opl_panel.show()
        self.opl_src, self.opl_frame, self.opl_label = None, None, ''
        self.view.pick_refplanes = True
        self.view.show_planes(True)
        self.view.setCursor(Qt.PointingHandCursor)
        self.opl_step1.set_state('active', 'Kliknij płaszczyznę albo płaską ścianę')
        self.opl_status.setText('')
        self.hint('Płaszczyzna odsunięta: kliknij płaszczyznę, płaską ścianę bryły albo istniejącą płaszczyznę, potem wpisz odległość. Enter zatwierdza, Esc zamyka.')

    def _offplane_leave(self):
        self.view.pick_refplanes = False
        self.view.set_preview_mesh(None)
        self.view.set_hover_mesh(None)
        self.view.set_handles([])
        self._opl_drag = None
        self.view._highlight_plane(None)
        self._hover_one_key = None
        self._hover_key = None
        self.view.show_planes(self._planes_visible)

    def _opl_source_at(self, x, y):
        """(źródło, układ, opis, rozmiar) płaszczyzny pod kursorem albo None; wyjątek CadError dla ściany niepłaskiej."""
        hit = self.view.pick_face(x, y)
        body = self.document.get(hit[0]) if hit else None
        if body is not None and body.kind == 'plane':
            size = float((body.meta or {}).get('refplane', {}).get('size', DEFAULT_SIZE))
            return dict(kind='plane', id=body.id), kernel.frame_of(body.plane), body.name, size
        if body is not None and body.kind == 'solid':
            face, normal = self.view.face_at(body, hit, curved=True)
            bb = face.BoundingBox()
            size = max(10.0, round(max(bb.xlen, bb.ylen, bb.zlen) * 1.2, 1))
            if kernel.is_planar_face(face):
                frame = kernel.face_frame(face.Center().toTuple(), normal)
                what = f'ściana: {body.name}'
            else:
                frame, _ = kernel.tangent_frame(face, hit[2])        # powierzchnia zakrzywiona: płaszczyzna styczna w klikniętym punkcie
                what = f'płaszczyzna styczna: {body.name}'
            return dict(kind='face', frame=[list(map(float, frame.origin)), list(map(float, frame.xdir)), list(map(float, frame.normal))]), frame, what, size
        name = self.view.plane_at(x, y)
        if name is not None:
            return dict(kind='std', name=name), kernel.frame_of(name), f'płaszczyzna {name}', DEFAULT_SIZE
        return None

    def pick_offplane(self, x, y, shift=False):
        try:
            found = self._opl_source_at(x, y)
        except kernel.CadError as exc:
            self.toast(str(exc), 6000)
            return
        if found is None:
            self.toast('Kliknij płaszczyznę, płaską ścianę bryły albo istniejącą płaszczyznę odniesienia.')
            return
        self.opl_src, self.opl_frame, self.opl_label, size = found
        self._opl_drag = None
        self.opl_size.blockSignals(True)
        self.opl_size.setValue(size)
        self.opl_size.blockSignals(False)
        self.opl_step1.set_state('done', self.opl_label)
        self._opl_preview()

    def offplane_hover(self, x, y):
        hit = self.view.pick_face(x, y)
        body = self.document.get(hit[0]) if hit else None
        self.view._highlight_plane(None)
        if body is not None and body.kind == 'plane':
            key = ('plane', body.id)
            if key != getattr(self, '_hover_one_key', None):
                self._hover_one_key = key
                self.view.set_hover_mesh(body.mesh, color=(1, .6, .15, .5), line_color=(.95, .42, .02, 1), width=3.0)
            return
        if body is not None and body.kind == 'solid':
            self._hover_one_face(x, y)
            return
        self.view.set_hover_mesh(None)
        self._hover_one_key = None
        self.view._highlight_plane(self.view.plane_at(x, y))

    # ------------------------------------------------------------------ przepis / podgląd
    def offplane_recipe(self):
        if self.opl_src is None or self.opl_frame is None:
            return None
        d = float(self.opl_dist.value())
        if abs(d) < 1e-9:
            return None
        names = {b.name for b in self.document.bodies}
        n = 1
        while f'Płaszczyzna odsunięta {n}' in names:
            n += 1
        return dict(type='offplane', source=self.opl_src, distance=d, size=float(self.opl_size.value()), name=f'Płaszczyzna odsunięta {n}')

    def _opl_preview(self):
        if self.mode != 'offplane':
            return
        recipe = self.offplane_recipe()
        self._opl_place_handles()
        if recipe is None:
            self.view.set_preview_mesh(None)
            self.opl_status.setText('Wskaż płaszczyznę albo ścianę i podaj odległość różną od zera.' if self.opl_src is None else 'Odległość musi być różna od zera.')
            return
        body = hist.offplane_body(self.opl_frame, recipe['distance'], recipe['size'], recipe['name'], 'preview')
        self.view.set_preview_mesh(body.mesh, **PREVIEW)
        self.opl_status.setText(f'Nowa płaszczyzna: {abs(recipe["distance"]):g} mm od: {self.opl_label}. Zastosuj / Enter zapisuje.')

    def apply_offplane(self):
        if self.busy or self.mode != 'offplane':
            return
        recipe = self.offplane_recipe()
        if recipe is None:
            self.toast('Wskaż płaszczyznę albo płaską ścianę i podaj odległość różną od zera.')
            return
        recipe['out'] = uuid.uuid4().hex
        existing = list(self.document.bodies)
        start_sketch = self.opl_sketch.isChecked()

        def build():
            return list(hist.run_offplane(existing, recipe))

        def apply(bodies):
            self.document.pending_op = recipe
            self.document.pending_label = recipe['name']
            self.document.pending_icon = 'offplane'
            self.document.commit(bodies)
            self.selected = [recipe['out']]

        def after():
            self.set_mode(None)
            if start_sketch:
                made = self.document.get(recipe['out'])
                if made is not None:
                    self.enter_sketch(made.plane)

        self.run_operation('Płaszczyzna odsunięta', build, apply, after=after)

    # ------------------------------------------------------------------ strzałki na polu roboczym
    def _opl_place_handles(self):
        """Strzałki: odległość (wzdłuż normalnej od środka nowej płaszczyzny) i rozmiar (na prawej krawędzi kwadratu)."""
        if self.opl_frame is None or getattr(self, '_opl_drag', None) is not None:
            return
        f = self.opl_frame
        n = np.asarray(f.normal, float)
        n = n / np.linalg.norm(n)
        x = np.asarray(f.xdir, float)
        d = float(self.opl_dist.value())
        size = float(self.opl_size.value())
        centre = np.asarray(f.origin, float) + n * d
        length = max(12.0, size * .25)
        edge = centre + x * size / 2
        self.view.set_handles([
            dict(id='opl:dist', start=centre, tip=centre + n * length, dir=n, label='Odległość', min_px=44, color=(.94, .6, .13, 1)),
            dict(id='opl:size', start=edge, tip=edge + x * length * .8, dir=x, label='Rozmiar', min_px=36, color=(.18, .65, .43, 1))])

    def opl_handle_dragged(self, hid, delta):
        drag = getattr(self, '_opl_drag', None)
        if drag is None or drag['id'] != hid:
            drag = self._opl_drag = dict(id=hid, dist=float(self.opl_dist.value()), size=float(self.opl_size.value()))
        if hid == 'opl:dist':
            self.opl_dist.setValue(round(drag['dist'] + float(delta), 2))
        elif hid == 'opl:size':
            self.opl_size.setValue(max(1.0, round(drag['size'] + 2 * float(delta), 1)))

    def opl_handle_released(self, hid):
        self._opl_drag = None
        self._opl_place_handles()
