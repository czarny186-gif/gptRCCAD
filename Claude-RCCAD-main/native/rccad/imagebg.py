"""Obraz jako podkład do rysowania szkiców (Import → obraz, pozycja „Obrazy” w oknie Obiekty).

Obraz to obiekt typu 'image': cienka prostokątna ściana (dla przesuwania, obracania, historii i zapisu) z opisem w meta['image'];
same piksele leżą w magazynie `store` (skrót SHA-1 → PNG) i trafiają do pliku projektu jako images/<skrót>.png. Na polu roboczym
obraz jest jedną teksturą (GLImageItem) - nie bierze udziału w zaznaczaniu, przyciąganiu ani przekrojach, więc po ułożeniu
i przeskalowaniu jest zwykłym tłem i niczego nie przelicza.

Tryby: 'orig' (oryginał), 'gray' (odcienie szarości), 'contour' (obrys konturów - zamiast obrazu powstaje szkic).
Kontury: marching squares z interpolacją na szarości (numpy), wygładzenie i uproszczenie Douglasa-Peuckera."""
from __future__ import annotations

import hashlib
import re
from collections import OrderedDict
from pathlib import Path

import numpy as np

from . import kernel
from .kernel import CadError

MAX_SIDE = 2560                  # dłuższy bok zapisanego obrazu (px) - większe są pomniejszane; tekstura mieści się na każdej karcie
TRACE_SIDE = 1600                # dłuższy bok obrazu przy śledzeniu konturów (px)
MAX_BYTES = 40 * 1024 * 1024
MAX_CONTOURS = 4000
MODES = (('orig', 'Oryginał'), ('gray', 'Odcienie szarości'), ('contour', 'Obrys konturów'))
SHA = re.compile('[0-9a-f]{40}')
EXTENSIONS = ('png', 'jpg', 'jpeg', 'bmp', 'gif', 'webp', 'tif', 'tiff')
FILTER = 'Obrazy (' + ' '.join(f'*.{e}' for e in EXTENSIONS) + ')'

store: dict[str, bytes] = {}      # skrót -> bajty PNG (współdzielone przez wszystkie kroki historii i projekty)


def is_image_path(path):
    return Path(str(path)).suffix.lower().lstrip('.') in EXTENSIONS


def valid_info(info):
    """Czy opis obrazu z projektu jest kompletny i bezpieczny (dane z pliku nie są zaufane)."""
    try:
        if not isinstance(info, dict) or not SHA.fullmatch(str(info['sha'])) or info['mode'] not in ('orig', 'gray'):
            return False
        for key in ('center', 'u', 'v', 'n'):
            if len(info[key]) != 3 or not all(np.isfinite(float(c)) for c in info[key]):
                return False
        return (1 <= int(info['w']) <= 16384 and 1 <= int(info['h']) <= 16384 and 0 < float(info['width']) < 1e6 and 0 < float(info['height']) < 1e6
                and np.isfinite(float(info['opacity'])))
    except (KeyError, TypeError, ValueError):
        return False


def put(png: bytes) -> str:
    sha = hashlib.sha1(png).hexdigest()
    store.setdefault(sha, png)
    return sha


def load_file(path):
    """Wczytuje obraz dowolnego formatu obsługiwanego przez Qt (PNG, JPG, BMP, GIF, WEBP, TIFF), pomniejsza do MAX_SIDE i zapisuje
    w magazynie jako PNG. Zwraca opis: sha, w, h (px), name. Bezpieczne w wątku roboczym (tylko QImage)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage, QImageReader
    path = Path(path)
    if not path.is_file():
        raise CadError('Nie znaleziono pliku obrazu.')
    if path.stat().st_size > MAX_BYTES:
        raise CadError('Plik obrazu jest za duży (limit 40 MB).')
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise CadError('Nie można odczytać obrazu: ' + (reader.errorString() or 'nieobsługiwany format') + '.')
    return load_qimage(image, path.stem[:60] or 'Obraz')


def load_qimage(image, name='Obraz'):
    """To samo co load_file dla obrazu już w pamięci (np. ze schowka Windows): pomniejszenie do MAX_SIDE, zapis jako PNG w magazynie."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage
    if image is None or image.isNull():
        raise CadError('Schowek nie zawiera obrazu.')
    if max(image.width(), image.height()) > MAX_SIDE:
        image = image.scaled(MAX_SIDE, MAX_SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    image = image.convertToFormat(QImage.Format_RGBA8888)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, 'PNG')
    return dict(sha=put(bytes(data)), w=image.width(), h=image.height(), name=name)


def _decode(sha):
    from PySide6.QtGui import QImage
    png = store.get(sha)
    if png is None:
        raise CadError('Brak danych obrazu (plik projektu nie zawiera obrazu).')
    image = QImage.fromData(png, 'PNG')
    if image.isNull():
        raise CadError('Uszkodzony obraz w projekcie.')
    image = image.convertToFormat(QImage.Format_RGBA8888)
    w, h = image.width(), image.height()
    return np.frombuffer(image.constBits(), np.uint8, h * image.bytesPerLine()).reshape(h, image.bytesPerLine())[:, :w * 4].reshape(h, w, 4).copy()


_cache: OrderedDict = OrderedDict()


def pixels(sha):
    """Piksele RGBA (h, w, 4), wiersz 0 u góry. Pamięć podręczna na dwa ostatnie obrazy."""
    if sha in _cache:
        _cache.move_to_end(sha)
        return _cache[sha]
    data = _decode(sha)
    _cache[sha] = data
    while len(_cache) > 2:
        _cache.popitem(last=False)
    return data


def gray_of(rgba):
    """Jasność 0..255 (float32) z przezroczystością: przezroczysty piksel liczy się jako biały."""
    rgb = rgba[..., :3].astype(np.float32)
    luma = rgb[..., 0] * .299 + rgb[..., 1] * .587 + rgb[..., 2] * .114
    alpha = rgba[..., 3].astype(np.float32) / 255.0
    return luma * alpha + 255.0 * (1.0 - alpha)


def texture(sha, mode='orig', opacity=1.0):
    """Dane tekstury dla GLImageItem: (x, y, RGBA) uint8, y rośnie ku górze obrazu. Odcienie szarości i przezroczystość
    wchodzą do danych, więc rysowanie nie robi żadnych przeliczeń."""
    rgba = pixels(sha)
    if mode == 'gray':
        g = np.clip(gray_of(rgba), 0, 255).astype(np.uint8)
        out = np.dstack([g, g, g, rgba[..., 3]])
    else:
        out = rgba.copy()
    out[..., 3] = (out[..., 3].astype(np.float32) * float(np.clip(opacity, .05, 1.0))).astype(np.uint8)
    return np.ascontiguousarray(out[::-1].transpose(1, 0, 2))


def otsu(gray):
    """Próg Otsu (0..255) z histogramu jasności."""
    hist, _ = np.histogram(np.clip(gray, 0, 255), bins=256, range=(0, 256))
    total = hist.sum()
    if total == 0:
        return 128
    levels = np.arange(256)
    w0 = np.cumsum(hist)
    w1 = total - w0
    m0 = np.cumsum(hist * levels)
    mt = m0[-1]
    with np.errstate(divide='ignore', invalid='ignore'):
        between = (w0 * w1) * ((m0 / np.maximum(w0, 1)) - ((mt - m0) / np.maximum(w1, 1))) ** 2
    return int(np.argmax(between))


def auto_threshold(gray, dark=True):
    """Domyślny próg konturów: Otsu, a dla rysunku liniowego (jasne tło) przesunięty ku tłu - cienkie, rozmyte linie zostają ciągłe."""
    thr = otsu(gray)
    median = float(np.median(gray))
    if dark and median > 200:
        thr = thr + .75 * (median - thr)
    elif not dark and median < 55:
        thr = thr - .75 * (thr - median)
    return int(round(thr))


def mask_preview(sha, threshold, dark=True, size=360):
    """Podgląd progu do okna importu: czarno-biały obraz (QImage) pomniejszony do `size` px."""
    from PySide6.QtGui import QImage
    gray = gray_of(pixels(sha))
    step = max(1, int(np.ceil(max(gray.shape) / size)))
    g = gray[::step, ::step]
    ink = g < threshold if dark else g > threshold
    arr = np.where(ink, 20, 245).astype(np.uint8)
    arr = np.ascontiguousarray(arr)
    image = QImage(arr.data, arr.shape[1], arr.shape[0], arr.shape[1], QImage.Format_Grayscale8)
    return image.copy()


# --------------------------------------------------------------------------- kontury

def _case_tables():
    """Tablica marching squares: dla każdego z 16 przypadków orientowane odcinki (krawędź początkowa, krawędź końcowa);
    krawędzie komórki: 0 góra (poziomo), 1 prawa (pionowo), 2 dół (poziomo), 3 lewa (pionowo). Wnętrze zawsze po lewej stronie."""
    mid = {0: (.5, 0.0), 1: (1.0, .5), 2: (.5, 1.0), 3: (0.0, .5)}         # (x, y) środki krawędzi komórki
    corners = {'a': (0.0, 0.0), 'b': (1.0, 0.0), 'c': (1.0, 1.0), 'd': (0.0, 1.0)}
    pairs = {1: [(3, 2)], 2: [(2, 1)], 3: [(3, 1)], 4: [(0, 1)], 5: [(0, 1), (3, 2)], 6: [(0, 2)], 7: [(0, 3)], 8: [(0, 3)],
             9: [(0, 2)], 10: [(0, 3), (2, 1)], 11: [(0, 1)], 12: [(3, 1)], 13: [(2, 1)], 14: [(3, 2)]}
    out = {}
    for case, segments in pairs.items():
        state = {'a': bool(case & 8), 'b': bool(case & 4), 'c': bool(case & 2), 'd': bool(case & 1)}
        oriented = []
        for e0, e1 in segments:
            p, q = np.array(mid[e0]), np.array(mid[e1])
            m = (p + q) / 2
            name = min(corners, key=lambda k: float(np.hypot(*(np.array(corners[k]) - m))))      # najbliższy narożnik
            c = np.array(corners[name]) - p
            cross = float((q - p)[0] * c[1] - (q - p)[1] * c[0])
            inside_left = cross > 0 if state[name] else cross < 0       # wnętrze po stronie narożnika (albo po przeciwnej, gdy narożnik jest na zewnątrz)
            # w układzie ekranowym (y w dół) „po lewej” = cross < 0 dla narożnika wewnątrz; ujednolicamy: wnętrze po stronie cross > 0
            oriented.append((e0, e1) if inside_left else (e1, e0))
        out[case] = oriented
    return out


_TABLE = _case_tables()


def _loops(field):
    """Zamknięte pętle poziomicy field == 0 (wnętrze: field > 0) jako listy punktów (x, y) w pikselach (współrzędne
    środków pikseli). Pozycje na krawędziach siatki z interpolacją liniową."""
    f = np.pad(field.astype(np.float32), 1, constant_values=-1.0)
    h, w = f.shape
    ins = f > 0
    a, b, c, d = ins[:-1, :-1], ins[:-1, 1:], ins[1:, 1:], ins[1:, :-1]
    case = a * 8 + b * 4 + c * 2 + d * 1
    starts, ends = [], []
    ii, jj = np.mgrid[0:h - 1, 0:w - 1]
    # numer krawędzi siatki: poziome (między (i,j) i (i,j+1)) 0..h*w-1, pionowe (między (i,j) i (i+1,j)) h*w..2*h*w-1
    def edge_id(e, i, j):
        if e == 0:
            return i * w + j
        if e == 2:
            return (i + 1) * w + j
        if e == 3:
            return h * w + i * w + j
        return h * w + i * w + (j + 1)
    for k, segments in _TABLE.items():
        sel = case == k
        if not sel.any():
            continue
        i, j = ii[sel], jj[sel]
        for e0, e1 in segments:
            starts.append(edge_id(e0, i, j))
            ends.append(edge_id(e1, i, j))
    if not starts:
        return []
    starts, ends = np.concatenate(starts), np.concatenate(ends)
    if len(starts) > 4_000_000:
        raise CadError('Za dużo szczegółów w obrazie - zwiększ próg albo użyj mniejszego obrazu.')
    order = np.argsort(starts, kind='stable')
    sorted_starts = starts[order]
    pos = np.searchsorted(sorted_starts, ends)
    pos = np.clip(pos, 0, len(starts) - 1)
    ok = sorted_starts[pos] == ends
    nxt = np.where(ok, order[pos], -1)                          # następny odcinek (numer w tablicy starts / ends)
    # pozycje wierzchołków: krawędź -> punkt
    n_h = h * w

    def position(ids):
        horizontal = ids < n_h
        i = np.where(horizontal, ids // w, (ids - n_h) // w)
        j = np.where(horizontal, ids % w, (ids - n_h) % w)
        fa = f[i, j]
        fb = np.where(horizontal, f[i, np.minimum(j + 1, w - 1)], f[np.minimum(i + 1, h - 1), j])
        with np.errstate(divide='ignore', invalid='ignore'):
            t = np.clip(np.where(fa == fb, .5, fa / (fa - fb)), 0.0, 1.0)
        x = np.where(horizontal, j + t, j.astype(np.float32))
        y = np.where(horizontal, i.astype(np.float32), i + t)
        return x - 1.0, y - 1.0                                  # bez ramki dopełnienia
    px, py = position(starts)
    seen = np.zeros(len(starts), bool)
    loops = []
    nxt_list = nxt.tolist()
    for s in range(len(starts)):
        if seen[s]:
            continue
        chain, cur = [], s
        while cur != -1 and not seen[cur]:
            seen[cur] = True
            chain.append(cur)
            cur = nxt_list[cur]
        if cur == s and len(chain) >= 3:
            idx = np.array(chain)
            loops.append(np.column_stack([px[idx], py[idx]]).astype(np.float64))
    return loops


def _smooth(points, rounds=2):
    p = points
    for _ in range(rounds):
        p = (np.roll(p, 1, axis=0) + 2 * p + np.roll(p, -1, axis=0)) / 4.0
    return p


def _rdp(points, tolerance):
    """Douglas-Peucker dla otwartej łamanej (indeksy zachowanych punktów)."""
    n = len(points)
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi <= lo + 1:
            continue
        a, b = points[lo], points[hi]
        ab = b - a
        seg = points[lo + 1:hi]
        length = float(np.hypot(*ab))
        if length < 1e-12:
            dist = np.hypot(*(seg - a).T)
        else:
            dist = np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / length
        k = int(np.argmax(dist))
        if dist[k] > tolerance:
            mid = lo + 1 + k
            keep[mid] = True
            stack += [(lo, mid), (mid, hi)]
    return np.nonzero(keep)[0]


def simplify_loop(points, tolerance):
    """Uproszczenie zamkniętej pętli: dzielona w dwóch najdalszych punktach i upraszczana na obu połowach."""
    if len(points) < 4:
        return points
    far = int(np.argmax(np.hypot(*(points - points[0]).T)))
    first = points[:far + 1]
    second = np.vstack([points[far:], points[:1]])
    a = _rdp(first, tolerance)
    b = _rdp(second, tolerance)
    out = np.vstack([first[a][:-1], second[b][:-1]])
    return out if len(out) >= 3 else points


def soften_loop(points, smooth):
    """Wygładzenie zamkniętej pętli bez kurczenia (Taubin: krok do średniej sąsiadów, potem lekki krok z powrotem) - schodki
    po pikselach znikają, narożniki dostają łagodne zaokrąglenie. smooth 0..1: im więcej, tym bardziej miękki kontur."""
    p = np.asarray(points, float)
    n = len(p)
    if n < 8 or smooth <= 0:
        return p
    rounds = int(min(6 + 120 * float(smooth), max(2, n // 3)))
    for _ in range(rounds):
        p = p + .5 * ((np.roll(p, 1, axis=0) + np.roll(p, -1, axis=0)) / 2.0 - p)
        p = p - .53 * ((np.roll(p, 1, axis=0) + np.roll(p, -1, axis=0)) / 2.0 - p)
    return p


def resample_loop(points, spacing, minimum=8, maximum=360):
    """Zamknięta pętla przepróbkowana równomiernie co `spacing` (długość łuku): mało punktów, równe odstępy - gładka krzywa przez nie."""
    p = np.asarray(points, float)
    q = np.vstack([p, p[:1]])
    seg = np.hypot(*(q[1:] - q[:-1]).T)
    total = float(seg.sum())
    if total < 1e-9:
        return p
    count = int(np.clip(round(total / max(float(spacing), 1e-6)), minimum, maximum))
    at = np.concatenate([[0.0], np.cumsum(seg)])
    t = np.linspace(0, total, count, endpoint=False)
    return np.column_stack([np.interp(t, at, q[:, 0]), np.interp(t, at, q[:, 1])])


def _simple_polygon(poly):
    """Czy zamknięta łamana (N, 2) nie przecina samej siebie (odcinki nieprzylegające)."""
    a = poly
    b = np.roll(poly, -1, axis=0)
    n = len(a)
    d = b - a

    def cross(u, v):
        return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]

    for i in range(0, n, 256):
        j = np.arange(i, min(i + 256, n))
        da, db = d[j][:, None, :], d[None, :, :]
        ap = a[None, :, :] - a[j][:, None, :]
        den = cross(da, db)
        t = cross(ap, db) / np.where(den == 0, np.inf, den)
        u = cross(ap, da) / np.where(den == 0, np.inf, den)
        hit = (t > 1e-9) & (t < 1 - 1e-9) & (u > 1e-9) & (u < 1 - 1e-9)
        k = np.arange(n)[None, :]
        near = (np.abs(k - j[:, None]) <= 1) | (np.abs(k - j[:, None]) >= n - 1)
        if np.any(hit & ~near):
            return False
    return True


def _sample_curve(anchors):
    """Punkty na krzywej przez punkty kontrolne - taka, jaką zbuduje szkic."""
    try:
        wire = kernel.spline_loop('XY', [tuple(x) for x in anchors])
        edge = wire.Edges()[0]
        count = int(np.clip(len(anchors) * 6, 120, 900))
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        curve = BRepAdaptor_Curve(edge.wrapped)
        u0, u1 = curve.FirstParameter(), curve.LastParameter()
        out = []
        for i in range(count):
            v = curve.Value(u0 + (u1 - u0) * i / count)
            out.append((v.X(), v.Y()))
        return np.array(out)
    except Exception:
        return None


def _polylines_cross(a, b):
    """Czy dwie zamknięte łamane (N, 2) się przecinają."""
    if a[:, 0].max() < b[:, 0].min() or b[:, 0].max() < a[:, 0].min() or a[:, 1].max() < b[:, 1].min() or b[:, 1].max() < a[:, 1].min():
        return False
    p, d = a, np.roll(a, -1, axis=0) - a
    q, e = b, np.roll(b, -1, axis=0) - b
    cr = lambda u, v: u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    for i in range(0, len(p), 256):
        pp, dd = p[i:i + 256][:, None, :], d[i:i + 256][:, None, :]
        den = cr(dd, e[None])
        w = q[None] - pp
        t = cr(w, e[None]) / np.where(den == 0, np.inf, den)
        u = cr(w, dd) / np.where(den == 0, np.inf, den)
        if np.any((t > 0) & (t < 1) & (u > 0) & (u < 1)):
            return True
    return False


def _curve_fits(anchors, dense, limit):
    """Krzywa przez punkty kontrolne (taka, jaką zbuduje szkic): bez samoprzecięć i w granicy `limit` od oryginalnego konturu."""
    pts = _sample_curve(anchors)
    if pts is None or not _simple_polygon(pts):
        return False
    far = 0.0
    for i in range(0, len(pts), 200):
        chunk = pts[i:i + 200]
        far = max(far, float(np.sqrt(((chunk[:, None, :] - dense[None, ::2, :]) ** 2).sum(-1).min(axis=1)).max()))
    return far <= limit


def anchor_loop(points, tolerance, minimum=6, maximum=700):
    """Punkty kontrolne „jak ręcznie narysowane”: gęsto tylko tam, gdzie kształt się zakrzywia, rzadko na prostych i łagodnych łukach
    (Douglas-Peucker na wygładzonej pętli). Gładka krzywa przez nie musi być prosta (bez samoprzecięć) i wierna konturowi;
    jeśli nie jest, punktów robi się więcej, aż będzie (na końcu równomierne próbkowanie jak dawniej)."""
    p = np.asarray(points, float)
    tol = float(tolerance)
    diag = float(np.hypot(*(p.max(axis=0) - p.min(axis=0))))
    limit = float(np.clip(.015 * diag, .8, max(2.0, 3.5 * tol)))        # małe kształty (otwory, kropki) wierniej niż duże
    for _ in range(8):
        q = simplify_loop(p, tol)
        if len(q) > maximum:
            tol *= 1.4
            continue
        if len(q) >= minimum and _curve_fits(q, p, limit):
            return q
        tol *= .6
    return resample_loop(p, max(2.0, float(tolerance) * 2.5), 8, 360)


def trace(sha, threshold=None, dark=True, tolerance=1.2, min_length=12.0, smooth=0.0):
    """Kontury obrazu: lista (N, 2) punktów (x w prawo, y w dół, w pikselach obrazu zapisanego) zamkniętych pętli.
    threshold - próg jasności 0..255 (None: Otsu); dark - kontury ciemnych linii na jasnym tle (False: odwrotnie)."""
    gray = gray_of(pixels(sha))
    h, w = gray.shape
    k = max(1, int(np.ceil(max(h, w) / TRACE_SIDE)))
    if k > 1:
        hh, ww = (h // k) * k, (w // k) * k
        gray = gray[:hh, :ww].reshape(hh // k, k, ww // k, k).mean(axis=(1, 3))
    thr = auto_threshold(gray, dark) if threshold is None else float(threshold)
    field = (thr - gray) if dark else (gray - thr)
    out, fallbacks = [], []
    for loop in _loops(field):
        perimeter = float(np.hypot(*(np.roll(loop, -1, axis=0) - loop).T).sum())
        if perimeter < min_length:
            continue
        if smooth > 0:          # miękki kontur: wygładzenie bez kurczenia i równomierne punkty (przez nie przejdzie krzywa)
            loop = soften_loop(_smooth(loop), smooth)
            fine = resample_loop(loop, max(2.0, float(tolerance) * 2.5) / k)
            loop = anchor_loop(loop, max(1.0, float(tolerance) * 1.5) / k)
            fallbacks.append(((fine + .5) * k))
        else:
            loop = simplify_loop(_smooth(loop), max(.2, float(tolerance)))
            fallbacks.append(None)
        if len(loop) < 3:
            fallbacks.pop()
            continue
        # środek piksela (k > 1: blok k×k) -> współrzędne obrazu zapisanego, początek w lewym górnym rogu
        out.append((loop + .5) * k)
        if len(out) > MAX_CONTOURS:
            raise CadError(f'Za dużo konturów (> {MAX_CONTOURS}) - zwiększ „Pomijaj drobne kontury” albo próg.')
    return _keep_groups_simple(out, fallbacks) if smooth > 0 else out


def _keep_groups_simple(loops, fallbacks):
    """Uproszczone krzywe jednego konturu z jego otworami nie mogą się przecinać (cienkie szczeliny w obrazie): kontury takiej grupy wracają do
    gęstszego próbkowania."""
    try:
        groups = nest_loops(loops)
    except Exception:
        return loops
    curves = {}
    for outer, holes in groups:
        ids = [outer, *holes]
        for i in ids:
            if i not in curves:
                curves[i] = _sample_curve(loops[i])
        bad = any(curves[i] is None for i in ids) or any(_polylines_cross(curves[ids[a]], curves[ids[b]]) for a in range(len(ids)) for b in range(a + 1, len(ids)))
        if bad:
            for i in ids:
                if fallbacks[i] is not None:
                    loops[i] = fallbacks[i]
    return loops


def _inside(point, loop):
    """Czy punkt leży wewnątrz wielokąta (parzystość przecięć promienia)."""
    x, y = point
    xs, ys = np.asarray(loop, float)[:, 0], np.asarray(loop, float)[:, 1]
    x2, y2 = np.roll(xs, -1), np.roll(ys, -1)
    crosses = ((ys > y) != (y2 > y)) & (x < (x2 - xs) * (y - ys) / np.where(y2 == ys, 1e-12, y2 - ys) + xs)
    return bool(crosses.sum() % 2)


def nest_loops(loops):
    """Pętle zgrupowane według zagnieżdżenia: [(zewnętrzna, [otwory...])]. Litera „o” ma dwa kontury (obrys i wnętrze) - po wycięciu
    ma zostać pierścień, więc wnętrze (poziom nieparzysty) jest otworem zewnętrznego konturu, a nie osobnym wycięciem."""
    n = len(loops)
    area = []
    for lp in loops:
        a = np.asarray(lp, float)
        area.append(abs(float(np.dot(a[:, 0], np.roll(a[:, 1], -1)) - np.dot(a[:, 1], np.roll(a[:, 0], -1)))) / 2)
    parents = []
    for i in range(n):
        p = tuple(np.asarray(loops[i], float)[0])
        parents.append([j for j in range(n) if j != i and area[j] > area[i] and _inside(p, loops[j])])
    groups = {}
    for i in range(n):
        if len(parents[i]) % 2 == 0:
            groups.setdefault(i, [])
    for i in range(n):
        if len(parents[i]) % 2 == 1:
            owner = max(parents[i], key=lambda j: len(parents[j]))        # najbliższy zewnętrzny kontur (największa głębokość)
            groups.setdefault(owner, []).append(i)
    return [(i, holes) for i, holes in groups.items()]


def contour_wires(plane, loops, size_px, width_mm, center=None, spline=False):
    """Pętle konturów jako druty szkicu na płaszczyźnie: obraz o szerokości width_mm, środek obrazu w początku płaszczyzny
    (albo w punkcie `center` = (U, V) płaszczyzny). Kontury zagnieżdżone (wnętrza liter, otwory) trafiają do jednego szkicu
    z konturem zewnętrznym, żeby wycięcie / wyciągnięcie zostawiało pierścień, a nie wycinało też wnętrza."""
    w, h = size_px
    s = float(width_mm) / float(w)
    cu, cv = center or (0.0, 0.0)

    def build(loop):
        pts = [((x - w / 2.0) * s + cu, (h / 2.0 - y) * s + cv) for x, y in loop]
        try:
            if spline and len(pts) >= 6:
                return kernel.spline_loop(plane, pts)      # gładka krzywa zamknięta przez punkty
            return kernel.polyline(plane, pts, closed=True)
        except CadError:
            return None

    try:
        groups = nest_loops(loops)
    except Exception:
        groups = [(i, []) for i in range(len(loops))]
    wires = []
    for outer, holes in groups:
        main = build(loops[outer])
        if main is None:
            continue
        inner = [x for x in (build(loops[j]) for j in holes) if x is not None]
        wires.append(kernel.compound([main, *inner]) if inner else main)
    return wires


# --------------------------------------------------------------------------- obiekt „obraz”

def _unit(v):
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def rect_face(center, u, v, width, height):
    """Prostokątna ściana obrazu."""
    import cadquery as cq
    c, u, v = np.asarray(center, float), _unit(u), _unit(v)
    hw, hh = width / 2.0, height / 2.0
    pts = [c - u * hw - v * hh, c + u * hw - v * hh, c + u * hw + v * hh, c - u * hw + v * hh]
    wire = cq.Wire.assembleEdges([cq.Edge.makeLine(cq.Vector(*map(float, a)), cq.Vector(*map(float, b))) for a, b in zip(pts, pts[1:] + pts[:1])])
    return cq.Face.makeFromWires(wire)


def frame_vectors(plane):
    f = kernel.frame_of(plane)
    return np.array(f.origin, float), _unit(f.xdir), _unit(f.ydir), _unit(f.normal)


def image_meta(sha, w, h, mode, opacity, center, u, v, n, width, height):
    r = lambda a: [round(float(c), 9) for c in a]
    return dict(image=dict(sha=sha, w=int(w), h=int(h), mode=mode if mode in ('orig', 'gray') else 'orig', opacity=round(float(opacity), 3),
                           center=r(center), u=r(u), v=r(v), n=r(n), width=round(float(width), 6), height=round(float(height), 6)))


def frame_of_meta(info):
    """Płaszczyzna obrazu (kernel.Frame) ze środkiem obrazu jako początkiem."""
    u, n = _unit(info['u']), _unit(info['n'])
    u = _unit(u - n * float(u @ n))
    return kernel.Frame(tuple(float(c) for c in info['center']), tuple(float(c) for c in u), tuple(float(c) for c in n))


def make_body(name, sha, w, h, plane, width_mm, mode='orig', opacity=.7, center=None, ident=None):
    """Obiekt 'image' ułożony na płaszczyźnie: środek obrazu w początku płaszczyzny (albo w `center`), szerokość width_mm,
    wysokość z proporcji obrazu."""
    from .document import Body
    origin, u, v, n = frame_vectors(plane)
    c = origin if center is None else np.asarray(center, float)
    width = float(width_mm)
    height = width * h / w
    meta = image_meta(sha, w, h, mode, opacity, c, u, v, n, width, height)
    kwargs = {} if ident is None else dict(id=ident)
    frame = kernel.Frame(tuple(float(x) for x in c), tuple(float(x) for x in u), tuple(float(x) for x in n))
    return Body(name, rect_face(c, u, v, width, height), 'image', frame, meta=meta, **kwargs).prepared()


def with_settings(body, mode=None, opacity=None, width=None, plane=None, center=None):
    """Ten sam obraz z innymi ustawieniami (tryb, przezroczystość, szerokość, płaszczyzna)."""
    info = body.meta['image']
    c = np.array(info['center'], float) if center is None else np.asarray(center, float)
    u, v, n = np.array(info['u'], float), np.array(info['v'], float), np.array(info['n'], float)
    if plane is not None:
        origin, u, v, n = frame_vectors(plane)
        c = origin if center is None else c
    width = float(info['width'] if width is None else width)
    height = width * info['h'] / info['w']
    meta = image_meta(info['sha'], info['w'], info['h'], info['mode'] if mode is None else mode,
                      info['opacity'] if opacity is None else opacity, c, u, v, n, width, height)
    from dataclasses import replace
    frame = kernel.Frame(tuple(float(x) for x in c), tuple(float(x) for x in u), tuple(float(x) for x in n))
    return replace(body, shape=rect_face(c, u, v, width, height), plane=frame, meta=meta, mesh=None).prepared()


def placed_body(body, shape, matrix):
    """Obraz po sztywnym przesunięciu / obrocie (macierz 3x4): środek i osie obrazu podążają za kształtem."""
    from dataclasses import replace
    info = body.meta['image']
    m = np.eye(4)
    m[:3, :4] = np.asarray(matrix, float)[:3, :4]
    rot = m[:3, :3]
    c = m @ np.append(np.array(info['center'], float), 1.0)
    u, v, n = rot @ np.array(info['u'], float), rot @ np.array(info['v'], float), rot @ np.array(info['n'], float)
    meta = image_meta(info['sha'], info['w'], info['h'], info['mode'], info['opacity'], c[:3], u, v, n, info['width'], info['height'])
    frame = kernel.Frame(tuple(float(x) for x in c[:3]), tuple(float(x) for x in _unit(u)), tuple(float(x) for x in _unit(n)))
    return replace(body, shape=shape, plane=frame, meta=meta, mesh=body._placed_mesh(shape, matrix))


def world_matrix(info):
    """Macierz 4x4 (wiersze) przeliczająca piksele tekstury (x w prawo 0..w, y w górę 0..h, z = 0) na współrzędne modelu."""
    w, h = info['w'], info['h']
    u, v, n = np.array(info['u'], float), np.array(info['v'], float), np.array(info['n'], float)
    c = np.array(info['center'], float)
    corner = c - u * info['width'] / 2.0 - v * info['height'] / 2.0
    m = np.eye(4)
    m[:3, 0] = u * info['width'] / w
    m[:3, 1] = v * info['height'] / h
    m[:3, 2] = n
    m[:3, 3] = corner
    return m
