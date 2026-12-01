"""Okno ustawień siatki (strzałka przy ikonie siatki): wyrazistość, gęstość, wymiar. Zmiany widać od razu;
„Zastosuj” zapisuje, zamknięcie w inny sposób wraca do poprzednich ustawień."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout

from . import settings

NAME = 'grid'
DEFAULT = dict(width=220.0, height=220.0, alpha=0.6, density=3, labels=True)


def load():
    values = settings.read(NAME) or {}
    out = dict(DEFAULT)
    for key in DEFAULT:
        if key in values:
            out[key] = values[key]
    out['width'] = min(5000.0, max(10.0, float(out['width'])))
    out['height'] = min(5000.0, max(10.0, float(out['height'])))
    out['alpha'] = min(1.0, max(.1, float(out['alpha'])))
    out['density'] = int(min(5, max(1, int(out['density']))))
    out['labels'] = bool(out['labels'])
    return out


def apply_to(view, values):
    view.set_grid_params(width=values['width'], height=values['height'], alpha=values['alpha'], density=values['density'], labels=values['labels'])


class GridDialog(QDialog):
    def __init__(self, view, parent=None):
        super().__init__(parent, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.view = view
        self.setWindowTitle('Ustawienia siatki')
        self.original = dict(width=view.grid_w, height=view.grid_h, alpha=view.grid_alpha, density=view.grid_density, labels=view.grid_labels)
        self.applied = False
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        self.alpha = self._slider(lay, 'Wyrazistość siatki', 10, 100, int(round(self.original['alpha'] * 100)))
        self.density = self._slider(lay, 'Gęstość siatki', 1, 5, int(self.original['density']))
        row = QHBoxLayout()
        self.width_spin = self._spin(row, 'Szerokość (mm)', self.original['width'])
        self.height_spin = self._spin(row, 'Wysokość (mm)', self.original['height'])
        lay.addLayout(row)
        self.labels = QCheckBox('Podpisy co 10 mm na dwóch krawędziach')
        self.labels.setChecked(bool(self.original['labels']))
        lay.addWidget(self.labels)
        buttons = QHBoxLayout()
        ok = QPushButton('Zastosuj')
        ok.setObjectName('primary')
        close = QPushButton('Zamknij')
        ok.clicked.connect(self._apply)
        close.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(ok)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        for w in (self.alpha, self.density):
            w.valueChanged.connect(self._live)
        for w in (self.width_spin, self.height_spin):
            w.valueChanged.connect(self._live)
        self.labels.toggled.connect(self._live)

    def _slider(self, lay, title, lo, hi, value):
        label = QLabel(title)
        lay.addWidget(label)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(value)
        lay.addWidget(slider)
        return slider

    def _spin(self, row, title, value):
        col = QVBoxLayout()
        col.addWidget(QLabel(title))
        spin = QDoubleSpinBox()
        spin.setRange(10, 5000)
        spin.setDecimals(1)
        spin.setSingleStep(10)
        spin.setValue(value)
        col.addWidget(spin)
        row.addLayout(col)
        return spin

    def values(self):
        return dict(width=self.width_spin.value(), height=self.height_spin.value(), alpha=self.alpha.value() / 100.0,
                    density=self.density.value(), labels=self.labels.isChecked())

    def _live(self, *_):
        apply_to(self.view, self.values())          # podgląd na żywo

    def _apply(self):
        self.applied = True
        settings.write(NAME, self.values())
        self.accept()

    def done(self, result):
        if not self.applied:
            apply_to(self.view, self.original)       # zamknięcie bez „Zastosuj” cofa zmiany
        super().done(result)
