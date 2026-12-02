"""SIEĆ (zakładka Edycja): ścianki prostopadłe do szkicu z linii - dochodzą do bryły i wypełniają prześwit (żeberka, przegrody).

Mixin okna Studio: panel (profil, bryła, grubość, strona, zakres, odwrócenie, wydłużanie krzywych), wybór kliknięciem
(Ctrl / Shift dokłada kolejne linie - siatka; ponowny klik zdejmuje), podgląd na żywo i krok historii 'web' (history.run_web).
Geometria: rccad/web.py."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox

from . import history as hist
from . import kernel
from . import shell_ui as ui
from . import web

PREVIEW_COLOR = (.94, .6, .13, .9)


class WebTools:
    def _build_web_panel(self):
        from .studio import _label, _spin
        self.web_panel, lay = self._panel(312, 'Sieć', 'x_web', 'Ścianki prostopadłe do szkicu z linii', plain=True, scroll=True)
        help_ = _label('Ścianki prostopadłe do szkicu z linii: dochodzą do bryły i wypełniają prześwit.', 'help')
        help_.setWordWrap(True)
        lay.addWidget(help_)
        self.web_step1 = ui.StepRow(1, 'x_object', 'Profil', plain=True)
        lay.addWidget(self.web_step1)
        self.web_step2 = ui.StepRow(2, 'x_object', 'Bryła', plain=True)
        lay.addWidget(self.web_step2)
        tip = _label('Kliknij linię szkicu sieci; Ctrl albo Shift dokłada kolejne linie (siatka).', 'help')
        tip.setWordWrap(True)
        lay.addWidget(tip)
        self.web_thick = _spin(3.0, .01, 1000.0, 2, .5)
        self.web_thick.setSuffix(' mm')
        self.web_thick.setToolTip('Grubość ścianki sieci.')
        self._field(lay, 'Grubość', self.web_thick)
        self.web_side = QComboBox()
        for text, key in web.SIDES:
            self.web_side.addItem(text, key)
        self.web_side.setToolTip('Symetrycznie - ścianka po obu stronach linii; Jedna / Druga strona - grubość tylko po jednej stronie linii.')
        self._field(lay, 'Strona', self.web_side)
        self.web_extent = QComboBox()
        for text, key in web.EXTENTS:
            self.web_extent.addItem(text, key)
        self.web_extent.setToolTip('Do następnej ściany - ścianka idzie od szkicu w głąb aż do pierwszej ściany bryły; Przez całość - przez całą pustą przestrzeń; '
                                   'Na głębokość - o zadaną głębokość od szkicu.')
        self._field(lay, 'Zakres', self.web_extent)
        self.web_depth = _spin(10.0, .01, 10000.0, 2, 1)
        self.web_depth.setSuffix(' mm')
        self.web_depth_label = _label('Głębokość')
        lay.addWidget(self.web_depth_label)
        lay.addWidget(self.web_depth)
        self.web_reverse = QCheckBox('Odwróć kierunek')
        self.web_reverse.setToolTip('Sieć idzie od płaszczyzny szkicu w głąb, w stronę bryły; to pole odwraca kierunek.')
        lay.addWidget(self.web_reverse)
        self.web_extend = QCheckBox('Wydłuż krzywe do bryły')
        self.web_extend.setChecked(True)
        self.web_extend.setToolTip('Końce linii dochodzą do bryły, a ścianka wypełnia tylko prześwit i nie wchodzi w materiał.')
        lay.addWidget(self.web_extend)
        info = _label('Sieć idzie od płaszczyzny szkicu w głąb, prostopadle do niej. Końce krzywych dochodzą do bryły, a ścianka wypełnia tylko prześwit '
                      'i nie wchodzi w materiał.\n\nKlik w krzywą dokłada ją z całym łańcuchem, ponowny klik ją zdejmuje.', 'help')
        info.setWordWrap(True)
        lay.addWidget(info)
        self.web_status = _label('', 'status')
        self.web_status.setWordWrap(True)
        lay.addWidget(self.web_status)
        self.web_apply, _ = self._buttons(self.web_panel.footer, 'Zastosuj', 'Zamknij', self.apply_web, lambda: self.set_mode(None))
        self.web_sketches, self.web_body = [], None
        self._web_timer = QTimer(self)
        self._web_timer.setSingleShot(True)
        self._web_timer.setInterval(120)
        self._web_timer.timeout.connect(self._web_preview)
        for w in (self.web_thick, self.web_depth):
            w.valueChanged.connect(lambda *_: self._web_changed())
        for w in (self.web_side, self.web_extent):
            w.currentIndexChanged.connect(lambda *_: self._web_changed())
        for w in (self.web_reverse, self.web_extend):
            w.toggled.connect(lambda *_: self._web_changed())

    # ------------------------------------------------------------------ wejście / wybór
    def _web_enter(self):
        self.web_panel.show()
        self.view.setCursor(Qt.PointingHandCursor)
        self.web_sketches, self.web_body = [], None
        for i in self.selected:
            b = self.document.get(i)
            if b is not None and b.kind == 'sketch' and i not in self.web_sketches:
                self.web_sketches.append(i)
            elif b is not None and b.kind == 'solid' and self.web_body is None:
                self.web_body = i
        self._web_auto_body()
        self._web_sync()
        self.hint('Sieć: kliknij linię szkicu (Ctrl / Shift dokłada kolejne), potem bryłę. Enter zatwierdza, Esc zamyka.')

    def _web_leave(self):
        self._web_timer.stop()
        self.override = {}
        self.view.set_preview_mesh(None)

    def _web_auto_body(self):
        if self.web_body is None or self.document.get(self.web_body) is None:
            solids = [b for b in self.document.bodies if b.kind == 'solid']
            self.web_body = solids[0].id if len(solids) == 1 else None

    def pick_web(self, x, y, shift=False):
        multi = bool(shift or QApplication.keyboardModifiers() & (Qt.ControlModifier | Qt.ShiftModifier))
        hit = self.view.nearest_edge(x, y, kinds=('sketch',))
        if hit is not None and self.document.get(hit[0]) is not None:
            sid = hit[0]
            if sid in self.web_sketches:
                self.web_sketches.remove(sid)
            elif multi:
                self.web_sketches.append(sid)
            else:
                self.web_sketches = [sid]
            self._web_auto_body()
            self._web_sync()
            return
        bid = self.view.pick_body(x, y)
        body = self.document.get(bid) if bid else None
        if body is None or body.kind != 'solid':
            self.toast('Kliknij linię szkicu sieci albo bryłę.')
            return
        self.web_body = body.id
        self._web_sync()

    def web_hover(self, x, y):
        if self._hover_sketch(x, y) is not None:          # linia szkicu pod kursorem: podświetla się szkic, który kliknięcie wybierze
            return
        self._hover_shell_solid(x, y)

    def _web_sync(self):
        n = len(self.web_sketches)
        self.web_step1.set_state('done' if n else 'active', f'Linie szkicu: {n}' if n else 'Kliknij linię szkicu')
        body = self.document.get(self.web_body) if self.web_body else None
        self.web_step2.set_state('done' if body else ('active' if n else 'pending'), body.name if body else 'Kliknij bryłę')
        self.selected = [*self.web_sketches, *([self.web_body] if body else [])]
        self.refresh()
        self._web_changed()

    def _web_changed(self):
        ext = self.web_extent.currentData()
        self.web_depth.setVisible(ext == 'depth')
        self.web_depth_label.setVisible(ext == 'depth')
        self._web_timer.start()

    # ------------------------------------------------------------------ przepis / podgląd
    def web_recipe(self):
        body = self.document.get(self.web_body) if self.web_body else None
        sketches = [i for i in self.web_sketches if self.document.get(i) is not None]
        if body is None or not sketches:
            return None
        return dict(type='web', body=body.id, sketches=sketches, thickness=float(self.web_thick.value()), side=self.web_side.currentData(),
                    extent=self.web_extent.currentData(), depth=float(self.web_depth.value()), reverse=self.web_reverse.isChecked(),
                    extend=self.web_extend.isChecked())

    def _web_args(self, recipe):
        body = self.document.get(recipe['body'])
        sketches = [(sk.shape, sk.plane) for sk in (self.document.get(i) for i in recipe['sketches'])]
        return body, (body.shape, sketches, recipe['thickness'], recipe['side'], recipe['extent'], recipe['depth'], recipe['reverse'], recipe['extend'])

    def _web_preview(self):
        if self.mode != 'web':
            return
        recipe = self.web_recipe()
        if recipe is None:
            self.override = {}
            self.refresh()
            self.web_status.setText('')
            return
        body, args = self._web_args(recipe)
        sig = repr((recipe, id(body.shape)))
        self._web_sig = sig

        def compute():
            return hist.offloaded_shape(web.build_web_shape, *args)

        def show(value, error):
            if self.mode != 'web' or getattr(self, '_web_sig', None) != sig:
                return
            if error or value is None:
                self.override = {}
                self.refresh()
                self.web_status.setText(str(error) if error else '')
                return
            shape, mesh = value
            self.override = {body.id: replace(body, shape=shape, mesh=mesh if mesh is not None else kernel.display_mesh(shape))}
            self.refresh()
            gained = kernel_volume(shape) - kernel_volume(body.shape)
            self.web_status.setText(f'Dodana objętość sieci: {gained:.1f} mm³. Zastosuj / Enter zapisuje.')

        self.run_preview('web', compute, show)

    def apply_web(self):
        if self.busy or self.mode != 'web':
            return
        recipe = self.web_recipe()
        if recipe is None:
            self.toast('Kliknij linię szkicu sieci i bryłę.')
            return
        self._web_timer.stop()
        existing = list(self.document.bodies)

        def build():
            return list(hist.run_web(existing, recipe))

        def apply(bodies):
            self.document.pending_op = recipe
            self.document.pending_label = 'Sieć'
            self.document.pending_icon = 'web'
            self.document.commit(bodies)
            self.selected = [recipe['body']]

        self.run_operation('Sieć', build, apply, after=lambda: self.set_mode(None))


def kernel_volume(shape):
    try:
        return float(shape.Volume())
    except Exception:
        return 0.0
