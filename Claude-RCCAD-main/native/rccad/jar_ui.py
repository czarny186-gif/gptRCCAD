"""POJEMNIKI Z GWINTEM (zakładka Bryła): generator okrągłego pojemnika z wieczkiem zamykanym gwintem.

Mixin okna Studio - tylko interfejs; geometria jest w rccad/jars.py (bez Qt), krok historii 'jar' w history.run_jar.
Panel: wymiary (średnica, wysokość podstawy i wieczka), ścianki i dna, gwint (która część jest nakrętką, rodzaj, skok, wysokość, kierunek,
liczba zwojów), luz do druku 3D, tekstura na pojemniku, układ (obok siebie / zamknięty / rozsunięty) i położenie. Podgląd na żywo, Enter
zatwierdza, Esc zamyka; dwuklik w krok historii otwiera panel z zapisanymi parametrami."""
from __future__ import annotations

import uuid

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QComboBox

from . import history as hist
from . import jars
from . import kernel
from . import shell_ui as ui


class JarTools:
    def _build_jar_panel(self):
        from .studio import _label, _spin
        self.jr_panel, lay = self._panel(330, 'Pojemniki z gwintem', 'x_jar', 'Generator: okrągły pojemnik z wieczkiem na gwint', plain=True, scroll=True)
        info = _label('Pojemnik (podstawa) i wieczko zamykane gwintem. Gwint dopasowuje się do średnicy pojemnika, więc nie ma ograniczeń '
                      'średnicy; zwoje są prawdziwe (B-Rep), z fazowanymi zakończeniami. Tekstura widoczna jest po zatwierdzeniu.', 'help')
        info.setWordWrap(True)
        lay.addWidget(info)
        self.jr_w = {}

        def combo(name, title, items, tip=None):
            w = QComboBox()
            for text, key in items:
                w.addItem(text, key)
            if tip:
                w.setToolTip(tip)
            self._field(lay, title, w)
            self.jr_w[name] = w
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
            self.jr_w[name] = w
            self.jr_w[name + '_label'] = lbl
            return w

        lay.addWidget(ui.StepRow(1, 'x_jar', 'Wymiary', plain=True))
        spin('diameter', 'Średnica pojemnika (zewnętrzna)', 60.0, 8.0, 2000.0, 2, 5.0)
        spin('base_h', 'Wysokość podstawy', 40.0, 3.0, 5000.0, 2, 5.0, ' mm', 'Całkowita wysokość podstawy razem z gwintem.')
        spin('lid_h', 'Wysokość wieczka', 20.0, 3.0, 5000.0, 2, 2.0, ' mm', 'Całkowita wysokość wieczka razem z gwintem.')
        spin('edge', 'Faska zewnętrznych krawędzi', 0.6, 0.0, 10.0, 2, .2)

        lay.addWidget(ui.StepRow(2, 'x_jar', 'Ścianki i dna', plain=True))
        spin('wall_base', 'Grubość ścianki podstawy', 2.4, .4, 100.0, 2, .2)
        spin('wall_lid', 'Grubość ścianki wieczka', 2.4, .4, 100.0, 2, .2)
        spin('floor_base', 'Grubość dna podstawy', 2.0, .4, 100.0, 2, .2)
        spin('floor_lid', 'Grubość dna wieczka', 2.0, .4, 100.0, 2, .2)

        lay.addWidget(ui.StepRow(3, 'x_thread', 'Gwint', plain=True))
        combo('nut_on', 'Gdzie jest nakrętka', jars.NUT_ON, 'Część z gwintem wewnętrznym; druga ma czop z gwintem zewnętrznym. '
              'Średnica gwintu = średnica pojemnika − 2 × ścianka nakrętki.')
        combo('profile', 'Rodzaj gwintu', jars.PROFILES, 'Profil zwoju - dowolna średnica: trójkątny 60°, trapezowy, okrągły, butelkowy, słoikowy.')
        spin('pitch', 'Skok gwintu', 3.0, .3, 100.0, 2, .5)
        spin('thread_h', 'Wysokość gwintu', 10.0, 1.0, 500.0, 2, 1.0, ' mm', 'Długość gwintowanej części (co najmniej 1,5 skoku).')
        spin('starts', 'Liczba zwojów (wielokrotny)', 1, 1, 8, 0, 1, '', 'Gwint wielokrotny zamyka się szybciej (mniej obrotów).')
        combo('hand', 'Kierunek gwintu', jars.HANDS)

        lay.addWidget(ui.StepRow(4, 'x_thread', 'Druk 3D', plain=True))
        spin('clearance', 'Luz do druku 3D (całkowity)', 0.3, 0.0, 3.0, 2, .05, ' mm',
             'O tyle mm rozchylone są zwoje obu części (po połowie na każdą): drukarka FDM zwykle 0,2 - 0,4 mm.')

        lay.addWidget(ui.StepRow(5, 'x_jar', 'Tekstura', plain=True))
        combo('texture', 'Tekstura na pojemniku', jars.TEXTURES, 'Wzór na bocznej powierzchni (radełko, plaster miodu, kropki…).')
        combo('tex_on', 'Gdzie', jars.TEX_ON)
        combo('tex_mode', 'Rodzaj', jars.TEX_MODES)
        spin('tex_size', 'Wielkość elementu', 4.0, .8, 100.0, 2, .5)
        spin('tex_depth', 'Głębokość / wysokość', 0.6, .05, 10.0, 2, .1)
        spin('tex_margin', 'Margines od krawędzi', 1.5, 0.0, 50.0, 2, .25)

        lay.addWidget(ui.StepRow(6, 'x_jar', 'Układ i położenie', plain=True))
        combo('layout', 'Układ', jars.LAYOUTS, 'Obok siebie - obie części stoją na stole (do druku); zamknięty - wieczko nakręcone.')
        spin('gap', 'Odstęp wieczka (rozsunięty)', 10.0, 0.0, 1000.0, 1, 5.0)
        spin('x', 'X', 0.0, -1e6, 1e6, 3, 5.0)
        spin('y', 'Y', 0.0, -1e6, 1e6, 3, 5.0)
        spin('z', 'Z', 0.0, -1e6, 1e6, 3, 5.0)

        self.jr_status = _label('', 'status')
        self.jr_status.setWordWrap(True)
        lay.addWidget(self.jr_status)
        self.jr_apply, _ = self._buttons(self.jr_panel.footer, 'Zastosuj', 'Zamknij', self.apply_jar, lambda: self.set_mode(None))

        self._jr_timer = QTimer(self)
        self._jr_timer.setSingleShot(True)
        self._jr_timer.setInterval(300)
        self._jr_timer.timeout.connect(self._jr_preview)
        self._jr_loading = False
        for name, w in self.jr_w.items():
            if name.endswith('_label'):
                continue
            if isinstance(w, QComboBox):
                w.currentIndexChanged.connect(lambda *_: self._jr_changed())
            else:
                w.valueChanged.connect(lambda *_: self._jr_changed())
        self.set_jar_params(jars.DEFAULTS)

    # ------------------------------------------------------------------ parametry <-> pola
    def jar_params(self):
        p = dict(jars.DEFAULTS)
        for name, w in self.jr_w.items():
            if name.endswith('_label') or name not in jars.DEFAULTS:
                continue
            p[name] = w.currentData() if isinstance(w, QComboBox) else float(w.value())
        p['starts'] = int(round(p['starts']))
        return p

    def set_jar_params(self, params):
        p = jars.merged(params)
        self._jr_loading = True
        try:
            for name, w in self.jr_w.items():
                if name.endswith('_label') or name not in p:
                    continue
                w.blockSignals(True)
                if isinstance(w, QComboBox):
                    w.setCurrentIndex(max(0, w.findData(p[name])))
                else:
                    w.setValue(float(p[name]))
                w.blockSignals(False)
        finally:
            self._jr_loading = False
        self._jr_changed()

    def _jr_changed(self):
        if self._jr_loading or not hasattr(self, '_jr_timer'):
            return
        p, w = self.jar_params(), self.jr_w
        tex = p['texture'] != 'none'
        for n in ('tex_on', 'tex_mode', 'tex_size', 'tex_depth', 'tex_margin'):
            w[n].setVisible(tex)
            if n + '_label' in w:
                w[n + '_label'].setVisible(tex)
        w['gap'].setVisible(p['layout'] == 'exploded')
        w['gap_label'].setVisible(p['layout'] == 'exploded')
        self._jr_timer.start()

    # ------------------------------------------------------------------ tryb
    def _jar_enter(self):
        self.jr_panel.show()
        self.view.setCursor(Qt.ArrowCursor)
        self._jr_changed()
        self._jr_preview()
        self.hint('Pojemniki z gwintem: ustaw wymiary, ścianki, gwint i teksturę - podgląd odświeża się na żywo. Enter / Zastosuj dodaje podstawę i wieczko, Esc zamyka.')

    def _jar_leave(self):
        self._jr_timer.stop()
        self.view.set_preview_mesh(None)

    def _jr_preview(self):
        if self.mode != 'jar':
            return
        p = self.jar_params()
        errors = jars.check(jars.merged(p))
        if errors:
            self.jr_status.setText(errors[0])
            self.jr_status.setStyleSheet('color:#e5484d;')
            self.view.set_preview_mesh(None)
            return
        self.jr_status.setStyleSheet('')
        self.jr_status.setText('Liczenie podglądu…')
        preview = dict(p, texture='none')

        def compute():
            import cadquery as cq
            parts = hist.jar_placed(preview)
            return kernel.display_mesh(cq.Compound.makeCompound([s for _n, s, _t, _k in parts]), .08)

        def show(mesh, error):
            if self.mode != 'jar' or self.jar_params() != p:
                return
            if error or mesh is None:
                self.jr_status.setText(str(error or 'Nie udało się zbudować pojemnika dla tych wymiarów.'))
                return
            self.view.set_preview_mesh(mesh, color=(.3, .75, .5, .6), line_color=(.05, .4, .2, 1), width=2)
            d = jars.thread_d(jars.merged(p))
            self.jr_status.setText(f'{jars.name(p)} · gwint Ø{d:.1f} × {p["pitch"]:g} mm' + (' · tekstura po zatwierdzeniu' if p['texture'] != 'none' else ''))

        self.run_preview('jar', compute, show)

    def _jr_editing(self):
        recipe = (getattr(self, '_step_edit', None) or {}).get('recipe') or {}
        return recipe if recipe.get('type') == 'jar' else None

    def apply_jar(self):
        if self.busy or self.mode != 'jar':
            return
        p = self.jar_params()
        errors = jars.check(jars.merged(p))
        if errors:
            self.toast(errors[0])
            return
        self._jr_timer.stop()
        editing = self._jr_editing()
        ids = list((editing or {}).get('out') or ()) or [uuid.uuid4().hex, uuid.uuid4().hex]
        recipe = dict(type='jar', params=p, name=jars.name(p), out=ids)
        existing = list(self.document.bodies)

        def build():
            return list(hist.run_jar(existing, recipe))

        def apply(bodies):
            self.document.pending_op = recipe
            self.document.pending_label = 'Pojemnik z gwintem'
            self.document.pending_icon = 'jar'
            self.document.commit(bodies)
            self.selected = [i for i in ids if self.document.get(i) is not None]

        self.view.set_preview_mesh(None)
        if jars.merged(p)['texture'] != 'none':
            self.toast('Tekstura na pojemniku: liczenie bryły potrwa od kilkudziesięciu sekund do kilku minut (zależnie od liczby komórek). '
                       'Okno nie jest zablokowane, Esc przerywa.', 9000)
        self.run_operation('Pojemnik z gwintem', build, apply, after=lambda: self.set_mode(None))

    def _step_fill_jar(self, recipe):
        """Edycja kroku historii (dwuklik / Edytuj): panel z zapisanymi parametrami; Zastosuj zastępuje krok."""
        self.set_jar_params(recipe['params'])
