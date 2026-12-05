"""ŚRUBY I NAKRĘTKI (zakładka Bryła): generator śrub i nakrętek - komplet albo osobno.

Mixin okna Studio - tylko interfejs; geometria jest w rccad/fasteners.py (bez Qt), krok historii 'fastener' w history.run_fastener.
Panel: co zrobić (komplet / śruba / nakrętka), gwint (norma, rozmiar, kierunek), śruba (długość, gwint na całej długości albo na zadanej,
łeb, napęd, fazy), nakrętka (kształt, fazy), luz do druku 3D, prawdziwe zwoje, położenie i oś. Podgląd na żywo, Enter zatwierdza,
Esc zamyka; dwuklik w krok historii otwiera panel z zapisanymi parametrami."""
from __future__ import annotations

import uuid

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QCheckBox, QComboBox

from . import fasteners as fa
from . import history as hist
from . import kernel
from . import shell_ui as ui
from . import threads as th


class FastenerTools:
    def _build_fastener_panel(self):
        from .studio import _label, _spin
        self.fa_panel, lay = self._panel(330, 'Śruby i nakrętki', 'x_fastener', 'Generator: komplet albo osobno, każdy gwint', plain=True, scroll=True)
        info = _label('Śruba i nakrętka powstają razem (nakręcone albo obok siebie) lub osobno. Gwint kosmetyczny jest lekki; '
                      '„Prawdziwe zwoje” buduje zwoje z fazowanymi zakończeniami (wolniej) - do druku 3D i eksportu.', 'help')
        info.setWordWrap(True)
        lay.addWidget(info)
        self.fa_w = {}

        def combo(name, title, items, tip=None):
            w = QComboBox()
            for text, key in items:
                w.addItem(text, key)
            if tip:
                w.setToolTip(tip)
            self._field(lay, title, w)
            self.fa_w[name] = w
            return w

        def spin(name, title, value, lo, hi, dec=2, step=1.0, suffix=' mm', tip=None):
            w = _spin(value, lo, hi, dec, step)
            if suffix:
                w.setSuffix(suffix)
            if tip:
                w.setToolTip(tip)
            lbl = _label(title)
            lay.addWidget(lbl)
            lay.addWidget(w)
            self.fa_w[name] = w
            self.fa_w[name + '_label'] = lbl
            return w

        def check(name, text, tip=None):
            w = QCheckBox(text)
            if tip:
                w.setToolTip(tip)
            lay.addWidget(w)
            self.fa_w[name] = w
            return w

        lay.addWidget(ui.StepRow(1, 'x_fastener', 'Co zrobić', plain=True))
        combo('make', 'Zestaw', fa.MAKES)
        combo('layout', 'Układ kompletu', fa.LAYOUTS, 'Nakręcona - nakrętka stoi na gwincie śruby; obok siebie - obie części stoją na płaszczyźnie (układ do druku).')
        spin('nut_offset', 'Nakrętka od końca śruby', 1.5, 0.0, 10000.0, 2, .5, ' mm', 'Odległość górnej ściany nakrętki od końca śruby.')

        lay.addWidget(ui.StepRow(2, 'x_thread', 'Gwint', plain=True))
        combo('standard', 'Rodzaj gwintu', [(v['title'], k) for k, v in th.STANDARDS.items()], 'Metryczne, calowe (UNC / UNF), rurowe G, trapezowe, okrągłe i butelkowe.')
        self.fa_w['size'] = QComboBox()
        self._field(lay, 'Rozmiar', self.fa_w['size'])
        spin('custom_d', 'Średnica gwintu własnego', 10.0, .5, 500.0, 3, 1.0)
        spin('custom_pitch', 'Skok gwintu własnego', 1.5, .05, 100.0, 3, .25)
        combo('hand', 'Kierunek', [('Prawy', 'right'), ('Lewy', 'left')])

        lay.addWidget(ui.StepRow(3, 'x_fastener', 'Śruba', plain=True))
        spin('length', 'Długość śruby', 40.0, .2, 5000.0, 2, 1.0, ' mm', 'Pod łbem (łeb stożkowy - razem z łbem).')
        combo('thread_mode', 'Gwint', fa.THREAD_MODES)
        spin('thread_len', 'Długość gwintu (od końca)', 20.0, .2, 5000.0, 2, 1.0)
        combo('head', 'Łeb', fa.HEADS)
        combo('drive', 'Napęd / klucz', fa.DRIVES, 'Wgłębienie w łbie: imbus, Torx, krzyżak, płaski, kwadrat, dwa otwory, tri-wing. Łby sześciokątne i kwadratowe są pod klucz płaski.')
        check('head_chamfer', 'Faska łba', 'Fazowanie górnej krawędzi łba.')
        combo('tip_mode', 'Faza końca śruby', fa.TIP_MODES)
        spin('tip', 'Wielkość fazy końca', 1.0, .05, 50.0, 2, .25)
        spin('s_override', 'Rozmiar klucza (0 = wg normy)', 0.0, 0.0, 1000.0, 2, .5)
        spin('k_override', 'Wysokość łba (0 = wg normy)', 0.0, 0.0, 1000.0, 2, .5)

        lay.addWidget(ui.StepRow(4, 'x_fastener', 'Nakrętka', plain=True))
        combo('nut_shape', 'Kształt', fa.NUTS)
        combo('nut_chamfer', 'Faza zewnętrzna', fa.NUT_CHAMFERS, 'Faza 30° na krawędziach nakrętki.')
        check('nut_csink', 'Pogłębienie otworu (faza wejścia gwintu)', 'Stożkowe wejście do gwintu na końcach otworu - ułatwia nakręcanie.')
        spin('m_override', 'Wysokość nakrętki (0 = wg normy)', 0.0, 0.0, 1000.0, 2, .5)

        lay.addWidget(ui.StepRow(5, 'x_thread', 'Druk 3D i gwint', plain=True))
        spin('clearance', 'Luz do druku 3D (promieniowy)', 0.0, 0.0, 5.0, 2, .05, ' mm',
             'Śruba węższa, nakrętka szersza o tyle mm na promień (drukarka FDM: ok. 0,15 - 0,3 mm). Działa na prawdziwe zwoje.')
        check('real', 'Prawdziwe zwoje (wolniej, do druku i eksportu)', 'Zwoje jako geometria B-Rep z fazowanymi zakończeniami. Bez tego gwint jest kosmetyczny.')

        lay.addWidget(_label('Położenie'))
        spin('x', 'X', 0.0, -1e6, 1e6, 3, 5.0)
        spin('y', 'Y', 0.0, -1e6, 1e6, 3, 5.0)
        spin('z', 'Z', 0.0, -1e6, 1e6, 3, 5.0)
        combo('axis', 'Oś śruby', [(name, name) for name, _v in fa.AXES])

        self.fa_status = _label('', 'status')
        self.fa_status.setWordWrap(True)
        lay.addWidget(self.fa_status)
        self.fa_apply, _ = self._buttons(self.fa_panel.footer, 'Zastosuj', 'Zamknij', self.apply_fastener, lambda: self.set_mode(None))

        self._fa_timer = QTimer(self)
        self._fa_timer.setSingleShot(True)
        self._fa_timer.setInterval(220)
        self._fa_timer.timeout.connect(self._fa_preview)
        self._fa_loading = False
        self.fa_w['standard'].currentIndexChanged.connect(lambda *_: self._fa_fill_sizes())
        self.fa_w['head'].currentIndexChanged.connect(lambda *_: self._fa_head_changed())
        for name, w in self.fa_w.items():
            if name.endswith('_label'):
                continue
            if isinstance(w, QComboBox):
                w.currentIndexChanged.connect(lambda *_: self._fa_changed())
            elif isinstance(w, QCheckBox):
                w.toggled.connect(lambda *_: self._fa_changed())
            else:
                w.valueChanged.connect(lambda *_: self._fa_changed())
        self._fa_fill_sizes()
        self.set_fastener_params(fa.DEFAULTS)

    # ------------------------------------------------------------------ parametry <-> pola
    def _fa_fill_sizes(self, keep=None):
        standard = self.fa_w['standard'].currentData()
        w = self.fa_w['size']
        w.blockSignals(True)
        w.clear()
        for item in th.STANDARDS[standard]['sizes']:
            w.addItem(item[0], item[0])
        i = w.findData(keep) if keep else -1
        if i < 0 and standard == 'M':
            i = w.findData('M10')
        w.setCurrentIndex(max(0, i))
        w.blockSignals(False)
        self._fa_changed()

    def fastener_params(self):
        p = dict(fa.DEFAULTS)
        for name, w in self.fa_w.items():
            if name.endswith('_label') or name not in fa.DEFAULTS:
                continue
            if isinstance(w, QComboBox):
                p[name] = w.currentData()
            elif isinstance(w, QCheckBox):
                p[name] = w.isChecked()
            else:
                p[name] = float(w.value())
        return p

    def set_fastener_params(self, params):
        p = fa.merged(params)
        self._fa_loading = True
        try:
            std = self.fa_w['standard']
            std.blockSignals(True)
            std.setCurrentIndex(max(0, std.findData(p['standard'])))
            std.blockSignals(False)
            self._fa_fill_sizes(keep=p['size'])
            for name, w in self.fa_w.items():
                if name.endswith('_label') or name in ('standard', 'size') or name not in p:
                    continue
                w.blockSignals(True)
                if isinstance(w, QComboBox):
                    w.setCurrentIndex(max(0, w.findData(p[name])))
                elif isinstance(w, QCheckBox):
                    w.setChecked(bool(p[name]))
                else:
                    w.setValue(float(p[name]))
                w.blockSignals(False)
        finally:
            self._fa_loading = False
        self._fa_changed()

    def _fa_head_changed(self):
        if self._fa_loading:
            return
        head = self.fa_w['head'].currentData()
        drive = self.fa_w['drive']
        if head not in fa.ROUND_HEADS:
            drive.setCurrentIndex(drive.findData('none'))
        elif drive.currentData() == 'none':
            drive.setCurrentIndex(drive.findData(fa.drive_default(head)))

    def _fa_changed(self):
        if self._fa_loading or not hasattr(self, '_fa_timer'):
            return
        p = self.fastener_params()
        make, w = p['make'], self.fa_w
        bolt, nut = make != 'nut', make != 'bolt'
        show = lambda names, on: [(w[n].setVisible(on), w[n + '_label'].setVisible(on) if n + '_label' in w else None) for n in names]
        show(['layout', 'nut_offset'], make == 'both')
        show(['custom_d', 'custom_pitch'], p['standard'] == 'X')
        w['size'].setEnabled(p['standard'] != 'X')
        show(['length', 'thread_mode', 'head', 'drive', 'head_chamfer', 'tip_mode', 's_override', 'k_override'], bolt)
        show(['thread_len'], bolt and p['thread_mode'] == 'length')
        show(['tip'], bolt and p['tip_mode'] == 'custom')
        w['drive'].setEnabled(p['head'] in fa.ROUND_HEADS)
        show(['nut_shape', 'nut_chamfer', 'nut_csink', 'm_override'], nut)
        self._fa_timer.start()

    # ------------------------------------------------------------------ tryb
    def _fastener_enter(self):
        self.fa_panel.show()
        self.view.setCursor(Qt.ArrowCursor)
        self._fa_changed()
        self._fa_preview()
        self.hint('Śruby i nakrętki: wybierz zestaw, gwint, łeb i napęd - podgląd odświeża się na żywo. Enter / Zastosuj dodaje części do modelu, Esc zamyka.')

    def _fastener_leave(self):
        self._fa_timer.stop()
        self.view.set_preview_mesh(None)

    def _fa_errors(self, p):
        return fa.check(fa.merged(p))

    def _fa_preview(self):
        if self.mode != 'fastener':
            return
        p = self.fastener_params()
        errors = self._fa_errors(p)
        if errors:
            self.fa_status.setText(errors[0])
            self.fa_status.setStyleSheet('color:#e5484d;')
            return
        self.fa_status.setStyleSheet('')
        self.fa_status.setText('Liczenie podglądu…' if p['real'] else '')

        def compute():
            import cadquery as cq
            parts = hist.fastener_placed(p)
            shape = cq.Compound.makeCompound([s for _n, s, _t, _k in parts])
            return kernel.display_mesh(shape, .08)

        def show(mesh, error):
            if self.mode != 'fastener' or self.fastener_params() != p:
                return
            if error or mesh is None:
                self.fa_status.setText(str(error or 'Nie udało się zbudować części dla tych wymiarów.'))
                return
            self.view.set_preview_mesh(mesh, color=(.3, .75, .5, .6), line_color=(.05, .4, .2, 1), width=2)
            self.fa_status.setText(fa.name(p) + (' · prawdziwe zwoje' if p['real'] else ' · gwint kosmetyczny'))

        self.run_preview('fastener', compute, show)

    def _fa_editing(self):
        recipe = (getattr(self, '_step_edit', None) or {}).get('recipe') or {}
        return recipe if recipe.get('type') == 'fastener' else None

    def apply_fastener(self):
        if self.busy or self.mode != 'fastener':
            return
        p = self.fastener_params()
        errors = self._fa_errors(p)
        if errors:
            self.toast(errors[0])
            return
        self._fa_timer.stop()
        editing = self._fa_editing()
        ids = list((editing or {}).get('out') or ()) or [uuid.uuid4().hex, uuid.uuid4().hex]
        recipe = dict(type='fastener', params=p, name=fa.name(p), out=ids)
        existing = list(self.document.bodies)

        def build():
            return list(hist.run_fastener(existing, recipe))

        def apply(bodies):
            self.document.pending_op = recipe
            self.document.pending_label = 'Śruby i nakrętki'
            self.document.pending_icon = 'fastener'
            self.document.commit(bodies)
            self.selected = [i for i in ids if self.document.get(i) is not None]

        self.view.set_preview_mesh(None)
        self.run_operation('Śruby i nakrętki', build, apply, after=lambda: self.set_mode(None))

    def _step_fill_fastener(self, recipe):
        """Edycja kroku historii (dwuklik / Edytuj): panel z zapisanymi parametrami; Zastosuj zastępuje krok."""
        self.set_fastener_params(recipe['params'])
