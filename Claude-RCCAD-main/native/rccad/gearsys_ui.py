"""Przekładnie → Układy przekładni (zakładka Przekładnie).

Mixin okna Studio - tylko interfejs. Silnik: rccad.gears.systems (bez Qt). Pięć układów: planetarna (słońce, 2-8 satelitów, koło
koronowe, nośnik), koło z zębatką, para jodełkowa, para stożkowa, ślimak ze ślimacznicą. Rodzaj wybiera się u góry, pola poniżej
dopasowują się do rodzaju; wartości wspólne (moduł, kąt przyporu, luz) zostają przy zmianie rodzaju. Panel liczy na bieżąco:
przełożenia, warunek składania przekładni planetarnej, kąt wzniosu ślimaka. Podgląd na żywo i Podgląd - dokładne bryły B-Rep
budowane w tle; Zastosuj - krok historii 'gear_system' (wszystkie części w jednej grupie). Dwuklik w część układu albo
Edytuj na kroku otwiera to okno z wartościami."""
from __future__ import annotations

import uuid

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import history as hist
from . import kernel
from . import shell_ui as ui
from .gear_ui import FIELD_STYLE, LEVEL_COLORS, PREVIEW_COLOR, READOUT
from .gears import GearError
from .gears import systems as gs

# (nazwa, tytuł, min, max, miejsca, krok, podpowiedź) i rodzaje, w których pole jest widoczne
FIELDS = [
    ('z_sun', 'Zęby słońca (z słońca)', 6, 500, 0, 1, 'Koło środkowe napędzane z wału.', ('planetary',)),
    ('z_planet', 'Zęby satelity (z satelity)', 6, 500, 0, 1, 'Koła obiegające słońce wewnątrz koła koronowego.', ('planetary',)),
    ('planets', 'Liczba satelitów', 2, 8, 0, 1, 'Muszą się zmieścić obok siebie, a (z słońca + z koła koronowego) musi dzielić się przez tę liczbę.', ('planetary',)),
    ('pinion_teeth', 'Zęby koła (z)', 6, 500, 0, 1, 'Koło toczące się po zębatce.', ('rack',)),
    ('rack_teeth', 'Zęby zębatki', 2, 200, 0, 1, 'Długość zębatki = liczba zębów × skok.', ('rack',)),
    ('teeth1', 'Zęby koła 1 (z₁)', 6, 500, 0, 1, 'Koło napędzające / mniejsze.', ('herringbone', 'bevel')),
    ('teeth2', 'Zęby koła 2 (z₂)', 6, 500, 0, 1, 'Koło napędzane.', ('herringbone', 'bevel')),
    ('starts', 'Zwoje ślimaka (z₁)', 1, 6, 0, 1, 'Ślimak jednozwojny: przełożenie = z ślimacznicy; wielozwojny: większy kąt wzniosu.', ('worm',)),
    ('wheel_teeth', 'Zęby ślimacznicy (z₂)', 17, 500, 0, 1, 'Przełożenie = z₂ / zwoje.', ('worm',)),
    ('q', 'Współczynnik średnicy q (d₁ = q·m)', 5, 30, 2, .5, 'Średnica podziałowa ślimaka w modułach; mniejsze q = większy kąt wzniosu.', ('worm',)),
    ('module', 'Moduł m (mm)', .05, 100, 3, .25, 'Moduł (ślimak: osiowy, stożkowa: zewnętrzny).', gs.KINDS),
    ('pressure', 'Kąt przyporu α (°)', 5, 40, 2, .5, 'Zwykle 20°.', gs.KINDS),
    ('helix', 'Kąt pochylenia β (°)', 0, 45, 2, 1, '0 - zęby proste. Jodełkowa: 0 = dobrany 25°.', ('planetary', 'rack', 'herringbone')),
    ('width', 'Szerokość uzębienia b (mm)', .5, 1e4, 2, 1, 'Szerokość kół (jodełkowa: razem z rowkiem).', ('planetary', 'rack', 'herringbone')),
    ('groove', 'Rowek środkowy (mm)', 0, 1e3, 2, .5, 'Koło daszkowe: wąski rowek pomiędzy połówkami (0 = bez rowka, zęby spotykają się w płaszczyźnie środkowej).', ('herringbone',)),
    ('face', 'Szerokość uzębienia stożkowego (mm)', 0, 1e4, 2, 1, 'Wzdłuż tworzącej stożka; 0 = R/3 (zalecane do R/3).', ('bevel',)),
    ('hub', 'Piasta z tyłu koła (mm)', 0, 1e3, 2, 1, 'Wysokość piasty z tyłu koła stożkowego, 0 = bez piasty.', ('bevel',)),
    ('worm_length', 'Długość ślimaka (mm)', 5, 1e4, 2, 2, 'Długość gwintowanej części ślimaka.', ('worm',)),
    ('wheel_width', 'Szerokość ślimacznicy (mm)', 0, 1e4, 2, 1, '0 = dobrana sama (0,75 średnicy wierzchołkowej ślimaka).', ('worm',)),
    ('backlash', 'Luz międzyzębny j (mm)', 0, 10, 3, .02, 'Luz każdej pary zazębiających się kół.', gs.KINDS),
    ('pinion_shift', 'Korekcja koła (x)', -1, 1.5, 3, .05, 'Współczynnik korekcji zarysu koła; koło odsuwa się od zębatki o x·m.', ('rack',)),
    ('rack_base', 'Grubość listwy pod zębami (mm)', 1, 1e3, 2, 1, 'Wysokość pełnej części zębatki pod stopami zębów.', ('rack',)),
    ('sun_bore', 'Otwór słońca (mm)', 0, 1e4, 2, 1, '0 = bez otworu.', ('planetary',)),
    ('planet_bore', 'Otwór satelitów (mm)', 0, 1e4, 2, 1, 'Otwór na oś satelity. 0 = bez otworu (i bez nośnika).', ('planetary',)),
    ('ring_rim', 'Średnica zewnętrzna koła koronowego (mm)', 0, 1e4, 2, 1, '0 = dobrana sama.', ('planetary',)),
    ('carrier_thick', 'Grubość nośnika (mm)', .5, 1e3, 2, 1, 'Płyta nośnika pod kołami z osiami satelitów.', ('planetary',)),
    ('pinion_bore', 'Otwór koła (mm)', 0, 1e4, 2, 1, '0 = bez otworu.', ('rack',)),
    ('bore1', 'Otwór koła 1 (mm)', 0, 1e4, 2, 1, '0 = bez otworu.', ('herringbone', 'bevel')),
    ('bore2', 'Otwór koła 2 (mm)', 0, 1e4, 2, 1, '0 = bez otworu.', ('herringbone', 'bevel')),
    ('worm_bore', 'Otwór ślimaka (mm)', 0, 1e4, 2, 1, '0 = ślimak pełny.', ('worm',)),
    ('wheel_bore', 'Otwór ślimacznicy (mm)', 0, 1e4, 2, 1, '0 = bez otworu.', ('worm',)),
]
INT_FIELDS = {'z_sun', 'z_planet', 'planets', 'pinion_teeth', 'rack_teeth', 'teeth1', 'teeth2', 'starts', 'wheel_teeth'}
ICON_KEYS = {'planetary': 'sys_planetary', 'rack': 'sys_rack', 'herringbone': 'sys_herringbone', 'bevel': 'sys_bevel', 'worm': 'sys_worm'}
KIND_TIPS = {'planetary': 'Słońce, satelity i koło koronowe w jednej płaszczyźnie; opcjonalnie nośnik z osiami. Przełożenie zależy od tego, który człon jest nieruchomy.',
             'rack': 'Koło zębate i zębatka (listwa): obrót koła = przesuw o π·d.',
             'herringbone': 'Dwa koła daszkowe (zęby w kształcie „V”): brak siły osiowej, ciche zazębienie.',
             'bevel': 'Dwa koła stożkowe o zębach prostych, osie pod kątem 90°.',
             'worm': 'Ślimak i ślimacznica, osie skrzyżowane pod kątem 90°: duże przełożenie, często samohamowne.'}
# po wybraniu rodzaju wartości domyślne, które mają sens tylko dla niego (reszta zostaje, jak była)
KIND_PRESETS = {'herringbone': dict(helix=25.0, width=20.0), 'planetary': dict(width=12.0), 'rack': dict(width=12.0)}


class GearSysTools:
    def _build_gearsys_panel(self):
        from .studio import _label, _spin
        self.gearsys_panel, lay = self._panel(340, 'Układy przekładni', 'x_gearsys', 'Przekładnie · planetarna, zębatka, jodełkowa, stożkowa, ślimakowa',
                                              plain=True, scroll=True)
        d = gs.SystemParams()
        self.gy_fields, self.gy_rows = {}, {}
        self.gy_step1 = ui.StepRow(1, 'x_gearsys', 'Rodzaj układu', plain=True)
        lay.addWidget(self.gy_step1)
        self.gy_kind = ui.Segmented([(gs.TITLES[k], k, ICON_KEYS[k]) for k in gs.KINDS], 34)
        for button, kind in zip(self.gy_kind._buttons, gs.KINDS):
            button.setToolTip(gs.LONG_TITLES[kind] + ' - ' + KIND_TIPS[kind])
        lay.addWidget(self.gy_kind)
        self.gy_kind_note = _label('', 'small')
        self.gy_kind_note.setWordWrap(True)
        lay.addWidget(self.gy_kind_note)

        self.gy_step2 = ui.StepRow(2, 'gr_teeth', 'Zęby i uzębienie', plain=True)
        lay.addWidget(self.gy_step2)
        for name, title, lo, hi, dec, step, tip, kinds in FIELDS:
            row = QWidget()
            inner = QVBoxLayout(row)
            inner.setContentsMargins(0, 0, 0, 0)
            inner.setSpacing(5)
            spin = _spin(float(getattr(d, name)), lo, hi, dec, step)
            spin.setToolTip(tip)
            if name in ('ring_rim', 'wheel_width', 'face'):
                spin.setSpecialValueText('dobrana sama')
            elif name == 'hub':
                spin.setSpecialValueText('bez piasty')
            inner.addWidget(_label(title))
            inner.addWidget(spin)
            spin.valueChanged.connect(lambda *_: self._gy_changed())
            lay.addWidget(row)
            self.gy_fields[name] = spin
            self.gy_rows[name] = (row, kinds)
        self.gy_hand_box = QWidget()
        hb = QVBoxLayout(self.gy_hand_box)
        hb.setContentsMargins(0, 0, 0, 0)
        hb.setSpacing(5)
        self.gy_hand = ui.Segmented([('Prawy', 'right', 'gr_rh'), ('Lewy', 'left', 'gr_lh')], 30)
        hb.addWidget(_label('Kierunek skrętu zębów / zwojów'))
        hb.addWidget(self.gy_hand)
        lay.addWidget(self.gy_hand_box)
        self.gy_carrier = QCheckBox('Dodaj nośnik z osiami satelitów')
        self.gy_carrier.setChecked(True)
        self.gy_carrier.setToolTip('Płyta z otworem na słońce i sworznie przechodzące przez otwory satelitów.')
        self.gy_carrier.toggled.connect(lambda *_: self._gy_changed())
        lay.addWidget(self.gy_carrier)

        self.gy_info = QLabel('—')
        self.gy_info.setObjectName('readout')
        self.gy_info.setWordWrap(True)
        self.gy_info.setTextFormat(Qt.RichText)
        self.gy_info.setStyleSheet(READOUT)
        lay.addWidget(self.gy_info)
        self.gy_note = _label('', 'small')
        self.gy_note.setWordWrap(True)
        lay.addWidget(self.gy_note)
        self.gy_status = _label('', 'status')
        self.gy_status.setWordWrap(True)
        self.gy_status.setTextFormat(Qt.RichText)
        lay.addWidget(self.gy_status)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.gy_preview_btn, self.gy_apply_btn, self.gy_cancel_btn = QPushButton('Podgląd'), QPushButton('Zastosuj'), QPushButton('Anuluj')
        self.gy_apply_btn.setObjectName('primary')
        self.gy_preview_btn.setToolTip('Dokładny podgląd: bryły B-Rep wszystkich części układu (budowane w tle).')
        self.gy_apply_btn.setToolTip('Tworzy wszystkie części w zazębieniu (Enter) - krok historii, edycja dwuklikiem w część układu.')
        self.gy_cancel_btn.setToolTip('Zamyka narzędzie bez zmian - pola wracają do wartości sprzed otwarcia.')
        self.gy_preview_btn.clicked.connect(lambda _=False: self.preview_gearsys())
        self.gy_apply_btn.clicked.connect(lambda _=False: self.apply_gearsys())
        self.gy_cancel_btn.clicked.connect(lambda _=False: self.cancel_gearsys())
        for b in (self.gy_preview_btn, self.gy_apply_btn, self.gy_cancel_btn):
            row.addWidget(b)
        self.gearsys_panel.footer.addLayout(row)
        self.gy_kind.currentIndexChanged.connect(lambda *_: self._gy_kind_picked())
        self.gy_hand.currentIndexChanged.connect(lambda *_: self._gy_changed())
        self._gy_entry = None
        self.gy_errors = []
        self.gy_previewing = False
        self._gy_timer = QTimer(self)
        self._gy_timer.setSingleShot(True)
        self._gy_timer.setInterval(450)
        self._gy_timer.timeout.connect(self._gy_preview)
        self._gy_syncing = False
        self._gy_changed()

    # ---------- parametry <-> pola ----------
    def gearsys_params(self):
        v = {name: float(spin.value()) for name, spin in self.gy_fields.items()}
        for name in INT_FIELDS:
            v[name] = int(round(v[name]))
        return gs.SystemParams(kind=self.gy_kind.currentData(), hand=self.gy_hand.currentData(), carrier=self.gy_carrier.isChecked(), **v)

    def set_gearsys_params(self, params):
        p = params if isinstance(params, gs.SystemParams) else gs.SystemParams.from_dict(params)
        widgets = [self.gy_kind, self.gy_hand, self.gy_carrier, *self.gy_fields.values()]
        for w in widgets:
            w.blockSignals(True)
        try:
            self.gy_kind.setCurrentIndex(self.gy_kind.findData(p.kind))
            self.gy_hand.setCurrentIndex(self.gy_hand.findData(p.hand))
            self.gy_carrier.setChecked(p.carrier)
            data = p.to_dict()
            for name, spin in self.gy_fields.items():
                spin.setValue(float(data[name]))
        finally:
            for w in widgets:
                w.blockSignals(False)
        self._gy_changed()

    def _gy_kind_picked(self):
        """Użytkownik wybrał inny rodzaj: wartości domyślne właściwe temu rodzajowi (reszta pól zostaje)."""
        for name, value in KIND_PRESETS.get(self.gy_kind.currentData(), {}).items():
            spin = self.gy_fields[name]
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self._gy_changed()

    # ---------- obliczenia i kontrola na bieżąco ----------
    def _gy_changed(self):
        if getattr(self, '_gy_syncing', False):
            return
        p = self.gearsys_params()
        for name, (row, kinds) in self.gy_rows.items():
            row.setVisible(p.kind in kinds)
        self.gy_hand_box.setVisible(p.kind in ('planetary', 'rack', 'herringbone', 'worm') and (p.kind == 'worm' or p.helix > 0 or p.kind == 'herringbone'))
        self.gy_carrier.setVisible(p.kind == 'planetary')
        self.gy_kind_note.setText(KIND_TIPS[p.kind])
        errors = gs.check_params(p)
        warnings, info = [], []
        if not errors:
            try:
                info, warnings, errors = self._gy_quick(p)
            except GearError as exc:
                errors = [str(exc)]
        self.gy_errors = errors
        lines = [f'<span style="color:#c4373c;font-weight:700;">✖ {m}</span>' for m in errors]
        lines += [f'<span style="color:#9a6512;">⚠ {m}</span>' for m in warnings]
        self.gy_status.setText('<br>'.join(lines) or '<span style="color:#22794f;font-weight:700;">✔ Układ składa się poprawnie.</span>')
        self.gy_info.setText('<br>'.join(info) if info else 'Wyniki pojawią się po poprawieniu pól.')
        self.gy_step1.set_state('done', gs.LONG_TITLES[p.kind])
        self.gy_step2.set_state('active' if errors else 'done', gs.name_of(p))
        self.gy_preview_btn.setEnabled(not errors)
        self.gy_apply_btn.setEnabled(not errors)
        if self.gy_previewing and self.mode == 'gearsys':
            self.gy_exact = False
            if errors:
                self.view.set_preview_mesh(None)
                self.gy_note.setText('')
            else:
                self._gy_timer.start()

    def _gy_quick(self, p):
        """Wyniki bez budowania brył: przełożenia i kontrola zazębienia (szybkie, z silnika par kół)."""
        import math
        info, warnings, errors = [], [], []
        if p.kind == 'planetary':
            res = gs.solve_planetary(p)
            errors = [c.message for c in res.checks if c.level == 'error']
            warnings = [c.message for c in res.checks if c.level == 'warning']
            if res.info:
                i = res.info
                info = [f'z koła koronowego: <b>{i["z_ring"]}</b> · liczba satelitów: <b>{i["planets"]}</b>',
                        f'Odległość osi słońce-satelita: <b>{i["center"]:.3f} mm</b>',
                        f'Przełożenie (koło koronowe nieruchome, wejście słońce → nośnik): <b>{i["ratio_ring_fixed"]:.3f}</b> : 1',
                        f'Przełożenie (nośnik nieruchomy, słońce → koło koronowe): <b>{i["ratio_carrier_fixed"]:.3f}</b> : 1']
        elif p.kind == 'rack':
            d = p.module * p.pinion_teeth / math.cos(math.radians(p.helix))
            info = [f'Średnica podziałowa koła: <b>{d:.3f} mm</b>',
                    f'Skok zębatki: <b>{math.pi * p.module / math.cos(math.radians(p.helix)):.3f} mm</b>',
                    f'Przesuw zębatki na obrót koła: <b>{math.pi * d:.3f} mm</b>',
                    f'Długość zębatki: <b>{p.rack_teeth * math.pi * p.module / math.cos(math.radians(p.helix)):.2f} mm</b>']
            if p.pinion_teeth < 17 and p.pinion_shift < (17 - p.pinion_teeth) / 17:
                warnings.append('Koło o małej liczbie zębów może się podcinać - zwiększ korekcję x albo liczbę zębów.')
        elif p.kind == 'herringbone':
            from .gears import pair
            pr = pair.solve(pair.PairParams(kind='external', teeth1=p.teeth1, teeth2=p.teeth2, module=p.module, pressure=p.pressure,
                                            helix=p.helix or 25.0, hand=p.hand, width=max((p.width - p.groove) / 2, .1),
                                            backlash=p.backlash, bore1=p.bore1, bore2=p.bore2))
            errors = [c.message for c in pr.checks if c.level == 'error']
            warnings = [c.message for c in pr.checks if c.level == 'warning']
            info = [f'Przełożenie i: <b>{pr.ratio:.4f}</b>', f'Odległość osi a: <b>{pr.center:.4f} mm</b>',
                    f'Wskaźnik przyporu ε<sub>α</sub>: <b>{pr.contact_ratio:.3f}</b>']
        elif p.kind == 'bevel':
            d1, d2 = math.degrees(math.atan2(p.teeth1, p.teeth2)), math.degrees(math.atan2(p.teeth2, p.teeth1))
            R = p.module * p.teeth1 / 2 / math.sin(math.radians(d1))
            info = [f'Przełożenie i: <b>{p.teeth2 / p.teeth1:.4f}</b>', f'Kąty stożków podziałowych: <b>{d1:.2f}°</b> / <b>{d2:.2f}°</b>',
                    f'Długość tworzącej R: <b>{R:.3f} mm</b> · szerokość uzębienia: <b>{p.face or R / 3:.2f} mm</b>']
            if p.face and p.face > R / 3 + 1e-9:
                warnings.append(f'Szerokość uzębienia przekracza R/3 = {R / 3:.2f} mm (zalecane do R/3).')
        elif p.kind == 'worm':
            lead = math.pi * p.module * p.starts
            gamma = math.degrees(math.atan(lead / (math.pi * p.q * p.module)))
            info = [f'Przełożenie i: <b>{p.wheel_teeth / p.starts:.3f}</b> : 1', f'Kąt wzniosu γ: <b>{gamma:.2f}°</b> · skok linii śrubowej: <b>{lead:.3f} mm</b>',
                    f'Średnica podziałowa ślimaka: <b>{p.q * p.module:.2f} mm</b> · ślimacznicy: <b>{p.wheel_teeth * p.module:.2f} mm</b>',
                    f'Odległość osi: <b>{(p.q + p.wheel_teeth) * p.module / 2:.3f} mm</b>']
            if gamma < 5:
                warnings.append(f'Kąt wzniosu {gamma:.1f}° (< 5°): przekładnia samohamowna (nie da się napędzić od strony ślimacznicy).')
        return info, warnings, errors

    # ---------- wejście, podgląd, przyciski ----------
    def _gearsys_enter(self):
        self.gearsys_panel.show()
        self._gy_entry = self.gearsys_params()
        self.gy_previewing = True
        self.gy_exact = False
        self._gy_changed()
        self.view.setCursor(Qt.ArrowCursor)
        self.hint('Układy przekładni: wybierz rodzaj, wpisz zęby i moduł - części ustawiają się w zazębieniu, podgląd pojawia się w tle.')

    def _gy_valid(self):
        self._gy_changed()
        if self.gy_errors:
            self.toast(self.gy_errors[0])
            return False
        return True

    def _gy_build_mesh(self, params):
        def compute():
            import cadquery as cq
            result = gs.build(params)
            return kernel.display_mesh(cq.Compound.makeCompound([p.shape for p in result.parts]), .1)
        return compute

    def _gy_preview(self):
        if self.mode != 'gearsys' or not self.gy_previewing or self.gy_errors:
            return
        self._gy_run_preview(self.gearsys_params())

    def _gy_run_preview(self, params):
        self.gy_note.setText('Budowanie brył układu w tle…')

        def show(mesh, error):
            if self.mode != 'gearsys' or self.gearsys_params() != params:
                return
            if error or mesh is None:
                self.view.set_preview_mesh(None)
                self.gy_note.setText('')
                if error:
                    self.toast(str(error))
                return
            self.view.set_preview_mesh(mesh, **PREVIEW_COLOR)
            self.gy_note.setText('Podgląd: dokładne bryły B-Rep wszystkich części.')

        self.run_preview('gearsys', self._gy_build_mesh(params), show)

    def preview_gearsys(self):
        if not self._gy_valid():
            return
        self.gy_previewing = True
        self._gy_timer.stop()
        self._gy_run_preview(self.gearsys_params())

    def _gy_editing(self):
        recipe = (getattr(self, '_step_edit', None) or {}).get('recipe') or {}
        return recipe if recipe.get('type') == 'gear_system' else None

    def apply_gearsys(self):
        if self.busy or not self._gy_valid():
            return
        params = self.gearsys_params()
        editing = self._gy_editing()
        ids = list((editing or {}).get('out') or ())
        recipe = dict(type='gear_system', params=params.to_dict(), out=ids)
        existing = list(self.document.bodies)

        def build():
            made = list(hist.run_gear_system(existing, recipe))
            return made

        def apply(bodies):
            self.document.pending_op = recipe
            self.document.pending_label = 'Układ przekładni'
            self.document.pending_icon = 'gearsys'
            self.document.commit(bodies)
            self.selected = [i for i in recipe.get('out') or ()]

        self._gy_entry = params
        self.gy_previewing = False
        self._gy_timer.stop()
        self.view.set_preview_mesh(None)
        self.run_operation('Układ przekładni', build, apply, after=lambda: self.set_mode(None))

    def cancel_gearsys(self):
        if self._gy_entry is not None:
            self.set_gearsys_params(self._gy_entry)
        self.gy_previewing = False
        self._gy_timer.stop()
        self.set_mode(None)

    def _step_fill_gear_system(self, recipe):
        """Edycja kroku historii (dwuklik w część układu / Edytuj): okno z parametrami; Zastosuj zastępuje krok."""
        self.set_gearsys_params(recipe['params'])
        self._gy_entry = self.gearsys_params()
