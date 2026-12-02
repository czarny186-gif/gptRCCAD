"""Obraz jako podkład do rysowania szkiców: Import → obraz, okno ustawień, pozycja „Obrazy” w oknie Obiekty (zębatka = ustawienia
obrazu) i narzędzie Pomiary → Skaluj obraz.

Mixin okna Studio. Geometria i dane obrazu: rccad/imagebg.py. Obraz to obiekt typu 'image' (cienka ściana + opis w meta),
rysowany jako jedna tekstura (CadView.set_images); zaznacza się go tylko w oknie Obiekty, więc nie przeszkadza w rysowaniu.
Tryb „Obrys konturów” zamiast obrazu tworzy szkice (zamknięte kontury) na wskazanej płaszczyźnie."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage, QMatrix4x4, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel, QPushButton,
                               QRadioButton, QSlider, QVBoxLayout, QWidget)

from . import history as hist
from . import imagebg
from . import kernel
from . import shell_ui as ui
from .document import Body

DIALOG_QSS = """
QDialog#imgdlg { background:#ffffff; }
QDialog#imgdlg QLabel { color:#29475e; font-size:12px; }
QDialog#imgdlg QLabel#head { font-size:15px; font-weight:700; color:#1d3a56; }
QDialog#imgdlg QLabel#small { color:#7d93a6; font-size:11px; }
QDialog#imgdlg QLabel#preview { background:#eef3f8; border:1px solid #c9d8e6; border-radius:10px; }
QDialog#imgdlg QRadioButton { font-size:12px; color:#29475e; padding:5px 10px; border:1px solid #c9d8e6; border-radius:9px; background:#f4f8fc; }
QDialog#imgdlg QRadioButton:checked { background:#2f87e8; color:#ffffff; border-color:#2f87e8; }
QDialog#imgdlg QRadioButton::indicator { width:0; height:0; }
QDialog#imgdlg QPushButton { border:1px solid #c9d8e6; border-radius:9px; padding:6px 16px; background:#f4f8fc; color:#29475e; }
QDialog#imgdlg QPushButton:hover { background:#e6f1fc; }
QDialog#imgdlg QPushButton#primary { background:#2f87e8; color:#ffffff; border-color:#2f87e8; font-weight:700; }
QDialog#imgdlg QPushButton#primary:hover { background:#1f74d4; }
QDialog#imgdlg QComboBox, QDialog#imgdlg QDoubleSpinBox { border:1px solid #c9d8e6; border-radius:7px; padding:3px 6px; background:#ffffff; }
"""

PLANES = (('pick', 'Wskaż na polu roboczym'), ('XY', 'XY (podstawa)'), ('XZ', 'XZ (front)'), ('YZ', 'YZ (bok)'))


def _default_settings(info):
    return dict(mode='orig', opacity=.7, width=100.0, plane='pick', threshold=None, dark=True, tolerance=1.2, min_length=12.0, keep=False)


def _thumb(sha, mode, threshold, dark, size=380):
    """Podgląd w oknie ustawień: pomniejszony obraz (oryginał / szarość) albo czarno-biała maska konturów."""
    if mode == 'contour':
        return QPixmap.fromImage(imagebg.mask_preview(sha, threshold, dark, size))
    rgba = imagebg.pixels(sha)
    step = max(1, int(np.ceil(max(rgba.shape[:2]) / size)))
    small = rgba[::step, ::step]
    if mode == 'gray':
        g = np.clip(imagebg.gray_of(small), 0, 255).astype(np.uint8)
        small = np.dstack([g, g, g, small[..., 3]])
    arr = np.ascontiguousarray(small)
    image = QImage(arr.data, arr.shape[1], arr.shape[0], arr.shape[1] * 4, QImage.Format_RGBA8888)
    return QPixmap.fromImage(image.copy())


class ImageDialog(QDialog):
    """Okno ustawień obrazu: tryb (oryginał / odcienie szarości / obrys konturów), rozmiar, przezroczystość, płaszczyzna.
    Używane przy imporcie i po kliknięciu zębatki przy obrazie w oknie Obiekty (edit=True)."""

    def __init__(self, parent, info, settings=None, edit=False, title='Importuj obraz'):
        super().__init__(parent)
        self.setObjectName('imgdlg')
        self.setStyleSheet(DIALOG_QSS)
        self.setWindowTitle(title)
        self.setModal(True)
        self.info = info
        self.edit = edit
        s = dict(_default_settings(info), **(settings or {}))
        sha = info['sha']
        gray = imagebg.gray_of(imagebg.pixels(sha))
        self._auto = imagebg.auto_threshold(gray, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        head = QLabel(f'{title}: {info["name"]}')
        head.setObjectName('head')
        lay.addWidget(head)
        self.preview = QLabel()
        self.preview.setObjectName('preview')
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(400, 270)
        lay.addWidget(self.preview, 0, Qt.AlignHCenter)
        size = QLabel(f'Obraz: {info["w"]} × {info["h"]} px')
        size.setObjectName('small')
        lay.addWidget(size)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.group = QButtonGroup(self)
        self.modes = {}
        for key, text in imagebg.MODES:
            b = QRadioButton(text)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b)
            self.modes[key] = b
            row.addWidget(b)
        self.modes[s['mode'] if s['mode'] in self.modes else 'orig'].setChecked(True)
        lay.addLayout(row)
        self.modes['orig'].setToolTip('Obraz w oryginalnych kolorach jako podkład.')
        self.modes['gray'].setToolTip('Obraz w odcieniach szarości - linie szkicu lepiej widać na takim tle.')
        self.modes['contour'].setToolTip('Zamiast obrazu powstaje szkic: zamknięte kontury rysunku (jak obrys linii na obrazie).')
        # rozmiar
        sizes = QHBoxLayout()
        sizes.addWidget(QLabel('Szerokość obrazu'))
        self.size_mm = QDoubleSpinBox()
        self.size_mm.setRange(.1, 100000.0)
        self.size_mm.setDecimals(2)
        self.size_mm.setSingleStep(10.0)
        self.size_mm.setSuffix(' mm')
        self.size_mm.setValue(float(s['width']))
        self.size_mm.setToolTip('Szerokość obrazu na polu roboczym; wysokość wynika z proporcji. Dokładną skalę ustawisz później: Pomiary → Skaluj obraz.')
        sizes.addWidget(self.size_mm)
        self.height_label = QLabel('')
        self.height_label.setObjectName('small')
        sizes.addWidget(self.height_label, 1)
        lay.addLayout(sizes)
        self.size_mm.valueChanged.connect(self._size_changed)
        # przezroczystość (oryginał / szarość)
        self.opacity_box = QWidget()
        o = QHBoxLayout(self.opacity_box)
        o.setContentsMargins(0, 0, 0, 0)
        o.addWidget(QLabel('Przezroczystość'))
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(10, 100)
        self.opacity.setValue(int(round(float(s['opacity']) * 100)))
        self.opacity.setToolTip('Krycie obrazu: niższe wartości dają jaśniejszy, mniej rzucający się w oczy podkład.')
        self.opacity_value = QLabel('')
        self.opacity_value.setMinimumWidth(40)
        o.addWidget(self.opacity, 1)
        o.addWidget(self.opacity_value)
        lay.addWidget(self.opacity_box)
        self.opacity.valueChanged.connect(lambda v: self.opacity_value.setText(f'{v}%'))
        self.opacity_value.setText(f'{self.opacity.value()}%')
        # kontury
        self.contour_box = QWidget()
        c = QVBoxLayout(self.contour_box)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(6)
        t = QHBoxLayout()
        t.addWidget(QLabel('Próg'))
        self.threshold = QSlider(Qt.Horizontal)
        self.threshold.setRange(1, 254)
        self.threshold.setValue(int(s['threshold'] if s['threshold'] is not None else self._auto))
        self.threshold.setToolTip('Jasność, od której piksel jest linią. Podgląd powyżej pokazuje, co zostanie obrysowane (czarne).')
        self.threshold_value = QLabel(str(self.threshold.value()))
        self.threshold_value.setMinimumWidth(30)
        auto = QPushButton('Auto')
        auto.setToolTip('Próg dobrany automatycznie (Otsu).')
        auto.clicked.connect(lambda: self.threshold.setValue(self._auto))
        t.addWidget(self.threshold, 1)
        t.addWidget(self.threshold_value)
        t.addWidget(auto)
        c.addLayout(t)
        self.dark = QCheckBox('Ciemne linie na jasnym tle')
        self.dark.setChecked(bool(s['dark']))
        self.dark.setToolTip('Odznacz, gdy rysunek jest jasny na ciemnym tle (np. kreda na tablicy).')
        c.addWidget(self.dark)
        d = QHBoxLayout()
        d.addWidget(QLabel('Uproszczenie'))
        self.tolerance = QDoubleSpinBox()
        self.tolerance.setRange(.2, 10.0)
        self.tolerance.setSingleStep(.2)
        self.tolerance.setDecimals(1)
        self.tolerance.setSuffix(' px')
        self.tolerance.setValue(float(s['tolerance']))
        self.tolerance.setToolTip('Odchyłka uproszczenia konturu: większa - mniej odcinków i gładszy, ale mniej dokładny szkic.')
        d.addWidget(self.tolerance)
        d.addWidget(QLabel('Pomijaj kontury krótsze niż'))
        self.min_length = QDoubleSpinBox()
        self.min_length.setRange(2.0, 2000.0)
        self.min_length.setDecimals(0)
        self.min_length.setSuffix(' px')
        self.min_length.setValue(float(s['min_length']))
        self.min_length.setToolTip('Drobne plamki i kropki krótsze niż ta długość nie tworzą szkiców.')
        d.addWidget(self.min_length)
        c.addLayout(d)
        self.keep = QCheckBox('Zostaw obraz jako podkład')
        self.keep.setChecked(bool(s['keep']))
        self.keep.setToolTip('Obok szkicu zostaje obraz (tryb oryginał), np. do sprawdzenia obrysu.')
        c.addWidget(self.keep)
        lay.addWidget(self.contour_box)
        self.threshold.valueChanged.connect(lambda v: (self.threshold_value.setText(str(v)), self._refresh_preview()))
        self.dark.toggled.connect(lambda _: self._refresh_preview())
        # płaszczyzna
        plane = QHBoxLayout()
        plane.addWidget(QLabel('Płaszczyzna'))
        self.plane = QComboBox()
        if edit:
            self.plane.addItem('Bez zmiany', 'keep')
        for key, text in PLANES:
            self.plane.addItem(text, key)
        self.plane.setToolTip('Wskaż na polu roboczym - po OK klikasz płaszczyznę (XY, XZ, YZ albo płaską ścianę bryły), na której ma leżeć obraz.')
        want = 'keep' if edit and s.get('plane') in (None, 'keep') else s.get('plane', 'pick')
        self.plane.setCurrentIndex(max(0, self.plane.findData(want)))
        plane.addWidget(self.plane, 1)
        lay.addLayout(plane)
        self.plane.currentIndexChanged.connect(lambda *_: self._update_ok())
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.ok = QPushButton('')
        self.ok.setObjectName('primary')
        self.ok.setDefault(True)
        cancel = QPushButton('Anuluj')
        self.ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        buttons.addWidget(self.ok)
        lay.addLayout(buttons)
        for b in self.modes.values():
            b.toggled.connect(lambda checked: checked and self._mode_changed())
        self._size_changed()
        self._mode_changed()

    def _size_changed(self, *_):
        self.height_label.setText(f'× {self.size_mm.value() * self.info["h"] / self.info["w"]:.2f} mm (wysokość)')

    def _mode(self):
        return next((k for k, b in self.modes.items() if b.isChecked()), 'orig')

    def _mode_changed(self):
        contour = self._mode() == 'contour'
        self.contour_box.setVisible(contour)
        self.opacity_box.setVisible(not contour)
        self._update_ok()
        self._refresh_preview()
        self.adjustSize()

    def _update_ok(self):
        pick = self.plane.currentData() == 'pick'
        self.ok.setText('Dalej — wskaż płaszczyznę' if pick else ('Zastosuj' if self.edit else 'Wstaw obraz'))

    def _refresh_preview(self):
        mode = self._mode()
        pm = _thumb(self.info['sha'], mode, self.threshold.value(), self.dark.isChecked())
        self.preview.setPixmap(pm if pm.isNull() else pm.scaled(self.preview.width() - 6, self.preview.height() - 6, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def values(self):
        return dict(mode=self._mode(), opacity=self.opacity.value() / 100.0, width=float(self.size_mm.value()), plane=self.plane.currentData(),
                    threshold=int(self.threshold.value()), dark=self.dark.isChecked(), tolerance=float(self.tolerance.value()),
                    min_length=float(self.min_length.value()), keep=self.keep.isChecked())


class ImageTools:
    # ------------------------------------------------------------------ import
    def import_image(self, path=None):
        """Import → obraz: wybór pliku, okno ustawień, wskazanie płaszczyzny na polu roboczym, ułożenie obrazu."""
        if self.busy:
            return
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, 'Importuj obraz jako podkład do szkicu', '', imagebg.FILTER + ';;Wszystkie pliki (*)')
        if not path:
            return
        self.run_operation('Wczytywanie obrazu', lambda: imagebg.load_file(path), lambda info: QTimer.singleShot(0, lambda: self._image_dialog_new(info)))      # okno po zakończeniu operacji (nie w jej wnętrzu)

    def _image_dialog_new(self, info):
        dialog = ImageDialog(self, info)
        if dialog.exec() != QDialog.Accepted:
            return
        self._image_plane_or_place(dict(kind='new', info=info, settings=dialog.values()))

    def image_settings(self, oid):
        """Zębatka przy obrazie w oknie Obiekty: to samo okno co po imporcie - tryb, płaszczyzna, rozmiar i przezroczystość."""
        body = self.document.get(oid)
        if self.busy or body is None or body.kind != 'image' or not imagebg.valid_info((body.meta or {}).get('image')):
            return
        if self.mode is not None:
            self.set_mode(None)
        meta = body.meta['image']
        info = dict(sha=meta['sha'], w=meta['w'], h=meta['h'], name=body.name)
        settings = dict(mode=meta['mode'], opacity=meta['opacity'], width=meta['width'], plane='keep')
        try:
            dialog = ImageDialog(self, info, settings, edit=True, title='Ustawienia obrazu')
        except kernel.CadError as exc:
            self.toast(str(exc))
            return
        if dialog.exec() != QDialog.Accepted:
            return
        self._image_plane_or_place(dict(kind='edit', id=oid, info=info, settings=dialog.values()))

    def _image_plane_or_place(self, job):
        plane = job['settings']['plane']
        if plane == 'pick':
            self.set_mode('plane')
            self._img_job = job
            self.tools['sketch'].setChecked(False)
            self.shape_bar.hide()
            self.hint('Obraz: wskaż płaszczyznę XY, XZ lub YZ albo płaską ścianę bryły, na której ma leżeć. Esc anuluje.')
            return
        self._image_apply(job, None if plane == 'keep' else plane)

    def _image_plane_picked(self, plane):
        job, self._img_job = self._img_job, None
        self.set_mode(None)
        self._image_apply(job, plane)

    def _image_apply(self, job, plane):
        s, info = job['settings'], job['info']
        edit = job['kind'] == 'edit'
        old = self.document.get(job['id']) if edit else None
        if edit and old is None:
            return
        if plane is None and old is not None:
            plane = imagebg.frame_of_meta(old.meta['image'])
        if plane is None:
            plane = 'XY'
        if s['mode'] == 'contour':
            self._image_contours(job, plane)
            return
        name = old.name if old is not None else info['name']
        try:
            if old is None:
                body = imagebg.make_body(name, info['sha'], info['w'], info['h'], plane, s['width'], s['mode'], s['opacity'])
            else:
                same_plane = job['settings']['plane'] == 'keep'
                body = imagebg.with_settings(old, mode=s['mode'], opacity=s['opacity'], width=s['width'], plane=None if same_plane else plane)
        except kernel.CadError as exc:
            self.toast(str(exc))
            return
        bodies = tuple(body if b.id == body.id else b for b in self.document.bodies) if old is not None else (*self.document.bodies, body)
        self.document.pending_label = f'Obraz: {name}' if old is None else f'Ustawienia obrazu: {name}'
        self.document.pending_icon = 'image'
        self.document.commit(bodies)
        self.selected = []
        self.refresh()
        self.toast('Obraz leży na płaszczyźnie jako podkład. Zaznaczysz go w oknie Obiekty (zębatka - ustawienia); Pomiary → Skaluj obraz ustawia skalę.', 7000)

    def _image_contours(self, job, plane):
        """Tryb „Obrys konturów”: zamknięte kontury obrazu jako szkice na płaszczyźnie (w tle); obraz zostaje tylko na życzenie."""
        s, info = job['settings'], job['info']
        old = self.document.get(job['id']) if job['kind'] == 'edit' else None
        name = (old.name if old is not None else info['name'])[:48]
        width = float(s['width'])
        center = None
        if old is not None:                       # obraz już leży na płaszczyźnie: kontury trafiają dokładnie pod niego
            meta = old.meta['image']
            frame = imagebg.frame_of_meta(meta)
            plane = frame

        def build():
            loops = imagebg.trace(info['sha'], s['threshold'], s['dark'], s['tolerance'], s['min_length'])
            if not loops:
                raise kernel.CadError('Nie znaleziono konturów - zmień próg albo ustaw „Ciemne linie na jasnym tle”.')
            wires = imagebg.contour_wires(plane, loops, (info['w'], info['h']), width, center)
            if not wires:
                raise kernel.CadError('Nie udało się zbudować szkiców z konturów obrazu.')
            folder = f'Obrys: {name}'[:60] if len(wires) > 1 else ''
            bodies = [Body(f'Obrys {name} {i + 1}', w, 'sketch', plane, folder=folder) for i, w in enumerate(wires)]
            if s['keep'] and old is None:
                bodies.append(imagebg.make_body(name, info['sha'], info['w'], info['h'], plane, width, 'orig', s['opacity']))
            return hist.prepared_many(bodies)

        def apply(bodies):
            keep = [b for b in self.document.bodies if not (old is not None and b.id == old.id and not s['keep'])]
            self.document.pending_label = f'Obrys konturów: {name}'
            self.document.pending_icon = 'sketch'
            self.document.commit((*keep, *bodies))
            self._tool_select([b.id for b in bodies if b.kind == 'sketch'], sketch=True)
            self.toast(f'Obrys konturów: {sum(b.kind == "sketch" for b in bodies)} szkiców na płaszczyźnie.', 6000)

        self.run_operation('Obrys konturów obrazu', build, apply, True)

    # ------------------------------------------------------------------ widok
    def _images_to_view(self, bodies):
        """Obrazy-podkłady idą do osobnej warstwy tekstur widoku (nie do listy brył: nie biorą udziału w wybieraniu, przyciąganiu
        i przekrojach); zwraca pozostałe obiekty."""
        images = [b for b in bodies if b.kind == 'image']
        if not images and not getattr(self.view, '_img_layers', None):
            return bodies
        shown = {*self.selected, self._obj_hover} if self._obj_hover else set(self.selected)
        self.view.set_images([(b.id, (b.meta or {}).get('image'), b.visible) for b in images], shown)
        return [b for b in bodies if b.kind != 'image']

    # ------------------------------------------------------------------ Pomiary → Skaluj obraz
    def _build_imgscale_panel(self):
        from .studio import _label
        self.isc_panel, lay = self._panel(312, 'Skaluj obraz', 'x_imgscale', 'Dopasowanie rozmiaru i położenia obrazu do szkicu', plain=True, scroll=True)
        help_ = _label('Dopasowuje obraz do szkicu: skala (i położenie) wynika z dwóch punktów wskazanych na obrazie i szkicu odniesienia.', 'help')
        help_.setWordWrap(True)
        lay.addWidget(help_)
        self.isc_step1 = ui.StepRow(1, 'x_image', 'Obraz', plain=True)
        lay.addWidget(self.isc_step1)
        self.isc_step2 = ui.StepRow(2, 'x_object', 'Szkic odniesienia', plain=True)
        lay.addWidget(self.isc_step2)
        self.isc_step3 = ui.StepRow(3, 'x_imgscale', 'Punkty na obrazie', plain=True)
        lay.addWidget(self.isc_step3)
        self.isc_rotate = QCheckBox('Obróć obraz do kierunku linii')
        self.isc_rotate.setChecked(True)
        self.isc_rotate.setToolTip('Dla szkicu z jednej linii: obraz obraca się tak, by odcinek na obrazie leżał wzdłuż linii.')
        lay.addWidget(self.isc_rotate)
        info = _label('1. Zaznacz obraz w oknie Obiekty (obrazów nie zaznacza się na polu roboczym).\n'
                      '2. Kliknij szkic odniesienia o znanym rozmiarze: linię (długość), okrąg (średnicę) albo dowolny kształt (obwiednię).\n'
                      '3. Na obrazie kliknij dwa punkty: linia - początek i koniec odcinka; okrąg - końce średnicy; inny kształt - lewy dolny '
                      'i prawy górny róg obwiedni. Obraz skaluje się i przesuwa tak, by punkty pokryły się ze szkicem (podgląd na żywo).', 'help')
        info.setWordWrap(True)
        lay.addWidget(info)
        self.isc_status = _label('', 'status')
        self.isc_status.setWordWrap(True)
        lay.addWidget(self.isc_status)
        self.isc_apply, _ = self._buttons(self.isc_panel.footer, 'Zastosuj', 'Zamknij', self.apply_imgscale, lambda: self.set_mode(None))
        self.isc_image = self.isc_sketch = self.isc_ref = None
        self.isc_points = []
        self.isc_fit = None

    def _imgscale_enter(self):
        self.isc_panel.show()
        self.view.setCursor(Qt.PointingHandCursor)
        self.isc_image = self.isc_sketch = self.isc_ref = self.isc_fit = None
        self.isc_points = []
        for i in self.selected:
            b = self.document.get(i)
            if b is not None and b.kind == 'image' and self.isc_image is None:
                self.isc_image = i
        self.selected = [self.isc_image] if self.isc_image else []
        self._imgscale_sync()
        self.hint('Skaluj obraz: zaznacz obraz w oknie Obiekty, kliknij szkic odniesienia, potem dwa punkty na obrazie. Enter zatwierdza, Esc zamyka.')

    def _imgscale_leave(self):
        self.view.clear_body_matrices()
        self.view.set_marker(None)
        self.isc_fit = None

    def imgscale_pick_image(self, oid):
        """Klik w obraz na liście Obiekty podczas narzędzia: wybiera obraz do skalowania."""
        body = self.document.get(oid)
        if body is None or body.kind != 'image':
            self.toast('Zaznacz obraz (pozycja z listy „Obrazy”).')
            return
        self.isc_image, self.isc_points, self.isc_fit = oid, [], None
        self.view.clear_body_matrices()
        self.selected = [oid]
        self._imgscale_sync()
        self.refresh()

    def _imgscale_frame(self):
        body = self.document.get(self.isc_image) if self.isc_image else None
        if body is None or not imagebg.valid_info((body.meta or {}).get('image')):
            return None, None
        return body, imagebg.frame_of_meta(body.meta['image'])

    def _imgscale_sync(self):
        body, _ = self._imgscale_frame()
        sketch = self.document.get(self.isc_sketch) if self.isc_sketch else None
        self.isc_step1.set_state('done' if body else 'active', body.name if body else 'Zaznacz obraz w oknie Obiekty')
        self.isc_step2.set_state('done' if sketch else ('active' if body else 'pending'),
                                 f'{sketch.name} ({self._imgscale_kind()})' if sketch else 'Kliknij szkic: linię, okrąg lub dowolny kształt')
        n = len(self.isc_points)
        self.isc_step3.set_state('done' if n >= 2 else ('active' if sketch else 'pending'), self._imgscale_points_text())
        line = bool(self.isc_ref) and self.isc_ref[0] == 'line'
        self.isc_rotate.setVisible(line)
        self.isc_status.setText('')
        if self.isc_fit is not None:
            self.isc_status.setText(f'Skala obrazu zmieni się {self.isc_fit[1]:.4g}×. Zastosuj / Enter zapisuje.')

    def _imgscale_kind(self):
        return {'line': 'linia', 'circle': 'okrąg', 'box': 'obwiednia'}.get(self.isc_ref[0], '') if self.isc_ref else ''

    def _imgscale_points_text(self):
        n = len(self.isc_points)
        if not self.isc_ref:
            return 'Najpierw wybierz szkic'
        kind = self.isc_ref[0]
        first, second = {'line': ('Kliknij początek odcinka na obrazie', 'Kliknij koniec odcinka na obrazie'),
                         'circle': ('Kliknij punkt okręgu na obrazie', 'Kliknij przeciwległy punkt średnicy'),
                         'box': ('Kliknij lewy dolny róg obiektu na obrazie', 'Kliknij prawy górny róg obiektu na obrazie')}[kind]
        return (first, second, 'Punkty wskazane')[min(n, 2)]

    def pick_imgscale(self, x, y):
        body, frame = self._imgscale_frame()
        if body is None:
            self.toast('Najpierw zaznacz obraz w oknie Obiekty.')
            return
        if self.isc_sketch is None or self.document.get(self.isc_sketch) is None:
            hit = self.view.nearest_edge(x, y, kinds=('sketch',))
            sketch = self.document.get(hit[0]) if hit else None
            if sketch is None or sketch.kind != 'sketch':
                self.toast('Kliknij szkic odniesienia (linię, okrąg lub dowolny kształt).')
                return
            try:
                self.isc_ref = imagebg.sketch_reference(sketch.shape, frame)
            except kernel.CadError as exc:
                self.toast(str(exc), 6000)
                return
            self.isc_sketch, self.isc_points, self.isc_fit = sketch.id, [], None
            self._imgscale_sync()
            return
        uv = self.view.plane_point(frame, x, y)
        if uv is None:
            return
        if len(self.isc_points) >= 2:
            self.isc_points, self.isc_fit = [], None
            self.view.clear_body_matrices()
        self.isc_points.append((float(uv[0]), float(uv[1])))
        self.view.set_marker(tuple(np.array(frame.origin, float) + np.array(frame.xdir, float) * uv[0] + np.array(frame.ydir, float) * uv[1]),
                             label=str(len(self.isc_points)))
        if len(self.isc_points) == 2:
            self._imgscale_preview()
        self._imgscale_sync()

    def imgscale_hover(self, x, y):
        if self.isc_image is not None and self.isc_sketch is None:
            self._hover_sketch(x, y)

    def _imgscale_preview(self):
        body, _ = self._imgscale_frame()
        if body is None or self.isc_ref is None or len(self.isc_points) < 2:
            return
        ref = self.isc_ref
        if ref[0] == 'line' and not self.isc_rotate.isChecked():
            ref = ('box', ref[1], ref[2])
        try:
            new, factor = imagebg.fit_to_points(body, ref, *self.isc_points)
        except kernel.CadError as exc:
            self.isc_status.setText(str(exc))
            self.isc_fit = None
            return
        self.isc_fit = (new, factor)
        m = imagebg.world_matrix(new.meta['image']) @ np.linalg.inv(imagebg.world_matrix(body.meta['image']))
        self.view.set_body_matrices({body.id: QMatrix4x4(*[float(c) for c in m.flatten()])})

    def apply_imgscale(self):
        if self.busy or self.mode != 'imgscale':
            return
        if self.isc_fit is None and len(self.isc_points) >= 2:
            self._imgscale_preview()
        if self.isc_fit is None:
            self.toast('Wybierz obraz, szkic odniesienia i wskaż dwa punkty na obrazie.')
            return
        new, factor = self.isc_fit
        self.view.clear_body_matrices()
        self.view.set_marker(None)
        self.document.pending_label = f'Skalowanie obrazu {factor:.4g}×'
        self.document.pending_icon = 'imgscale'
        self.document.commit(tuple(new if b.id == new.id else b for b in self.document.bodies))
        self.selected = []
        self.set_mode(None)
        self.toast(f'Obraz przeskalowany {factor:.4g}× i dopasowany do szkicu.', 5000)
