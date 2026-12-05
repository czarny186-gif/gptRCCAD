"""Obraz jako podkład do rysowania szkiców: Import → obraz, okno ustawień, pozycja „Obrazy” w oknie Obiekty (zębatka = ustawienia
obrazu).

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
                               QRadioButton, QSlider, QToolButton, QVBoxLayout, QWidget)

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
    return dict(mode='orig', opacity=.7, width=100.0, plane='pick', threshold=None, dark=True, tolerance=1.2, min_length=12.0, smooth=.7, keep=False)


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


def stepper(spin):
    """Pole liczbowe ze strzałkami [−] [pole] [+]: wbudowane strzałki QDoubleSpinBox znikają pod stylem programu i nie reagują."""
    spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(2)
    def button(text, direction):
        b = QToolButton()
        b.setText(text)
        b.setAutoRepeat(True)
        b.setAutoRepeatDelay(350)
        b.setAutoRepeatInterval(60)
        b.setCursor(Qt.PointingHandCursor)
        b.setFixedWidth(24)
        b.setToolTip('Zmniejsz' if direction < 0 else 'Zwiększ')
        b.clicked.connect(lambda _=False: spin.stepBy(direction))
        return b
    lay.addWidget(button('−', -1))
    lay.addWidget(spin, 1)
    lay.addWidget(button('+', 1))
    return box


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
        self.size_mm.setToolTip('Szerokość obrazu na polu roboczym; wysokość wynika z proporcji. Rozmiar zmienisz później narzędziem Skalowanie.')
        sizes.addWidget(stepper(self.size_mm))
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
        d.addWidget(stepper(self.tolerance))
        d.addWidget(QLabel('Pomijaj kontury krótsze niż'))
        self.min_length = QDoubleSpinBox()
        self.min_length.setRange(2.0, 2000.0)
        self.min_length.setDecimals(0)
        self.min_length.setSuffix(' px')
        self.min_length.setValue(float(s['min_length']))
        self.min_length.setToolTip('Drobne plamki i kropki krótsze niż ta długość nie tworzą szkiców.')
        d.addWidget(stepper(self.min_length))
        c.addLayout(d)
        g = QHBoxLayout()
        g.addWidget(QLabel('Gładkość'))
        self.smooth = QSlider(Qt.Horizontal)
        self.smooth.setRange(0, 100)
        self.smooth.setValue(int(round(float(s.get('smooth', .7)) * 100)))
        self.smooth.setToolTip('Miękkość obrysu: wyższa - linie płynne i zaokrąglone (krzywe zamiast łamanych), 0 - ostre odcinki jak w oryginale.')
        self.smooth_value = QLabel('')
        self.smooth_value.setMinimumWidth(40)
        self.smooth.valueChanged.connect(lambda v: self.smooth_value.setText('łamana' if v == 0 else f'{v}%'))
        self.smooth_value.setText('łamana' if self.smooth.value() == 0 else f'{self.smooth.value()}%')
        g.addWidget(self.smooth, 1)
        g.addWidget(self.smooth_value)
        c.addLayout(g)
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
        self.plane.setToolTip('Wskaż na polu roboczym - po OK klikasz płaszczyznę (XY, XZ, YZ albo płaską ścianę bryły), na której ma leżeć obraz. Przy kliknięciu ściany bryły obraz dopasowuje się do jej rozmiaru (mieści się w niej i leży na jej środku).')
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
                    min_length=float(self.min_length.value()), smooth=self.smooth.value() / 100.0, keep=self.keep.isChecked())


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

    def paste_system_image(self):
        """Ctrl+V / Wklej z obrazem skopiowanym poza programem (Windows): to samo okno ustawień co przy imporcie, potem wskazanie płaszczyzny.
        Zwraca True, gdy w schowku był obraz (albo plik obrazu) i import ruszył."""
        from PySide6.QtWidgets import QApplication
        mime = QApplication.clipboard().mimeData()
        if mime is None or self.busy:
            return False
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile() and imagebg.is_image_path(url.toLocalFile()):          # plik obrazu skopiowany w Eksploratorze
                    self.import_image(url.toLocalFile())
                    return True
        if mime.hasImage():
            image = QImage(QApplication.clipboard().image())
            if not image.isNull():
                self.run_operation('Wczytywanie obrazu', lambda: imagebg.load_qimage(image, 'Wklejony obraz'),
                                   lambda info: QTimer.singleShot(0, lambda: self._image_dialog_new(info)))
                return True
        return False

    def system_has_image(self):
        from PySide6.QtWidgets import QApplication
        mime = QApplication.clipboard().mimeData()
        if mime is None:
            return False
        return bool(mime.hasImage() or (mime.hasUrls() and any(u.isLocalFile() and imagebg.is_image_path(u.toLocalFile()) for u in mime.urls())))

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

    def _image_plane_picked(self, plane, face=None):
        job, self._img_job = self._img_job, None
        self.set_mode(None)
        fitted = self._image_fit_to_face(job, plane, face)
        if fitted is not None:
            job['settings'] = dict(job['settings'], width=fitted[0])
            job['center'] = fitted[1]
            job['center_uv'] = fitted[4]                 # środek w układzie płaszczyzny (konturów) - obok punktu 3D (obiekt „obraz”)
            self.toast(f'Obraz dopasowany do ściany: {fitted[0]:.1f} × {fitted[0] * job["info"]["h"] / job["info"]["w"]:.1f} mm '
                       f'(ściana {fitted[2]:.1f} × {fitted[3]:.1f} mm).', 6000)
        self._image_apply(job, plane)

    @staticmethod
    def _image_fit_to_face(job, plane, face):
        """Szerokość i środek obrazu tak, by cały obraz (z zachowaniem proporcji) mieścił się w prostokącie opisanym na klikniętej,
        płaskiej ścianie i leżał na jego środku. None - nie kliknięto ściany bryły (płaszczyzna XY / XZ / YZ)."""
        if face is None or not kernel.is_planar_face(face):
            return None
        try:
            origin, u, v, _n = imagebg.frame_vectors(plane)
            pts = []
            for wire in [face.outerWire()]:
                for edge in wire.Edges():
                    pts += [edge.positionAt(t).toTuple() for t in np.linspace(0.0, 1.0, 25)]
            q = np.asarray(pts, float) - np.asarray(origin, float)
            a, b = q @ np.asarray(u, float), q @ np.asarray(v, float)
            fw, fh = float(a.max() - a.min()), float(b.max() - b.min())
            if fw < 1e-6 or fh < 1e-6:
                return None
            info = job['info']
            width = min(fw, fh * info['w'] / info['h'])
            center = np.asarray(origin, float) + np.asarray(u, float) * float(a.min() + a.max()) / 2 + np.asarray(v, float) * float(b.min() + b.max()) / 2
            return float(width), [float(c) for c in center], fw, fh, (float(a.min() + a.max()) / 2, float(b.min() + b.max()) / 2)
        except Exception:
            return None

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
                body = imagebg.make_body(name, info['sha'], info['w'], info['h'], plane, s['width'], s['mode'], s['opacity'], center=job.get('center'))
            else:
                same_plane = job['settings']['plane'] == 'keep'
                body = imagebg.with_settings(old, mode=s['mode'], opacity=s['opacity'], width=s['width'], plane=None if same_plane else plane, center=job.get('center'))
        except kernel.CadError as exc:
            self.toast(str(exc))
            return
        bodies = tuple(body if b.id == body.id else b for b in self.document.bodies) if old is not None else (*self.document.bodies, body)
        self.document.pending_label = f'Obraz: {name}' if old is None else f'Ustawienia obrazu: {name}'
        self.document.pending_icon = 'image'
        self.document.commit(bodies)
        self.selected = []
        self.refresh()
        self.toast('Obraz leży na płaszczyźnie jako podkład. Zaznaczysz go w oknie Obiekty (zębatka - ustawienia) ; rozmiar zmienia Skalowanie.', 7000)

    def _image_contours(self, job, plane):
        """Tryb „Obrys konturów”: zamknięte kontury obrazu jako szkice na płaszczyźnie (w tle); obraz zostaje tylko na życzenie."""
        s, info = job['settings'], job['info']
        old = self.document.get(job['id']) if job['kind'] == 'edit' else None
        name = (old.name if old is not None else info['name'])[:48]
        width = float(s['width'])
        center = job.get('center')
        center_uv = job.get('center_uv')
        if old is not None:                       # obraz już leży na płaszczyźnie: kontury trafiają dokładnie pod niego
            meta = old.meta['image']
            frame = imagebg.frame_of_meta(meta)
            plane = frame

        def build():
            loops = imagebg.trace(info['sha'], s['threshold'], s['dark'], s['tolerance'], s['min_length'], float(s.get('smooth', 0.0)))
            if not loops:
                raise kernel.CadError('Nie znaleziono konturów - zmień próg albo ustaw „Ciemne linie na jasnym tle”.')
            wires = imagebg.contour_wires(plane, loops, (info['w'], info['h']), width, center_uv, spline=float(s.get('smooth', 0.0)) > 0)
            if not wires:
                raise kernel.CadError('Nie udało się zbudować szkiców z konturów obrazu.')
            folder = f'Obrys: {name}'[:60] if len(wires) > 1 else ''
            bodies = [Body(f'Obrys {name} {i + 1}', w, 'sketch', plane, folder=folder) for i, w in enumerate(wires)]
            if s['keep'] and old is None:
                bodies.append(imagebg.make_body(name, info['sha'], info['w'], info['h'], plane, width, 'orig', s['opacity'], center=center))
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
