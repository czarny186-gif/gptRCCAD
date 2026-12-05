"""Ikony operacji rysowane wektorowo (QPainter) — kolorowe, czytelne piktogramy w panelach narzędzi."""
from __future__ import annotations
import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QBrush, QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

BLUE = '#2f87e8'
BLUE_SOFT = '#cfe4fb'
ORANGE = '#f09a22'
GREEN = '#2fa56d'
RED = '#e5484d'
INK = '#40586f'
PALE = '#e6edf5'


def _rounded(x, y, w, h, r=4):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def _circle(cx, cy, r):
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), r, r)
    return path


def _draw_drawing(p, which, ink, acc, soft, pen):
    """Ikony rysunku technicznego: arkusz z rzutem i wymiarem (auto = z iskrą)."""
    p.setBrush(soft); p.setPen(pen(ink, 2.4))
    p.drawRoundedRect(QRectF(7, 6, 34, 36), 3, 3)
    p.setBrush(Qt.NoBrush); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(13, 13, 13, 11))
    p.setPen(pen(ink, 1.8)); p.drawLine(QPointF(30, 13), QPointF(35, 13)); p.drawLine(QPointF(30, 24), QPointF(35, 24))
    p.setPen(pen(acc, 2.4)); p.drawLine(QPointF(33, 14), QPointF(33, 23))
    p.drawLine(QPointF(13, 31), QPointF(26, 31)); p.drawLine(QPointF(13, 28), QPointF(13, 34)); p.drawLine(QPointF(26, 28), QPointF(26, 34))
    if which == 'autodrawing':
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(36, 28), QPointF(38.5, 34), QPointF(45, 36.5), QPointF(38.5, 39), QPointF(36, 46), QPointF(33.5, 39), QPointF(27, 36.5), QPointF(33.5, 34)]))


def _draw_datum(p, which, ink, acc, soft, pen):
    """Sposób mierzenia długości kołnierza: płyta bazowa, gięcie i nowy kołnierz z wymiarem długości (pomarańczowy)
    od odniesienia (przerywane linie): prosta część / przecięcie zewnętrznych lub wewnętrznych powierzchni / styczna do zagięcia."""
    import numpy as np
    alpha = math.radians(120.0 if which == 'tangent' else (90.0 if which in ('outer', 'inner') else 60.0))
    t, r, L, base = 4.0, 4.0, 22.0, 20.0
    d = np.array([-math.cos(alpha), math.sin(alpha)])
    C = np.array([0.0, t + r])
    u = lambda phi: np.array([-math.sin(phi), -math.cos(phi)])
    Ti, To = C + r * u(alpha), C + (r + t) * u(alpha)
    Ei, Eo = Ti + L * d, To + L * d
    out_n = (To - Ti) / t                       # od wnętrza gięcia na zewnątrz, prostopadle do kołnierza
    if which == 'outer':
        start, end, side = To - (r + t) * math.tan(alpha / 2) * d, Eo, out_n
    elif which == 'inner':
        start, end, side = Ti - r * math.tan(alpha / 2) * d, Ei, -out_n
    elif which == 'tangent':
        start, end, side = To - (r + t) * d, Eo, out_n
    else:
        start, end, side = To, Eo, out_n
    a = start + 5.0 * side
    b = a + float((end - start) @ d) * d
    pts = [np.array([base, 0.0]), np.array([base, t]), Ei, Eo, start, a, b, np.array([0.0, 0.0])]
    lo, hi = np.min(pts, axis=0) - 1.5, np.max(pts, axis=0) + 1.5
    k = 42.0 / max(hi - lo)
    cx, cy = (lo + hi) / 2
    Q = lambda v: QPointF(float(24.0 + (v[0] - cx) * k), float(24.0 - (v[1] - cy) * k))
    # płyta bazowa
    p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 1.8))
    p.drawPolygon(QPolygonF([Q((0, 0)), Q((base, 0)), Q((base, t)), Q((0, t))]))
    # gięcie i nowy kołnierz
    path = QPainterPath(Q((0, t)))
    for phi in np.linspace(0, alpha, 12)[1:]:
        path.lineTo(Q(C + r * u(phi)))
    path.lineTo(Q(Ei)); path.lineTo(Q(Eo))
    for phi in np.linspace(alpha, 0, 12):
        path.lineTo(Q(C + (r + t) * u(phi)))
    path.closeSubpath()
    p.setBrush(soft); p.setPen(pen(ink, 1.8)); p.drawPath(path)
    # odniesienie (przerywane)
    dash = pen(acc, 1.4); dash.setStyle(Qt.DashLine); dash.setDashPattern([2.2, 1.6]); p.setPen(dash); p.setBrush(Qt.NoBrush)
    if which in ('outer', 'inner'):
        y = 0.0 if which == 'outer' else t
        p.drawLine(Q((base, y)), Q((start[0] - 1.5, y)))
        p.drawLine(Q(start - 1.5 * d), Q(end))
    elif which == 'tangent':
        p.drawLine(Q(start - 2.0 * side), Q(a + 1.5 * side))
    else:
        p.drawLine(Q(start - 1.0 * side), Q(a + 1.5 * side))
    p.setPen(pen(acc, 1.2)); p.drawLine(Q(end), Q(b + 1.5 * side))
    # wymiar długości: równoległy do kołnierza
    p.setPen(pen(acc, 2.0)); p.drawLine(Q(a), Q(b))
    p.setBrush(QColor(acc)); p.setPen(Qt.NoPen)
    for tip, back in ((a, d), (b, -d)):
        across = np.array([-back[1], back[0]])
        p.drawPolygon(QPolygonF([Q(tip), Q(tip + 3.4 * back + 1.6 * across), Q(tip + 3.4 * back - 1.6 * across)]))


def _draw_section(p,ink,acc,soft,pen):
    p.setPen(pen(ink,1.8));p.setBrush(soft)
    p.drawPolygon(QPolygonF([QPointF(8,16),QPointF(24,7),QPointF(40,16),QPointF(40,35),QPointF(24,43),QPointF(8,35)]))
    p.drawLine(QPointF(24,25),QPointF(24,43));p.drawLine(QPointF(8,16),QPointF(24,25));p.drawLine(QPointF(24,25),QPointF(40,16))
    p.setPen(pen(acc,2));p.setBrush(QColor(240,154,34,85))
    p.drawPolygon(QPolygonF([QPointF(4,24),QPointF(25,13),QPointF(44,24),QPointF(23,35)]))
    p.setPen(pen(acc,1.1))
    for x in (12,19,26,33):p.drawLine(QPointF(x,26),QPointF(x+6,20))


def _gear(p, cx, cy, r, color, pen, fill):
    """Mała zębatka (ustawienia): koło z sześcioma zębami i otworem."""
    path = QPainterPath()
    teeth = 6
    for i in range(teeth * 2):
        a0 = math.pi * i / teeth
        rr = r if i % 2 == 0 else r * 0.72
        for a in (a0 - math.pi / teeth * 0.45, a0 + math.pi / teeth * 0.45):
            pt = QPointF(cx + rr * math.cos(a), cy + rr * math.sin(a))
            path.lineTo(pt) if path.elementCount() else path.moveTo(pt)
    path.closeSubpath()
    hole = QPainterPath(); hole.addEllipse(QPointF(cx, cy), r * 0.32, r * 0.32)
    p.setBrush(fill); p.setPen(pen(color, 1.6)); p.drawPath(path.subtracted(hole))


def _draw_sheet_ops(p, which, ink, acc, soft, pen):
    """Ikony blachy (pasek narzędzi i nagłówki okienek):
    sheet - pełny klocek zamienia się (strzałka) w cienką blachę z gięciem,
    rules - narożnik pudełka z góry: dwa kołnierze, szczelina i wycięcie w narożniku oraz zębatka (ustawienia),
    hem - blacha z boku, której koniec zawija się o 180° nad siebie, ze strzałką wokół zagięcia."""
    if which == 'sheet':
        p.setBrush(soft); p.setPen(pen(ink, 2.2))
        p.drawPolygon(QPolygonF([QPointF(4, 20), QPointF(10, 14), QPointF(20, 14), QPointF(14, 20)]))
        p.drawPolygon(QPolygonF([QPointF(14, 20), QPointF(20, 14), QPointF(20, 32), QPointF(14, 38)]))
        p.drawRect(QRectF(4, 20, 10, 18))
        p.setPen(pen(acc, 2.6)); p.drawLine(QPointF(22, 27), QPointF(29, 27))
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(32, 27), QPointF(27, 23), QPointF(27, 31)]))
        sheet = QPainterPath(); sheet.moveTo(30, 39); sheet.lineTo(39, 39); sheet.arcTo(QRectF(33, 30, 9, 9), 270, 90)
        sheet.lineTo(42, 14); sheet.lineTo(44.5, 14); sheet.lineTo(44.5, 34.5); sheet.arcTo(QRectF(30.5, 27.5, 14, 14), 0, -90)
        sheet.lineTo(30, 41.5); sheet.closeSubpath()
        p.setBrush(soft); p.setPen(pen(ink, 1.8)); p.drawPath(sheet)
    elif which == 'rules':
        p.setBrush(soft); p.setPen(pen(ink, 2.2))
        p.drawRect(QRectF(5, 17, 27, 26))                       # dno
        p.drawRect(QRectF(5, 7, 25, 8))                         # kołnierz górny
        p.drawRect(QRectF(34, 19, 8, 24))                       # kołnierz prawy
        dash = pen(acc, 1.8); dash.setStyle(Qt.DashLine); dash.setDashPattern([1.6, 1.4]); p.setPen(dash)
        p.drawLine(QPointF(30, 15), QPointF(34, 19))            # szczelina / ukos w narożniku
        p.setBrush(Qt.NoBrush); p.setPen(pen(acc, 2.2)); p.drawEllipse(QPointF(32, 17), 3.0, 3.0)    # wycięcie w narożniku
        _gear(p, 40, 9, 6.5, acc, pen, QColor('#ffffff') if soft.alpha() == 255 else QColor(255, 255, 255, 70))
    elif which == 'hem':
        body = QPainterPath()
        body.moveTo(4, 33); body.lineTo(33, 33)
        body.arcTo(QRectF(29, 27, 8, 6), 270, 180)              # wewnętrzna strona zagięcia (szczelina)
        body.lineTo(14, 27); body.lineTo(14, 22); body.lineTo(33, 22)
        body.arcTo(QRectF(22.5, 22, 21, 16), 90, -180)          # zewnętrzna strona zagięcia
        body.lineTo(4, 38); body.closeSubpath()
        p.setBrush(soft); p.setPen(pen(ink, 2.0)); p.drawPath(body)
        p.setBrush(Qt.NoBrush); p.setPen(pen(acc, 2.6))
        p.drawArc(QRectF(19, 12, 30, 30), -70 * 16, 160 * 16)
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(26, 12.5), QPointF(33, 8.5), QPointF(33, 16.5)]))


def _draw_mate(p, which, ink, acc, soft, pen, active=None):
    """Dopasowanie: klocek nad podstawą, wybrane ściany (pomarańczowa przesuwana, zielona docelowa) i strzałka zbliżenia.
    Wyrównanie: niski i wysoki klocek, strzałka podnosząca niższy do przerywanej linii wierzchu wyższego."""
    green = active or GREEN
    if which == 'mate':
        p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(15, 5, 18, 13))
        p.setBrush(soft); p.drawRect(QRectF(6, 32, 36, 11))
        p.setPen(pen(acc, 3.0)); p.drawLine(QPointF(15, 18), QPointF(33, 18))
        p.setPen(pen(green, 3.0)); p.drawLine(QPointF(15, 32), QPointF(33, 32))
        p.setPen(pen(acc, 2.4)); p.drawLine(QPointF(24, 20), QPointF(24, 28))
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(24, 30), QPointF(20, 25), QPointF(28, 25)]))
    else:
        dash = pen(green, 2.0); dash.setStyle(Qt.DashLine); dash.setDashPattern([2.2, 1.6]); p.setPen(dash); p.drawLine(QPointF(4, 9), QPointF(44, 9))
        p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(27, 9, 14, 33)); p.drawRect(QRectF(7, 24, 14, 18))
        p.setPen(pen(green, 3.0)); p.drawLine(QPointF(27, 9), QPointF(41, 9))
        p.setPen(pen(acc, 3.0)); p.drawLine(QPointF(7, 24), QPointF(21, 24))
        p.setPen(pen(acc, 2.4)); p.drawLine(QPointF(14, 21), QPointF(14, 14))
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(14, 10), QPointF(10, 16), QPointF(18, 16)]))


def _draw_sheet_drawing(p, ink, acc, soft, pen):
    """Rysunek blachy do gięcia: arkusz z rozwinięciem, linie gięcia (ciągła i przerywana) i wymiar między nimi."""
    p.setBrush(soft); p.setPen(pen(ink, 2.4))
    p.drawRoundedRect(QRectF(5, 6, 38, 36), 3, 3)
    p.setBrush(QColor('#ffffff')); p.setPen(pen(ink, 2.0)); p.drawRect(QRectF(11, 12, 26, 18))
    p.setPen(pen(acc, 2.0)); p.drawLine(QPointF(18, 12), QPointF(18, 30))
    pn = pen(acc, 2.0); pn.setStyle(Qt.DashLine); pn.setDashPattern([2.0, 1.5]); p.setPen(pn); p.drawLine(QPointF(30, 12), QPointF(30, 30))
    p.setPen(pen(ink, 1.6)); p.drawLine(QPointF(18, 36), QPointF(30, 36)); p.drawLine(QPointF(18, 33), QPointF(18, 39)); p.drawLine(QPointF(30, 33), QPointF(30, 39))


def _draw_measure(p, which, ink, acc, soft, pen):
    """Ikony narzędzi pomiarowych (wspólne dla paska i nagłówków paneli)."""
    p.setBrush(Qt.NoBrush)
    if which == 'mdist':
        p.setPen(pen(ink, 2.6)); p.drawLine(QPointF(8, 12), QPointF(8, 36)); p.drawLine(QPointF(40, 12), QPointF(40, 36))
        p.setPen(pen(acc, 3.0)); p.drawLine(QPointF(10, 24), QPointF(38, 24))
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(9, 24), QPointF(17, 19), QPointF(17, 29)])); p.drawPolygon(QPolygonF([QPointF(39, 24), QPointF(31, 19), QPointF(31, 29)]))
    elif which == 'mangle':
        p.setPen(pen(ink, 2.8)); p.drawLine(QPointF(8, 38), QPointF(42, 38)); p.drawLine(QPointF(8, 38), QPointF(34, 9))
        p.setPen(pen(acc, 3.0)); p.drawArc(QRectF(-8, 22, 32, 32), 0, 49 * 16)
    elif which == 'mrad':
        p.setBrush(soft); p.setPen(pen(ink, 2.6)); p.drawEllipse(QPointF(24, 24), 16, 16)
        p.setPen(pen(acc, 3.0)); p.drawLine(QPointF(24, 24), QPointF(35.5, 12.5))
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 24), 3.4, 3.4)
    elif which == 'mprops':
        top = QPainterPath(); top.moveTo(22, 6); top.lineTo(38, 13); top.lineTo(22, 20); top.lineTo(6, 13); top.closeSubpath()
        left = QPainterPath(); left.moveTo(6, 13); left.lineTo(22, 20); left.lineTo(22, 38); left.lineTo(6, 31); left.closeSubpath()
        right = QPainterPath(); right.moveTo(38, 13); right.lineTo(22, 20); right.lineTo(22, 38); right.lineTo(38, 31); right.closeSubpath()
        p.setPen(pen(ink, 2.4)); p.setBrush(soft); p.drawPath(left); p.setBrush(Qt.NoBrush); p.drawPath(right); p.setBrush(soft); p.drawPath(top)
        p.setBrush(QColor('#ffffff')); p.setPen(pen(acc, 2.6)); p.drawEllipse(QPointF(37, 36), 8.5, 8.5)
        p.setPen(pen(acc, 3.0)); p.drawLine(QPointF(37, 36), QPointF(37, 41)); p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(37, 31.5), 1.9, 1.9)


def _poly_path(points):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(*q) for q in points]))
    path.closeSubpath()
    return path


def _draw_split(p, kind, pen):
    """Przetnij bryłę: ikony metod cięcia (płaszczyzna, ściana, szkic, bryła) i wyboru zachowanych części."""
    soft, blue, green = QColor(BLUE_SOFT), BLUE, GREEN
    cube = lambda: (p.setBrush(soft), p.setPen(pen(blue, 2.2)),
                    p.drawPolygon(QPolygonF([QPointF(8, 18), QPointF(22, 10), QPointF(40, 14), QPointF(40, 34), QPointF(26, 42), QPointF(8, 38)])),
                    p.setPen(pen(blue, 1.6)), p.drawPolyline(QPolygonF([QPointF(8, 18), QPointF(26, 22), QPointF(40, 14)])), p.drawLine(QPointF(26, 22), QPointF(26, 42)))
    if kind == 'x_split':
        p.setBrush(soft); p.setPen(pen(blue, 2.4))
        p.drawPath(_poly_path([(5, 13), (21, 13), (17, 41), (5, 41)]))
        p.drawPath(_poly_path([(27, 13), (43, 13), (43, 41), (23, 41)]))
        p.setPen(pen(ORANGE, 3.0)); p.drawLine(QPointF(25.5, 4), QPointF(19.5, 46))
    elif kind == 'sp_plane':
        cube()
        p.setBrush(QColor(47, 165, 109, 70)); p.setPen(pen(green, 2.2))
        p.drawPolygon(QPolygonF([QPointF(2, 26), QPointF(18, 18), QPointF(46, 23), QPointF(30, 31)]))
    elif kind == 'sp_face':
        cube()
        p.setBrush(QColor('#d6f1e3')); p.setPen(pen(green, 2.2))
        p.drawPolygon(QPolygonF([QPointF(26, 22), QPointF(40, 14), QPointF(40, 34), QPointF(26, 42)]))
        dash = pen(ORANGE, 2.0); dash.setStyle(Qt.DashLine); p.setPen(dash); p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF([QPointF(17, 20), QPointF(31, 12), QPointF(31, 32), QPointF(17, 40)]))
    elif kind == 'sp_sketch':
        cube()
        p.setPen(pen(ORANGE, 2.8)); p.setBrush(Qt.NoBrush)
        path = QPainterPath(); path.moveTo(9, 12); path.cubicTo(18, 4, 26, 22, 39, 9); p.drawPath(path)
        dash = pen(ORANGE, 1.6); dash.setStyle(Qt.DashLine); p.setPen(dash)
        for x, y in ((9, 12), (24, 13.5), (39, 9)):
            p.drawLine(QPointF(x, y), QPointF(x, y + 30))
    elif kind == 'sp_body':
        cube()
        p.setBrush(QColor(47, 165, 109, 90)); p.setPen(pen(green, 2.2)); p.drawEllipse(QPointF(33, 24), 11, 11)
    elif kind in ('sp_both', 'sp_side1', 'sp_side2'):
        top, bottom = _poly_path([(8, 8), (40, 8), (40, 21), (8, 21)]), _poly_path([(8, 27), (40, 27), (40, 40), (8, 40)])
        for path, kept, (c_fill, c_edge) in ((top, kind != 'sp_side2', ('#d6f1e3', green)), (bottom, kind != 'sp_side1', ('#fde3c2', ORANGE))):
            if kept:
                p.setBrush(QColor(c_fill)); p.setPen(pen(c_edge, 2.4))
            else:
                dash = pen('#9fb4c8', 1.8); dash.setStyle(Qt.DashLine); p.setBrush(Qt.NoBrush); p.setPen(dash)
            p.drawPath(path)
        p.setPen(pen('#8a63d2', 2.6)); p.drawLine(QPointF(3, 24), QPointF(45, 24))
        if kind != 'sp_both':
            y0, y1 = (24, 13) if kind == 'sp_side1' else (24, 35)
            arrow = green if kind == 'sp_side1' else ORANGE
            p.setPen(pen(arrow, 2.4)); p.drawLine(QPointF(44, y0), QPointF(44, y1))
            p.setBrush(QColor(arrow)); p.setPen(Qt.NoPen)
            d = -1 if kind == 'sp_side1' else 1
            p.drawPolygon(QPolygonF([QPointF(44, y1 + d * 4), QPointF(40.5, y1), QPointF(47.5, y1)]))
    elif kind in ('sp_xy', 'sp_xz', 'sp_yz'):
        color = {'sp_xy': '#4a8fe0', 'sp_xz': '#3aa77a', 'sp_yz': '#df5a5e'}[kind]
        pts = {'sp_xy': [(4, 30), (20, 22), (44, 26), (28, 34)], 'sp_xz': [(10, 8), (34, 12), (34, 40), (10, 36)],
               'sp_yz': [(14, 12), (30, 4), (30, 34), (14, 42)]}[kind]
        c = QColor(color); c.setAlpha(60)
        p.setBrush(c); p.setPen(pen(color, 2.4)); p.drawPolygon(QPolygonF([QPointF(*q) for q in pts]))
        f = p.font(); f.setPixelSize(12); f.setBold(True); p.setFont(f); p.setPen(QColor(color))
        p.drawText(QRectF(26, 34, 22, 14), Qt.AlignCenter, kind[3:].upper())


def _draw_color(p, ink, acc, pen):
    """Ikona koloru: siatka 2 x 2 kolorowych kwadracików, jeden (pomarańczowy) wybrany."""
    for (x, y), c in zip(((6, 6), (25, 6), (6, 25), (25, 25)), ('#e5484d', '#3b6fe0', '#2fa56d', acc)):
        p.setBrush(QColor(c)); p.setPen(pen(ink, 2.0)); p.drawRoundedRect(QRectF(x, y, 17, 17), 3.5, 3.5)
    p.setBrush(Qt.NoBrush); p.setPen(pen(ink, 3.0)); p.drawRoundedRect(QRectF(22.5, 22.5, 22, 22), 5, 5)


def _draw_matchsize(p, ink, acc, soft, pen):
    """Wyrównaj rozmiar: wzorzec (wypełniony) i mniejszy kształt (przerywany) powiększony do tego samego rozmiaru."""
    p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawRoundedRect(QRectF(4, 15, 17, 24), 2.5, 2.5)
    dash = pen(ink, 1.8); dash.setStyle(Qt.DashLine)
    p.setBrush(Qt.NoBrush); p.setPen(dash); p.drawRoundedRect(QRectF(30, 23, 10, 12), 2, 2)
    p.setPen(pen(acc, 3.0)); p.drawRoundedRect(QRectF(27, 15, 17, 24), 2.5, 2.5)
    p.setPen(pen(acc, 2.6)); p.drawLine(QPointF(17, 7), QPointF(31, 7)); p.drawLine(QPointF(17, 11), QPointF(31, 11))


def _draw_tilt(p, ink, acc, soft, pen):
    """Pochylenie ścianki: bryła z pochyloną górną ścianą i strzałka podnosząca jej bok."""
    body = QPolygonF([QPointF(6, 40), QPointF(34, 40), QPointF(34, 14), QPointF(6, 24)])
    p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawPolygon(body)
    dash = pen(ink, 1.6); dash.setStyle(Qt.DashLine)
    p.setPen(dash); p.drawLine(QPointF(6, 24), QPointF(34, 24))
    p.setPen(pen(acc, 3.2)); p.drawLine(QPointF(6, 24), QPointF(34, 14))
    p.drawLine(QPointF(41, 26), QPointF(41, 8))
    p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(41, 4), QPointF(36, 11), QPointF(46, 11)]))


def _draw_web(p, ink, acc, soft, pen):
    """SIEĆ: otwarte pudełko (widok z góry pod skosem) z dwiema pomarańczowymi ściankami krzyżującymi się w środku."""
    p.setBrush(soft); p.setPen(pen(ink, 2.2))
    p.drawPolygon(QPolygonF([QPointF(6, 16), QPointF(30, 8), QPointF(43, 18), QPointF(19, 28)]))
    p.drawPolygon(QPolygonF([QPointF(6, 16), QPointF(19, 28), QPointF(19, 42), QPointF(6, 30)]))
    p.drawPolygon(QPolygonF([QPointF(19, 28), QPointF(43, 18), QPointF(43, 32), QPointF(19, 42)]))
    p.setBrush(QColor(acc)); p.setPen(pen(acc, 1.6))
    p.drawPolygon(QPolygonF([QPointF(18, 12), QPointF(24.5, 10.6), QPointF(31.5, 23), QPointF(25, 24.6)]))
    p.drawPolygon(QPolygonF([QPointF(12.5, 22), QPointF(36, 14), QPointF(37.5, 17), QPointF(14, 25.5)]))


def _draw_offplane(p, ink, acc, soft, pen):
    """PŁASZCZYZNA ODSUNIĘTA: dwie równoległe płaszczyzny (dolna kreskowana, górna pomarańczowa) i dwustronny wymiar odległości po prawej."""
    p.setBrush(soft)
    dash = pen(ink, 2.0); dash.setStyle(Qt.DashLine); p.setPen(dash)
    p.drawPolygon(QPolygonF([QPointF(4, 38), QPointF(24, 31), QPointF(36, 38), QPointF(16, 45)]))
    p.setBrush(Qt.NoBrush); p.setPen(pen(acc, 3.0))
    p.drawPolygon(QPolygonF([QPointF(4, 14), QPointF(24, 7), QPointF(36, 14), QPointF(16, 21)]))
    p.setPen(pen(ink, 1.6))
    p.drawLine(QPointF(36, 14), QPointF(46, 14)); p.drawLine(QPointF(36, 38), QPointF(46, 38))
    p.setPen(pen(ink, 2.0)); p.drawLine(QPointF(43, 17), QPointF(43, 35))
    p.setBrush(QColor(ink)); p.setPen(Qt.NoPen)
    p.drawPolygon(QPolygonF([QPointF(43, 14.5), QPointF(40, 20), QPointF(46, 20)]))
    p.drawPolygon(QPolygonF([QPointF(43, 37.5), QPointF(40, 32), QPointF(46, 32)]))


def _draw_coil(p, ink, acc, soft, pen):
    """ZWÓJ: sprężyna - cztery zwoje (niebieskie z konturem) i pomarańczowa oś ze strzałką."""
    p.setBrush(Qt.NoBrush)
    dash = pen(ink, 1.4); dash.setStyle(Qt.DashLine); p.setPen(dash); p.drawLine(QPointF(24, 4), QPointF(24, 45))
    for i in range(4):
        y = 10 + i * 8.5
        p.setBrush(soft); p.setPen(pen(ink, 2.2))
        p.drawEllipse(QRectF(9, y, 30, 9))
    p.setPen(pen(acc, 3.0)); p.drawLine(QPointF(24, 44), QPointF(24, 9))
    p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(24, 3), QPointF(19, 11), QPointF(29, 11)]))


def _draw_fastener(p, ink, acc, soft, pen):
    """ŚRUBY I NAKRĘTKI: śruba z łbem sześciokątnym i gwintem oraz nakrętka na jej końcu (pomarańczowy akcent - gwint)."""
    p.setBrush(soft); p.setPen(pen(ink, 2.2))
    p.drawPolygon(QPolygonF([QPointF(12, 5), QPointF(30, 5), QPointF(34, 10), QPointF(30, 15), QPointF(12, 15), QPointF(8, 10)]))
    p.drawRect(QRectF(16, 15, 10, 28))
    p.setPen(pen(acc, 2.0))
    for y in (22, 27, 32, 37):
        p.drawLine(QPointF(16, y + 3), QPointF(26, y))
    p.setBrush(soft); p.setPen(pen(ink, 2.2))
    p.drawPolygon(QPolygonF([QPointF(30, 28), QPointF(36, 25), QPointF(44, 28), QPointF(44, 36), QPointF(36, 39), QPointF(30, 36)]))
    p.setBrush(QColor('#ffffff')); p.drawEllipse(QRectF(33, 29, 8, 7))


def _draw_jar(p, ink, acc, soft, pen):
    """POJEMNIKI Z GWINTEM: słoik z wieczkiem (pomarańczowy akcent - zwoje gwintu na szyjce)."""
    p.setBrush(soft); p.setPen(pen(ink, 2.2))
    p.drawRoundedRect(QRectF(9, 19, 30, 25), 4, 4)
    p.setPen(pen(acc, 2.0))
    for y in (22, 26, 30):
        p.drawLine(QPointF(11, y + 2), QPointF(37, y))
    p.setBrush(soft); p.setPen(pen(ink, 2.2))
    p.drawRoundedRect(QRectF(7, 5, 34, 11), 3, 3)
    p.setPen(pen(ink, 1.6))
    for x in (13, 19, 25, 31, 36):
        p.drawLine(QPointF(x, 7), QPointF(x, 14))


def _draw_image(p, ink, acc, soft, pen):
    """Obraz-podkład: ramka ze zdjęciem (góry i słońce w kolorze akcentu)."""
    p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawRoundedRect(QRectF(6, 9, 36, 30), 3.5, 3.5)
    p.setBrush(Qt.NoBrush); p.setPen(pen(ink, 2.4))
    p.drawPolyline(QPolygonF([QPointF(8, 34), QPointF(18, 22), QPointF(25, 30), QPointF(31, 24), QPointF(40, 34)]))
    p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(32, 17), 3.6, 3.6)


def _draw_cog(p, ink, acc, soft, pen):
    """Zębatka (ustawienia): koło zębate z otworem w kolorze akcentu."""
    path = _gear_path(24, 24, 12.5, 17.5, 8)
    p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawPath(path)
    p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 24), 5.2, 5.2)


def _draw_twist(p, ink, acc, soft, pen):
    """TWIST: pionowa belka skręcona wokół osi (boki jak taśma) i pomarańczowa strzałka obrotu wokół osi."""
    band = QPainterPath(); band.moveTo(14, 42); band.cubicTo(14, 30, 30, 22, 30, 8); band.lineTo(36, 8); band.cubicTo(36, 22, 22, 30, 24, 42); band.closeSubpath()
    back = QPainterPath(); back.moveTo(24, 42); back.lineTo(34, 42); back.cubicTo(34, 30, 18, 20, 20, 8); back.lineTo(30, 8)
    p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawPath(band)
    p.setBrush(Qt.NoBrush); p.setPen(pen(ink, 2.0)); p.drawPath(back)
    dash = pen(ink, 1.4); dash.setStyle(Qt.DashLine); p.setPen(dash); p.drawLine(QPointF(25, 3), QPointF(25, 46))
    p.setPen(pen(acc, 3.0)); p.drawArc(QRectF(8, 15, 34, 12), 200 * 16, 220 * 16)
    p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(44, 18), QPointF(36, 16), QPointF(41, 24)]))


def _gear_path(cx, cy, root, tip, z, phase=0.0):
    """Zarys koła zębatego (zęby trapezowe) - tip > root: zęby na zewnątrz, tip < root: zęby do środka (wieniec)."""
    path = QPainterPath()
    step = 2 * math.pi / z
    points = []
    for i in range(z):
        a = phase + i * step
        for da, r in ((-.27, root), (-.13, tip), (.13, tip), (.27, root)):
            points.append(QPointF(cx + r * math.cos(a + da * step * 2), cy + r * math.sin(a + da * step * 2)))
    path.addPolygon(QPolygonF(points + points[:1]))
    path.closeSubpath()
    return path


def _draw_gearsys(p, kind, ink, acc, soft, pen):
    """Układy przekładni: planetarna (słońce, satelity, wieniec), zębatka z kołem, jodełkowa, stożkowa, ślimakowa."""
    p.setBrush(soft); p.setPen(pen(ink, 2.2))
    if kind in ('sys', 'sys_planetary'):
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(24, 24), 19.5, 19.5)
        p.drawPath(_gear_path(24, 24, 20, 18, 16))
        p.setBrush(soft); p.drawPath(_gear_path(24, 24, 6.5, 9, 8))
        p.setBrush(QColor(acc) if kind == 'sys' else soft)
        for k in range(3):
            a = math.radians(90 + 120 * k)
            p.drawPath(_gear_path(24 + 10.5 * math.cos(a), 24 + 10.5 * math.sin(a), 3.4, 5.4, 7))
    elif kind == 'sys_rack':
        p.setBrush(soft)
        p.drawPath(_gear_path(24, 17, 8, 11.5, 10, .3))
        p.drawRect(QRectF(5, 33, 38, 7))
        for x in range(7, 43, 5):
            p.drawPolygon(QPolygonF([QPointF(x, 33), QPointF(x + 1, 29), QPointF(x + 3, 29), QPointF(x + 4, 33)]))
        p.setPen(pen(acc, 2.4)); p.drawLine(QPointF(8, 45), QPointF(18, 45)); p.drawPolyline(QPolygonF([QPointF(15, 42), QPointF(18, 45), QPointF(15, 48)]))
    elif kind == 'sys_herringbone':
        p.drawRect(QRectF(5, 9, 18, 30)); p.drawRect(QRectF(25, 9, 18, 30))
        p.setPen(pen(acc, 2.3))
        for x0 in (5, 25):
            for y in (13, 20, 27, 34):
                p.drawPolyline(QPolygonF([QPointF(x0 + 1, y + 2), QPointF(x0 + 9, y - 3), QPointF(x0 + 17, y + 2)]))
    elif kind == 'sys_bevel':
        p.drawPolygon(QPolygonF([QPointF(8, 20), QPointF(24, 36), QPointF(8, 44), QPointF(2, 30)]))
        p.setBrush(QColor(acc) if kind == 'sys_bevel' else soft)
        p.drawPolygon(QPolygonF([QPointF(26, 8), QPointF(44, 24), QPointF(26, 36), QPointF(22, 22)]))
    elif kind == 'sys_worm':
        p.drawRect(QRectF(5, 10, 38, 12))
        p.setPen(pen(acc, 2.4))
        for x in range(9, 42, 6):
            p.drawLine(QPointF(x, 10), QPointF(x + 3, 22))
        p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawPath(_gear_path(24, 39, 7, 9.5, 14))


def _draw_gear(p, kind, ink, acc, soft, pen):
    """Koła walcowe: narzędzie / nagłówek (koło z otworem i osią), rodzaje uzębienia (przód koła + pasek zębów prostych
    albo skośnych z boku), kierunek skrętu, uzębienie (zbliżenie zębów) i korpus (otwór i piasta)."""
    p.setBrush(soft); p.setPen(pen(ink, 2.3))
    if kind in ('pair', 'gp_ext'):                    # para zewnętrzna: dwa koła w zazębieniu
        p.drawPath(_gear_path(16, 30, 9.5, 13.5, 9))
        p.setBrush(QColor(acc) if kind == 'pair' else soft); p.setPen(pen(ink, 2.1))
        p.drawPath(_gear_path(33.5, 15, 7, 10.5, 8, .2))
        p.setBrush(Qt.NoBrush); p.setPen(pen(acc if kind != 'pair' else ink, 2.2))
        p.drawEllipse(QPointF(16, 30), 3.5, 3.5)
        p.drawEllipse(QPointF(33.5, 15), 2.6, 2.6)
        return
    if kind == 'sim':                                  # symulacja: para kół + strzałka obrotu
        _draw_gear(p, 'pair', ink, acc, soft, pen)
        p.setBrush(Qt.NoBrush); p.setPen(pen(acc, 2.6))
        p.drawArc(QRectF(2, 2, 44, 44), 200 * 16, 70 * 16)
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(15.5, 43.5), QPointF(7.5, 45.5), QPointF(10.5, 38.5)]))
        return
    if kind in ('ccw', 'cw'):                          # kierunek obrotu
        p.drawPath(_gear_path(24, 24, 9, 12.5, 9))
        p.setBrush(Qt.NoBrush); p.setPen(pen(acc, 2.8))
        p.drawArc(QRectF(5, 5, 38, 38), 30 * 16, 120 * 16)
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen)
        tip = (QPointF(9, 13), QPointF(5.5, 22), QPointF(14.5, 18)) if kind == 'ccw' else (QPointF(39, 13), QPointF(42.5, 22), QPointF(33.5, 18))
        p.drawPolygon(QPolygonF(list(tip)))
        return
    if kind == 'gp_int':                               # koło z wieńcem
        ring = QPainterPath(); ring.addEllipse(QPointF(24, 24), 21, 21)
        p.drawPath(ring.subtracted(_gear_path(24, 24, 17.5, 14, 14)))
        p.setBrush(QColor(acc)); p.setPen(pen(ink, 2.0))
        p.drawPath(_gear_path(30, 24, 5.5, 8.5, 7))
        return
    if kind in ('byteeth', 'byratio'):
        p.drawPath(_gear_path(17, 24, 9, 13, 9))
        p.setPen(pen(acc, 2.4)); p.setBrush(Qt.NoBrush)
        if kind == 'byteeth':
            f = QFont('Arial'); f.setPixelSize(14); f.setBold(True); p.setFont(f)
            p.drawText(QRectF(28, 14, 20, 20), Qt.AlignCenter, 'z')
        else:
            p.drawLine(QPointF(32, 30), QPointF(44, 16)); p.drawText(QRectF(28, 26, 18, 18), Qt.AlignCenter, '')
            p.drawEllipse(QPointF(33, 17), 2.4, 2.4); p.drawEllipse(QPointF(43, 29), 2.4, 2.4)
        return
    if kind in ('tool', 'body'):
        p.drawPath(_gear_path(24, 24, 15, 20.5, 10))
        p.setBrush(QColor('#ffffff') if kind == 'body' else Qt.NoBrush); p.setPen(pen(acc, 3.0 if kind == 'tool' else 2.6))
        p.drawEllipse(QPointF(24, 24), 6.5, 6.5)
        if kind == 'body':
            p.setPen(pen(ink, 2.0)); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(24, 24), 10.5, 10.5)
        return
    if kind == 'teeth':
        outline = QPainterPath(); outline.moveTo(3, 40)
        for x in (3, 15, 27, 39):
            outline.lineTo(x, 30); outline.lineTo(x + 3.5, 14); outline.lineTo(x + 8.5, 14); outline.lineTo(x + 12, 30)
        outline.lineTo(45, 30); outline.lineTo(45, 40); outline.closeSubpath()
        p.drawPath(outline)
        dash = pen(acc, 2.4); dash.setStyle(Qt.DashLine); dash.setDashPattern([2.2, 1.5]); p.setPen(dash)
        p.drawLine(QPointF(2, 23), QPointF(46, 23))
        return
    if kind in ('rh', 'lh'):
        p.drawRoundedRect(QRectF(13, 5, 22, 38), 3, 3)
        p.setPen(pen(acc, 2.6))
        slope = 5 if kind == 'rh' else -5
        for y in (12, 20, 28, 36):
            p.drawLine(QPointF(15, y + slope), QPointF(33, y - slope))
        return
    internal, helical = kind.endswith('_int'), kind.startswith('helical')
    if internal:
        ring = QPainterPath(); ring.addEllipse(QPointF(19, 24), 17, 17)
        ring = ring.subtracted(_gear_path(19, 24, 13.5, 9.5, 9))
        p.drawPath(ring)
    else:
        p.drawPath(_gear_path(19, 24, 12, 17, 9))
        p.setBrush(QColor('#ffffff')); p.setPen(pen(ink, 1.8)); p.drawEllipse(QPointF(19, 24), 4, 4)
    p.setBrush(soft); p.setPen(pen(ink, 2.0)); p.drawRoundedRect(QRectF(39, 7, 7, 34), 2, 2)
    p.setPen(pen(acc, 2.2))
    for y in (12, 19, 26, 33, 40):
        p.drawLine(QPointF(39.5, y - (3 if helical else 0) - 2), QPointF(45.5, y + (3 if helical else 0) - 2))


def _draw_link(p, ink, acc, soft, pen, action=None):
    """Połącz: dwie osobne kostki (widoczna szczelina styku) spięte pomarańczowym ogniwem; Rozłącz - ogniwo rozpięte."""
    p.setBrush(soft); p.setPen(pen(ink, 2.4))
    p.drawRoundedRect(QRectF(4, 18, 18, 20), 2.5, 2.5)
    p.drawRoundedRect(QRectF(26, 18, 18, 20), 2.5, 2.5)
    p.setBrush(Qt.NoBrush)
    if action == 'split':
        p.setPen(pen(acc, 3.0))
        p.drawArc(QRectF(7, 5, 14, 14), 30 * 16, 180 * 16)
        p.drawArc(QRectF(27, 5, 14, 14), -30 * 16, 180 * 16)
        p.setPen(pen(ink, 2.0)); p.drawLine(QPointF(24, 4), QPointF(24, 12))
        return
    p.setPen(pen(acc, 3.0))
    p.drawRoundedRect(QRectF(9, 6, 18, 10), 5, 5)
    p.drawRoundedRect(QRectF(21, 6, 18, 10), 5, 5)


def pixmap(kind: str, size: int = 38, scale: int = 2) -> QPixmap:
    S = 48.0
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size * scale / S, size * scale / S)
    pen = lambda c, w=2.2: QPen(QColor(c), w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    fill = lambda path, c, edge=INK: (p.setBrush(QColor(c)), p.setPen(pen(edge)), p.drawPath(path))
    a, b = _rounded(7, 11, 24, 24), _rounded(17, 17, 24, 24)
    ca, cb = _circle(19, 24, 12), _circle(30, 24, 12)
    if kind == 'new':
        fill(_rounded(9, 13, 26, 26), BLUE_SOFT, BLUE)
        p.setPen(pen(BLUE, 2.6)); p.drawLine(QPointF(38, 8), QPointF(38, 22)); p.drawLine(QPointF(31, 15), QPointF(45, 15))
    elif kind in ('join', 'union'):
        path = (ca.united(cb)) if kind == 'union' else (a.united(b))
        fill(path, BLUE_SOFT, BLUE)
    elif kind in ('cut', 'subtract'):
        base, tool = (a, b) if kind == 'cut' else (ca, cb)
        fill(base.subtracted(tool), BLUE_SOFT, BLUE)
        p.setBrush(Qt.NoBrush); pn = pen(ORANGE, 1.8); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawPath(tool)
    elif kind in ('intersect', 'common'):
        base, tool = (a, b) if kind == 'intersect' else (ca, cb)
        p.setBrush(Qt.NoBrush); p.setPen(pen('#9fb4c8', 1.8)); p.drawPath(base); p.drawPath(tool)
        fill(base.intersected(tool), BLUE, BLUE)
    elif kind in ('one', 'sym', 'two'):
        fill(_rounded(15, 20, 18, 8, 2), BLUE_SOFT, BLUE)
        p.setPen(pen(ORANGE, 2.6))
        if kind in ('one', 'sym', 'two'):
            p.drawLine(QPointF(24, 20), QPointF(24, 6)); p.drawPolyline(QPolygonF([QPointF(19, 11), QPointF(24, 5), QPointF(29, 11)]))
        if kind in ('sym', 'two'):
            p.setPen(pen(BLUE if kind == 'two' else ORANGE, 2.6))
            p.drawLine(QPointF(24, 28), QPointF(24, 42)); p.drawPolyline(QPolygonF([QPointF(19, 37), QPointF(24, 43), QPointF(29, 37)]))
    elif kind == 'ends':
        # bryła (niebieska) i dwie pomarańczowe strzałki wychodzące z przeciwległych ścian
        fill(_rounded(13, 17, 22, 14, 2), BLUE_SOFT, BLUE)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
        p.drawRect(QRectF(13, 13, 22, 4)); p.drawRect(QRectF(13, 31, 22, 4))
        p.setPen(pen(ORANGE, 2.6)); p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(24, 13), QPointF(24, 4)); p.drawPolyline(QPolygonF([QPointF(20, 8), QPointF(24, 3.5), QPointF(28, 8)]))
        p.drawLine(QPointF(24, 35), QPointF(24, 44)); p.drawPolyline(QPolygonF([QPointF(20, 40), QPointF(24, 44.5), QPointF(28, 40)]))
    elif kind in ('ex_dist', 'ex_upto'):
        # profil (niebieski), strzałka wyciągnięcia (pomarańczowa); "do elementu": przerywana płaszczyzna-cel z punktem
        fill(QPainterPath(_rounded(8, 34, 22, 8, 2)), BLUE_SOFT, BLUE)
        if kind == 'ex_dist':
            p.setPen(pen(ORANGE, 2.6)); p.drawLine(QPointF(19, 34), QPointF(19, 12)); p.drawPolyline(QPolygonF([QPointF(14, 17), QPointF(19, 11), QPointF(24, 17)]))
            p.setPen(pen(INK, 1.8)); p.drawLine(QPointF(34, 10), QPointF(42, 10)); p.drawLine(QPointF(34, 38), QPointF(42, 38))
            p.setPen(pen(INK, 2.2)); p.drawLine(QPointF(38, 11), QPointF(38, 37))
        else:
            pn = pen(INK, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush)
            p.drawPolygon(QPolygonF([QPointF(4, 12), QPointF(14, 5), QPointF(44, 5), QPointF(34, 12)]))
            p.setPen(pen(ORANGE, 2.6)); p.drawLine(QPointF(19, 34), QPointF(19, 13)); p.drawPolyline(QPolygonF([QPointF(14, 18), QPointF(19, 12), QPointF(24, 18)]))
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(34, 8.5), 3.4, 3.4)
    elif kind == 'fillet':
        path = QPainterPath(); path.moveTo(10, 8); path.lineTo(10, 40); path.lineTo(38, 40); path.lineTo(38, 30)
        path.lineTo(28, 30); path.quadTo(20, 30, 20, 22); path.lineTo(20, 8); path.closeSubpath()
        fill(path, BLUE_SOFT, BLUE)
        p.setBrush(Qt.NoBrush); p.setPen(pen(GREEN, 2.4)); p.drawArc(QRectF(12, 22, 16, 16), 90 * 16, 90 * 16)
    elif kind == 'chamfer':
        path = QPainterPath(); path.moveTo(10, 8); path.lineTo(10, 40); path.lineTo(38, 40); path.lineTo(38, 30)
        path.lineTo(30, 30); path.lineTo(20, 22); path.lineTo(20, 8); path.closeSubpath()
        fill(path, BLUE_SOFT, BLUE)
        p.setPen(pen(ORANGE, 2.4)); p.drawLine(QPointF(20, 22), QPointF(30, 30))
    elif kind == 'mirror':
        tri = QPolygonF([QPointF(8, 38), QPointF(8, 10), QPointF(21, 38)])
        mir = QPolygonF([QPointF(40, 38), QPointF(40, 10), QPointF(27, 38)])
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE)); p.drawPolygon(tri)
        p.setBrush(QColor('#d6f1e3')); p.setPen(pen(GREEN)); p.drawPolygon(mir)
        pn = pen(ORANGE, 2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawLine(QPointF(24, 5), QPointF(24, 43))
    elif kind == 'x_extrude':
        pn = pen(BLUE, 2.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF([QPointF(5, 22), QPointF(17, 12), QPointF(43, 12), QPointF(31, 22)]))
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4))
        p.drawPolygon(QPolygonF([QPointF(5, 40), QPointF(17, 30), QPointF(43, 30), QPointF(31, 40)]))
        p.setPen(pen(ORANGE, 3.6)); p.drawLine(QPointF(24, 30), QPointF(24, 16))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(24, 7), QPointF(17, 17), QPointF(31, 17)]))
    elif kind in ('ax_u', 'ax_v', 'ax_line', 'x_axis'):
        horiz = kind == 'ax_u'
        diag = kind in ('ax_line', 'x_axis')
        a, b = ((6, 24), (42, 24)) if horiz else (((8, 40), (40, 8)) if diag else ((24, 6), (24, 42)))
        pn = pen(INK, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawLine(QPointF(*a), QPointF(*b))
        if diag:
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 24), 4.4, 4.4)
        else:
            q = QPainterPath()
            if horiz:
                q.addRoundedRect(QRectF(12, 8, 24, 11), 2, 2)
            else:
                q.addRoundedRect(QRectF(29, 12, 11, 24), 2, 2)
            fill(q, BLUE_SOFT, BLUE)
    elif kind in ('sh_in', 'sh_out'):
        outer = _rounded(6, 8, 36, 34, 3)
        if kind == 'sh_in':
            fill(outer, BLUE_SOFT, BLUE); p.setBrush(QColor('#ffffff')); p.setPen(pen(ORANGE, 2.6)); p.drawRoundedRect(QRectF(15, 17, 18, 16), 2, 2)
        else:
            p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 2.6)); p.drawRoundedRect(QRectF(4, 6, 40, 38), 3, 3)
            fill(_rounded(13, 15, 22, 20, 2), BLUE_SOFT, BLUE)
    elif kind in ('x_thread', 'th_in', 'th_out', 'th_rh', 'th_lh', 'th_full', 'th_len'):
        _draw_thread_icon(p, kind, pen, fill)
    elif kind in PLY_HEADERS:
        _draw_ply_tool(p, PLY_HEADERS[kind], BLUE, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in PLY_ICONS:
        _draw_ply_icon(p, kind, pen)
    elif kind == 'x_color':
        _draw_color(p, INK, ORANGE, pen)
    elif kind == 'x_matchsize':
        _draw_matchsize(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind == 'x_tilt':
        _draw_tilt(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind == 'x_twist':
        _draw_twist(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_web', 'web'):
        _draw_web(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_offplane', 'offplane'):
        _draw_offplane(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_coil', 'coil'):
        _draw_coil(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_fastener', 'fastener'):
        _draw_fastener(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_jar', 'jar'):
        _draw_jar(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_image', 'image'):
        _draw_image(p, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('tw_global', 'tw_local'):
        local = kind == 'tw_local'
        if local:
            p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.0)); p.drawPolygon(QPolygonF([QPointF(10, 30), QPointF(26, 40), QPointF(40, 26), QPointF(24, 16)]))
        o = QPointF(24, 30) if local else QPointF(16, 32)
        ends = ((40, 22), (30, 8), (10, 40)) if local else ((42, 32), (16, 6), (5, 42))
        for (ex, ey), color in zip(ends, ('#e5484d', '#2fa56d', '#3b82f6')):
            p.setPen(pen(color, 3.0)); p.drawLine(o, QPointF(ex, ey))
            p.setBrush(QColor(color)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(ex, ey), 3, 3)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(o, 3.4, 3.4)
    elif kind == 'tw_points':
        p.setPen(pen(ORANGE, 3.0)); p.drawLine(QPointF(8, 40), QPointF(40, 8))
        for x, y in ((14, 34), (34, 14)):
            p.setBrush(QColor(BLUE)); p.setPen(pen('#ffffff', 2.0)); p.drawEllipse(QPointF(x, y), 5.5, 5.5)
    elif kind == 'tw_edge':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawPolygon(QPolygonF([QPointF(8, 18), QPointF(28, 18), QPointF(28, 42), QPointF(8, 42)]))
        p.drawPolygon(QPolygonF([QPointF(8, 18), QPointF(18, 8), QPointF(38, 8), QPointF(28, 18)]))
        p.drawPolygon(QPolygonF([QPointF(28, 18), QPointF(38, 8), QPointF(38, 32), QPointF(28, 42)]))
        p.setPen(pen(ORANGE, 4.0)); p.drawLine(QPointF(28, 18), QPointF(28, 42))
    elif kind == 'tw_cyl':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2))
        body = QPainterPath(); body.moveTo(12, 12); body.lineTo(12, 36); body.arcTo(QRectF(12, 30, 24, 12), 180, 180); body.lineTo(36, 12); body.closeSubpath()
        p.drawPath(body); p.drawEllipse(QRectF(12, 6, 24, 12))
        dash = pen(ORANGE, 2.6); dash.setStyle(Qt.DashLine); p.setPen(dash); p.drawLine(QPointF(24, 2), QPointF(24, 46))
    elif kind in ('tw_lin', 'tw_smooth', 'tw_prog'):
        p.setPen(pen(INK, 1.6)); p.drawLine(QPointF(8, 40), QPointF(42, 40)); p.drawLine(QPointF(8, 40), QPointF(8, 6))
        curve = QPainterPath(); curve.moveTo(8, 40)
        if kind == 'tw_lin':
            curve.lineTo(40, 8)
        elif kind == 'tw_smooth':
            curve.cubicTo(26, 40, 22, 8, 40, 8)
        else:
            curve.cubicTo(28, 40, 36, 30, 40, 8)
        p.setPen(pen(ORANGE, 3.2)); p.setBrush(Qt.NoBrush); p.drawPath(curve)
    elif kind in ('tw_astart', 'tw_acenter', 'tw_aend'):
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.0)); p.drawRect(QRectF(17, 6, 14, 36))
        y = {'tw_astart': 40, 'tw_acenter': 24, 'tw_aend': 8}[kind]
        p.setPen(pen(INK, 3.0)); p.drawLine(QPointF(9, y), QPointF(39, y))
        for x in (11, 17, 23, 29, 35):
            p.drawLine(QPointF(x, y), QPointF(x - 4, y + (5 if kind != 'tw_aend' else -5)))
        p.setPen(pen(ORANGE, 2.6)); p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(12, (6 if kind != 'tw_aend' else 30), 24, 12), 200 * 16, 220 * 16)
    elif kind in ('tw_x', 'tw_y', 'tw_z'):
        color = {'tw_x': '#e5484d', 'tw_y': '#2fa56d', 'tw_z': '#3b82f6'}[kind]
        p.setPen(pen(color, 3.2)); p.drawLine(QPointF(24, 40), QPointF(24, 12))
        p.setBrush(QColor(color)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(24, 5), QPointF(18, 14), QPointF(30, 14)]))
        p.setPen(pen(ORANGE, 2.6)); p.setBrush(Qt.NoBrush); p.drawArc(QRectF(10, 22, 28, 10), 200 * 16, 240 * 16)
    elif kind in ('x_gear', 'x_gearpair', 'x_gearsim') or kind.startswith('gr_') or kind.startswith('gp_') or kind.startswith('gs_'):
        _draw_gear(p, {'x_gear': 'tool', 'x_gearpair': 'pair', 'gr_rh': 'rh', 'gr_lh': 'lh', 'gr_teeth': 'teeth', 'gr_body': 'body',
                       'gp_ext': 'gp_ext', 'gp_int': 'gp_int', 'gp_byteeth': 'byteeth', 'gp_byratio': 'byratio',
                       'x_gearsim': 'sim', 'gs_ccw': 'ccw', 'gs_cw': 'cw'}.get(kind, kind[3:]),
                   INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind == 'x_gearsys' or kind.startswith('sys_'):
        _draw_gearsys(p, 'sys' if kind == 'x_gearsys' else kind, INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_link', 'lk_join', 'lk_split'):
        _draw_link(p, INK, ORANGE, QColor(BLUE_SOFT), pen, 'split' if kind == 'lk_split' else None)
    elif kind=='x_section':
        _draw_section(p,INK,ORANGE,QColor(BLUE_SOFT),pen)
    elif kind in ('x_scale', 'sc_center', 'sc_bottom', 'sc_origin'):
        # skalowanie: przerywany duży kwadrat, mały kwadrat, pomarańczowy punkt, który zostaje w miejscu
        dash = pen(BLUE, 2.2); dash.setStyle(Qt.DashLine); dash.setDashPattern([2.4, 1.8])
        if kind == 'x_scale':
            p.setBrush(Qt.NoBrush); p.setPen(dash); p.drawRect(QRectF(7, 7, 34, 34))
            fill(_rounded(7, 25, 16, 16, 1), BLUE_SOFT, BLUE)
            p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 3.0)); p.drawLine(QPointF(20, 28), QPointF(37, 11))
            p.drawPolyline(QPolygonF([QPointF(28, 11), QPointF(37, 11), QPointF(37, 20)]))
        else:
            big, small = {'sc_center': ((6, 6, 36, 36), (15, 15, 18, 18), (24, 24)),
                          'sc_bottom': ((6, 6, 36, 36), (15, 24, 18, 18), (24, 42)),
                          'sc_origin': ((10, 4, 34, 34), (10, 20, 18, 18), (10, 38))}[kind][:2]
            dot = {'sc_center': (24, 24), 'sc_bottom': (24, 42), 'sc_origin': (10, 38)}[kind]
            p.setBrush(Qt.NoBrush); p.setPen(dash); p.drawRect(QRectF(*big))
            fill(_rounded(*small, 1), BLUE_SOFT, BLUE)
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(*dot), 3.6, 3.6)
    elif kind == 'x_shell':
        cup = QPainterPath(); cup.moveTo(6, 8); cup.lineTo(6, 42); cup.lineTo(42, 42); cup.lineTo(42, 8); cup.lineTo(33, 8); cup.lineTo(33, 33); cup.lineTo(15, 33); cup.lineTo(15, 8); cup.closeSubpath()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.6)); p.drawPath(cup)
        p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 3.2)); p.drawLine(QPointF(17, 25), QPointF(31, 25)); p.drawPolyline(QPolygonF([QPointF(20, 20), QPointF(24, 25), QPointF(28, 20)]))
    elif kind in ('x_sheet', 'x_rules', 'x_hem'):
        _draw_sheet_ops(p, kind[2:], BLUE, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind == 'x_flange':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.6)); p.drawRoundedRect(QRectF(4, 32, 28, 9), 2, 2); p.drawRoundedRect(QRectF(26, 6, 9, 35), 2, 2)
        p.setPen(pen(ORANGE, 3.2)); p.drawLine(QPointF(42, 20), QPointF(42, 6)); p.drawPolyline(QPolygonF([QPointF(37, 11), QPointF(42, 5), QPointF(47, 11)]))
    elif kind == 'rv_angle':
        # profil przy osi i łuk obrotu ze strzałką
        dash = pen(INK, 1.6); dash.setStyle(Qt.DashLine); p.setPen(dash); p.drawLine(QPointF(10, 4), QPointF(10, 44))
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawRoundedRect(QRectF(13, 12, 10, 24), 1.5, 1.5)
        p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 2.6)); p.drawArc(QRectF(-8, 6, 36, 36), 30 * 16, -240 * 16)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(27, 13), QPointF(20.5, 11.5), QPointF(25.5, 7.5)]))
    elif kind == 'sh_wall':
        cup = QPainterPath(); cup.moveTo(6, 8); cup.lineTo(6, 42); cup.lineTo(42, 42); cup.lineTo(42, 8); cup.lineTo(35, 8); cup.lineTo(35, 35); cup.lineTo(13, 35); cup.lineTo(13, 8); cup.closeSubpath()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawPath(cup)
        p.setPen(pen(ORANGE, 2.0)); p.drawLine(QPointF(6, 22), QPointF(13, 22))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(6, 22), QPointF(9.5, 19.8), QPointF(9.5, 24.2)])); p.drawPolygon(QPolygonF([QPointF(13, 22), QPointF(9.5, 19.8), QPointF(9.5, 24.2)]))
    elif kind in ('md_fillet', 'md_chamfer'):
        body = QPainterPath(); body.moveTo(6, 42); body.lineTo(6, 8)
        if kind == 'md_fillet':
            body.lineTo(20, 8); body.arcTo(QRectF(8, 8, 32, 32), 90, -90)
        else:
            body.lineTo(24, 8); body.lineTo(40, 24)
        body.lineTo(40, 42); body.closeSubpath()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawPath(body)
        dash = pen('#9fb4c8', 1.4); dash.setStyle(Qt.DashLine); p.setPen(dash); p.drawLine(QPointF(24, 8), QPointF(40, 8)); p.drawLine(QPointF(40, 8), QPointF(40, 24))
        if kind == 'md_fillet':
            p.setPen(pen(ORANGE, 2.2)); p.drawLine(QPointF(24, 24), QPointF(33.5, 14.5))
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 24), 2.2, 2.2)
            p.drawPolygon(QPolygonF([QPointF(35, 13), QPointF(29.4, 14.6), QPointF(33.4, 18.6)]))
        else:
            p.setPen(pen(ORANGE, 2.2)); p.drawLine(QPointF(24, 3.5), QPointF(40, 3.5)); p.drawLine(QPointF(44.5, 8), QPointF(44.5, 24))
            p.drawLine(QPointF(24, 1.5), QPointF(24, 6)); p.drawLine(QPointF(42.5, 24), QPointF(46.5, 24))
    elif kind in ('tx_size', 'tx_angle'):
        # tekst: wysokość liter (litera A ze strzałką wysokości) / obrót (pochylony napis i łuk kąta)
        f = QFont('DejaVu Sans'); f.setPixelSize(30); f.setBold(True); p.setFont(f)
        if kind == 'tx_size':
            p.setPen(pen(BLUE, 1)); p.setBrush(QColor(BLUE_SOFT))
            path = QPainterPath(); path.addText(QPointF(6, 39), f, 'A'); p.setPen(pen(BLUE, 1.6)); p.drawPath(path)
            p.setPen(pen(ORANGE, 2.2)); p.drawLine(QPointF(38, 12), QPointF(38, 38))
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(38, 8), QPointF(34.5, 14), QPointF(41.5, 14)])); p.drawPolygon(QPolygonF([QPointF(38, 42), QPointF(34.5, 36), QPointF(41.5, 36)]))
        else:
            p.save(); p.translate(14, 36); p.rotate(-28)
            path = QPainterPath(); f.setPixelSize(20); path.addText(QPointF(0, 0), f, 'Ab')
            p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 1.4)); p.drawPath(path); p.restore()
            p.setPen(pen(INK, 1.8)); p.drawLine(QPointF(8, 40), QPointF(44, 40))
            p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 2.4)); p.drawArc(QRectF(-14, 18, 44, 44), 0, 28 * 16)
    elif kind == 'of_dist':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawRoundedRect(QRectF(14, 16, 20, 16), 2, 2)
        dash = pen(ORANGE, 2.2); dash.setStyle(Qt.DashLine); p.setPen(dash); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(5, 7, 38, 34), 6, 6)
        p.setPen(pen(ORANGE, 2.0)); p.drawLine(QPointF(34, 24), QPointF(43, 24))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(34, 24), QPointF(37.5, 21.8), QPointF(37.5, 26.2)])); p.drawPolygon(QPolygonF([QPointF(43, 24), QPointF(39.5, 21.8), QPointF(39.5, 26.2)]))
    elif kind in ('x_move', 'x_rotate'):
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawRoundedRect(QRectF(15, 15, 18, 18), 3, 3)
        if kind == 'x_move':
            p.setPen(pen(ORANGE, 2.6))
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                a = QPointF(24 + dx * 11, 24 + dy * 11); b = QPointF(24 + dx * 21, 24 + dy * 21)
                p.drawLine(a, b)
                p.drawPolyline(QPolygonF([QPointF(b.x() - dx * 5 - dy * 4, b.y() - dy * 5 + dx * 4), b, QPointF(b.x() - dx * 5 + dy * 4, b.y() - dy * 5 - dx * 4)]))
        else:
            p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 2.8)); p.drawArc(QRectF(5, 5, 38, 38), 60 * 16, 280 * 16)
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(36, 4), QPointF(36, 13), QPointF(28, 8)]))
    elif kind in ('tr_mx', 'tr_my', 'tr_mz', 'tr_rx', 'tr_ry', 'tr_rz'):
        color = {'x': '#e35054', 'y': '#24a36b', 'z': '#3380e6'}[kind[-1]]
        if kind.startswith('tr_m'):
            ang = {'x': 0.0, 'y': 45.0, 'z': 90.0}[kind[-1]]
            dx, dy = math.cos(math.radians(ang)), -math.sin(math.radians(ang))
            a, b = QPointF(24 - dx * 15, 24 - dy * 15), QPointF(24 + dx * 16, 24 + dy * 16)
            p.setPen(pen(color, 3.2)); p.drawLine(a, b)
            p.setBrush(QColor(color)); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(b.x() + dx * 4, b.y() + dy * 4), QPointF(b.x() - dx * 5 - dy * 5, b.y() - dy * 5 + dx * 5), QPointF(b.x() - dx * 5 + dy * 5, b.y() - dy * 5 - dx * 5)]))
        else:
            p.setBrush(Qt.NoBrush); p.setPen(pen(color, 3.0)); p.drawArc(QRectF(8, 8, 32, 32), 70 * 16, 290 * 16)
            p.setBrush(QColor(color)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(33, 6), QPointF(33.5, 15), QPointF(25.5, 10)]))
            p.setPen(pen(INK, 1.6)); dash = pen(INK, 1.4); dash.setStyle(Qt.DashLine); p.setPen(dash); p.drawLine(QPointF(24, 18), QPointF(24, 30)); p.drawLine(QPointF(18, 24), QPointF(30, 24))
        f = p.font(); f.setPixelSize(11); f.setBold(True); p.setFont(f); p.setPen(QColor(color))
        p.drawText(QRectF(30, 30, 18, 18), Qt.AlignCenter, kind[-1].upper())
    elif kind == 'dr_plydrawing':
        _draw_ply_tool(p, 'plydrawing', BLUE, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('dr_drawing', 'dr_autodrawing', 'dr_sheetdrawing'):
        # arkusz rysunku z rzutami
        p.setBrush(QColor('#ffffff')); p.setPen(pen(BLUE, 1.6)); p.drawRect(QRectF(5, 9, 38, 30))
        p.setPen(pen('#9fb4c8', 1.0)); p.drawRect(QRectF(31, 33, 12, 6))
        if kind == 'dr_sheetdrawing':
            p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 1.6))
            p.drawPolygon(QPolygonF([QPointF(9, 18), QPointF(15, 18), QPointF(15, 13), QPointF(29, 13), QPointF(29, 18), QPointF(35, 18), QPointF(35, 29), QPointF(9, 29)]))
            dash = pen(ORANGE, 1.4); dash.setStyle(Qt.DashLine); p.setPen(dash)
            p.drawLine(QPointF(15, 18), QPointF(29, 18)); p.drawLine(QPointF(15, 18), QPointF(15, 29)); p.drawLine(QPointF(29, 18), QPointF(29, 29))
        else:
            p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 1.6)); p.drawRect(QRectF(9, 16, 12, 12)); p.drawRect(QRectF(25, 16, 8, 12))
            p.setPen(pen(ORANGE, 1.4)); p.drawLine(QPointF(9, 31), QPointF(21, 31)); p.drawLine(QPointF(9, 29.5), QPointF(9, 32.5)); p.drawLine(QPointF(21, 29.5), QPointF(21, 32.5))
        if kind == 'dr_autodrawing':
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
            star = [QPointF(39 + (5 if k % 2 == 0 else 2) * math.cos(math.radians(90 * (k // 2) + (0 if k % 2 == 0 else 45))),
                            12 - (5 if k % 2 == 0 else 2) * math.sin(math.radians(90 * (k // 2) + (0 if k % 2 == 0 else 45)))) for k in range(8)]
            p.drawPolygon(QPolygonF(star))
    elif kind in ('hm_radius', 'hm_length', 'hm_gap'):
        # przekrój zawinięcia: blacha, łuk 180° i odcinek powrotny nad nią (ze szczeliną)
        p.save(); p.translate(24, 24); p.scale(1.22, 1.22); p.translate(-24, -22)
        hem = QPainterPath()
        hem.moveTo(3, 32); hem.lineTo(34, 32); hem.arcTo(QRectF(28, 20, 12, 12), 270, 180); hem.lineTo(12, 20); hem.lineTo(12, 15)
        hem.lineTo(34, 15); hem.arcTo(QRectF(23, 15, 22, 22), 90, -180); hem.lineTo(3, 37); hem.closeSubpath()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.0)); p.drawPath(hem)
        head = lambda pts: (p.setBrush(QColor(ORANGE)), p.setPen(Qt.NoPen), p.drawPolygon(QPolygonF([QPointF(*q) for q in pts])))
        if kind == 'hm_radius':
            p.setPen(pen(ORANGE, 2.2)); p.drawLine(QPointF(34, 26), QPointF(43, 26)); head([(45, 26), (40, 23.4), (40, 28.6)])
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(34, 26), 2.2, 2.2)
        elif kind == 'hm_length':
            p.setPen(pen(ORANGE, 2.0)); p.drawLine(QPointF(12, 5), QPointF(12, 12)); p.drawLine(QPointF(34, 5), QPointF(34, 12)); p.drawLine(QPointF(13, 8.5), QPointF(33, 8.5))
            head([(12.5, 8.5), (17, 6.2), (17, 10.8)]); head([(33.5, 8.5), (29, 6.2), (29, 10.8)])
        else:
            p.setPen(pen(ORANGE, 2.0)); p.drawLine(QPointF(20, 21), QPointF(20, 31))
            head([(20, 20.5), (17.6, 24.6), (22.4, 24.6)]); head([(20, 31.5), (17.6, 27.4), (22.4, 27.4)])
        p.restore()
    elif kind == 'sh_convert':
        # prostopadłościan z wybraną (pomarańczową) górną ścianą → blacha z kołnierzem
        p.save()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 1.6))
        p.drawPolygon(QPolygonF([QPointF(3, 24), QPointF(9, 19), QPointF(23, 19), QPointF(17, 24)]))
        p.drawPolygon(QPolygonF([QPointF(3, 24), QPointF(17, 24), QPointF(17, 30), QPointF(3, 30)]))
        p.drawPolygon(QPolygonF([QPointF(17, 24), QPointF(23, 19), QPointF(23, 25), QPointF(17, 30)]))
        p.setBrush(QColor(ORANGE)); p.setPen(pen(ORANGE, 1.2)); p.drawPolygon(QPolygonF([QPointF(3, 24), QPointF(9, 19), QPointF(23, 19), QPointF(17, 24)]))
        p.setPen(pen(ORANGE, 2.0)); p.drawLine(QPointF(25, 25), QPointF(31, 25)); p.drawPolyline(QPolygonF([QPointF(28.5, 22.5), QPointF(31.2, 25), QPointF(28.5, 27.5)]))
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 1.6))
        p.drawPolygon(QPolygonF([QPointF(33, 30), QPointF(39, 25), QPointF(45, 25), QPointF(45, 26.5), QPointF(39.6, 31.5), QPointF(33, 31.5)]))
        p.drawPolygon(QPolygonF([QPointF(42.5, 31.5), QPointF(45, 26.5), QPointF(45, 14), QPointF(42.5, 19)]))
        p.restore()
    elif kind == 'sh_thick':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawRoundedRect(QRectF(4, 18, 30, 12), 1.5, 1.5)
        p.setPen(pen(ORANGE, 2.0)); p.drawLine(QPointF(36, 18), QPointF(46, 18)); p.drawLine(QPointF(36, 30), QPointF(46, 30)); p.drawLine(QPointF(42, 8), QPointF(42, 40))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(42, 18), QPointF(39.6, 13), QPointF(44.4, 13)])); p.drawPolygon(QPolygonF([QPointF(42, 30), QPointF(39.6, 35), QPointF(44.4, 35)]))
    elif kind == 'sh_dims':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawRoundedRect(QRectF(13, 6, 32, 24), 1.5, 1.5)
        p.setPen(pen(ORANGE, 2.0)); p.drawLine(QPointF(14, 37), QPointF(44, 37)); p.drawLine(QPointF(13, 33), QPointF(13, 41)); p.drawLine(QPointF(45, 33), QPointF(45, 41))
        p.drawLine(QPointF(6, 7), QPointF(6, 29)); p.drawLine(QPointF(2, 6), QPointF(10, 6)); p.drawLine(QPointF(2, 30), QPointF(10, 30))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(14, 37), QPointF(18.5, 34.6), QPointF(18.5, 39.4)])); p.drawPolygon(QPolygonF([QPointF(44, 37), QPointF(39.5, 34.6), QPointF(39.5, 39.4)]))
        p.drawPolygon(QPolygonF([QPointF(6, 7), QPointF(3.6, 11.5), QPointF(8.4, 11.5)])); p.drawPolygon(QPolygonF([QPointF(6, 29), QPointF(3.6, 24.5), QPointF(8.4, 24.5)]))
    elif kind in ('fl_radius', 'fl_angle', 'fl_length'):
        # przekrój blachy z kołnierzem: poziom + łuk gięcia + pionowa ściana; akcent pokazuje parametr
        body = QPainterPath()
        body.moveTo(4, 40); body.lineTo(22, 40); body.arcTo(QRectF(10, 16, 24, 24), 270, 90); body.lineTo(34, 6)
        body.lineTo(40, 6); body.lineTo(40, 28); body.arcTo(QRectF(4, 10, 36, 36), 0, -90); body.lineTo(4, 46); body.closeSubpath()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.0)); p.drawPath(body)
        if kind == 'fl_radius':
            p.setPen(pen(ORANGE, 2.4)); p.drawLine(QPointF(22, 28), QPointF(30.5, 36.5))
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(31.5, 37.5), QPointF(25.8, 35.6), QPointF(29.6, 31.8)]))
            p.drawEllipse(QPointF(22, 28), 2.2, 2.2)
        elif kind == 'fl_angle':
            p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 2.4)); p.drawArc(QRectF(16, 18, 30, 30), 90 * 16, 90 * 16)
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(25.5, 27), 2.0, 2.0)
        else:
            p.setPen(pen(ORANGE, 2.2)); p.drawLine(QPointF(44, 7), QPointF(44, 39))
            p.drawLine(QPointF(41, 6), QPointF(47, 6)); p.drawLine(QPointF(41, 40), QPointF(47, 40))
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(44, 7), QPointF(41.6, 12), QPointF(46.4, 12)]))
            p.drawPolygon(QPolygonF([QPointF(44, 39), QPointF(41.6, 34), QPointF(46.4, 34)]))
    elif kind == 'rl_gap':
        # widok z góry na narożnik: dwa kołnierze, między końcami szczelina z wymiarem
        p.setBrush(QColor('#eef3f8')); p.setPen(Qt.NoPen); p.drawRect(QRectF(13, 5, 31, 30))
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2))
        p.drawRoundedRect(QRectF(5, 5, 8, 38), 1.5, 1.5); p.drawRoundedRect(QRectF(21, 35, 23, 8), 1.5, 1.5)
        p.setPen(pen(ORANGE, 1.6)); p.drawLine(QPointF(13, 24), QPointF(13, 33)); p.drawLine(QPointF(21, 24), QPointF(21, 33))
        p.setPen(pen(ORANGE, 2.2)); p.drawLine(QPointF(13.5, 28), QPointF(20.5, 28))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(13.2, 28), QPointF(16.6, 25.6), QPointF(16.6, 30.4)]))
        p.drawPolygon(QPolygonF([QPointF(20.8, 28), QPointF(17.4, 25.6), QPointF(17.4, 30.4)]))
    elif kind in ('rl_none', 'rl_sq', 'rl_round'):
        # rozwinięty narożnik: płyta, dwa kołnierze i linie gięć; wycięcie w miejscu przecięcia linii gięć
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2))
        p.drawPolygon(QPolygonF([QPointF(4, 14), QPointF(34, 14), QPointF(34, 44), QPointF(4, 44)]))
        p.drawPolygon(QPolygonF([QPointF(4, 4), QPointF(34, 4), QPointF(34, 14), QPointF(4, 14)]))
        p.drawPolygon(QPolygonF([QPointF(34, 14), QPointF(44, 14), QPointF(44, 44), QPointF(34, 44)]))
        dash = pen(INK, 1.4); dash.setStyle(Qt.DashLine); p.setPen(dash)
        p.drawLine(QPointF(4, 14), QPointF(34, 14)); p.drawLine(QPointF(34, 14), QPointF(34, 44))
        if kind == 'rl_sq':
            p.setBrush(QColor('#ffffff')); p.setPen(pen(ORANGE, 2.4)); p.drawRect(QRectF(29, 9, 10, 10))
        elif kind == 'rl_round':
            p.setBrush(QColor('#ffffff')); p.setPen(pen(ORANGE, 2.4)); p.drawEllipse(QPointF(34, 14), 5.5, 5.5)
        else:
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(34, 14), 2.4, 2.4)
    elif kind == 'rl_par':
        # łączenie równoległe: dwie ściany, każda kończy się prostopadle (pionowa linia cięcia)
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRoundedRect(QRectF(6, 8, 14, 32), 2, 2); p.drawRoundedRect(QRectF(28, 8, 14, 32), 2, 2)
        p.setPen(pen(ORANGE, 3.0)); p.drawLine(QPointF(24, 6), QPointF(24, 42))
    elif kind == 'rl_skos':
        # łączenie skośne: ukos 45° przez narożnik
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawPolygon(QPolygonF([QPointF(6, 8), QPointF(20, 8), QPointF(30, 42), QPointF(6, 42)])); p.drawPolygon(QPolygonF([QPointF(28, 8), QPointF(42, 8), QPointF(42, 42), QPointF(30, 42)]))
        p.setPen(pen(ORANGE, 3.0)); p.drawLine(QPointF(24, 6), QPointF(30, 42))
    elif kind == 'rl_sheet':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4))
        p.drawRoundedRect(QRectF(7,8,10,32),1,1)
        p.drawRoundedRect(QRectF(22,30,20,10),1,1)
        p.setPen(pen(ORANGE,2.8)); p.drawArc(QRectF(12,16,22,22),90*16,-90*16)
    elif kind == 'x_sweep':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.6)); p.drawEllipse(QPointF(11, 36), 8, 8)
        path = QPainterPath(); path.moveTo(11, 36); path.cubicTo(11, 10, 36, 40, 39, 12)
        p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 3.6)); p.drawPath(path)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(39, 5), QPointF(32, 15), QPointF(45, 15)]))
    elif kind in ('x_loft', 'lf_ruled', 'lf_smooth', 'lf_profiles', 'lf_point'):
        smooth = kind in ('x_loft', 'lf_smooth')
        pn = pen(BLUE, 2.2); p.setPen(pn); p.setBrush(Qt.NoBrush)
        lower = QPolygonF([QPointF(5, 40), QPointF(30, 40), QPointF(43, 31), QPointF(18, 31)])
        if kind == 'lf_point':
            tip = QPointF(26, 8)
            for q in (QPointF(5, 40), QPointF(30, 40), QPointF(43, 31), QPointF(18, 31)):
                p.drawLine(q, tip)
            p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawPolygon(lower)
            p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(tip, 3.6, 3.6)
        else:
            upper = QPolygonF([QPointF(16, 17), QPointF(28, 17), QPointF(35, 9), QPointF(23, 9)])
            for a, b in ((QPointF(5, 40), QPointF(16, 17)), (QPointF(30, 40), QPointF(28, 17)), (QPointF(43, 31), QPointF(35, 9)), (QPointF(18, 31), QPointF(23, 9))):
                if smooth:
                    c = QPainterPath(); c.moveTo(a); c.quadTo(QPointF((a.x() + b.x()) / 2 + (6 if a.x() < 24 else -6), (a.y() + b.y()) / 2), b); p.drawPath(c)
                else:
                    p.drawLine(a, b)
            p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawPolygon(lower)
            p.setBrush(QColor(ORANGE)); p.setPen(pen(ORANGE, 2.4)); p.drawPolygon(upper)
    elif kind in ('x_drawing', 'x_autodrawing'):
        _draw_drawing(p, kind[2:], BLUE, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('dl_leg', 'dl_outer', 'dl_inner', 'dl_tangent'):
        _draw_datum(p, kind[3:], INK, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_mate', 'x_align'):
        _draw_mate(p, kind[2:], BLUE, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind == 'x_sheetdrawing':
        _draw_sheet_drawing(p, BLUE, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind in ('x_mdist', 'x_mangle', 'x_mrad', 'x_mprops'):
        _draw_measure(p, kind[2:], BLUE, ORANGE, QColor(BLUE_SOFT), pen)
    elif kind == 'x_revolve':
        pn = pen(BLUE, 2.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawLine(QPointF(14, 4), QPointF(14, 44))
        prof = QPainterPath(); prof.moveTo(15, 8); prof.lineTo(30, 8); prof.lineTo(26, 24); prof.lineTo(30, 40); prof.lineTo(15, 40); prof.closeSubpath()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawPath(prof)
        p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 3.4)); p.drawArc(QRectF(2, 28, 42, 15), 200 * 16, 150 * 16)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(44, 31), QPointF(36, 29), QPointF(41, 40)]))
    elif kind == 'x_bool':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRoundedRect(QRectF(5, 7, 26, 26), 5, 5)
        p.setBrush(QColor('#d6f1e3')); p.setPen(pen(GREEN, 2.4)); p.drawRoundedRect(QRectF(17, 17, 26, 26), 5, 5)
        pn = pen(ORANGE, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawRect(QRectF(17, 17, 14, 16))
    elif kind == 'x_mod':
        path = QPainterPath(); path.moveTo(7, 41); path.lineTo(7, 14); path.lineTo(25, 14); path.quadTo(41, 14, 41, 30); path.lineTo(41, 41); path.closeSubpath()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawPath(path)
        arc = QPainterPath(); arc.moveTo(25, 14); arc.quadTo(41, 14, 41, 30)
        p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 4.0)); p.drawPath(arc)
    elif kind == 'x_split' or kind.startswith('sp_'):
        _draw_split(p, kind, pen)
    elif kind == 'x_object':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2))
        p.drawPolygon(QPolygonF([QPointF(6, 18), QPointF(20, 10), QPointF(34, 18), QPointF(20, 26)]))
        p.setBrush(QColor('#9cc6f4')); p.drawPolygon(QPolygonF([QPointF(6, 18), QPointF(20, 26), QPointF(20, 42), QPointF(6, 34)]))
        p.setBrush(QColor('#74aeea')); p.drawPolygon(QPolygonF([QPointF(20, 26), QPointF(34, 18), QPointF(34, 34), QPointF(20, 42)]))
        p.setBrush(QColor(ORANGE)); p.setPen(pen('#ffffff', 1.6))
        p.drawPolygon(QPolygonF([QPointF(30, 24), QPointF(30, 42), QPointF(35, 37), QPointF(38.5, 45), QPointF(41.5, 43.6), QPointF(38, 35.5), QPointF(44.5, 35)]))
    elif kind == 'x_wall':
        p.setBrush(QColor('#d6f1e3')); p.setPen(pen(GREEN, 2.4))
        p.drawPolygon(QPolygonF([QPointF(15, 7), QPointF(33, 13), QPointF(33, 41), QPointF(15, 35)]))
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.0))
        p.drawPolygon(QPolygonF([QPointF(4, 36), QPointF(4, 22), QPointF(12, 29)]))
        p.drawPolygon(QPolygonF([QPointF(44, 36), QPointF(44, 22), QPointF(36, 29)]))
        pn = pen(ORANGE, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawLine(QPointF(24, 4), QPointF(24, 44))
    elif kind in ('x_pat_separate', 'x_pat_group', 'x_pat_join'):
        # wynik szyku: osobne kopie / jeden element (przerywana ramka grupy) / jedna bryła (połączone)
        if kind == 'x_pat_join':
            path = QPainterPath()
            for c in range(3):
                path.addRoundedRect(QRectF(6 + c * 12, 17, 14, 14), 2.5, 2.5)
            p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawPath(path.simplified())
        else:
            for c in range(3):
                p.setBrush(QColor(BLUE if c == 0 else BLUE_SOFT)); p.setPen(pen(BLUE, 2.0))
                p.drawRoundedRect(QRectF(6 + c * 13, 18, 10, 10), 2.4, 2.4)
            if kind == 'x_pat_group':
                pn = pen(ORANGE, 2.2); pn.setStyle(Qt.DashLine); pn.setDashPattern([2.4, 1.8]); p.setPen(pn); p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(2.5, 13, 43, 20), 6, 6)
    elif kind == 'x_feature':
        # element bryły (otwór / wycięcie / wypukłość): blok z pomarańczowym otworem i wypukłością
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawRoundedRect(QRectF(5, 18, 38, 22), 3, 3)
        p.setBrush(QColor('#ffffff')); p.setPen(pen(ORANGE, 2.4)); p.drawEllipse(QRectF(10, 22, 12, 12))
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2)); p.drawRoundedRect(QRectF(28, 8, 10, 12), 2, 2)
    elif kind == 'x_pattern' or kind == 'x_pat_rect':
        for r in range(2):
            for c in range(3):
                first = (r, c) == (0, 0)
                p.setBrush(QColor(BLUE if first else BLUE_SOFT)); p.setPen(pen(BLUE, 2.0))
                p.drawRoundedRect(QRectF(5 + c * 13.5, 10 + r * 15, 10, 10), 2.4, 2.4)
        p.setPen(pen(ORANGE, 2.8)); p.drawLine(QPointF(10, 38), QPointF(38, 38))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(43, 38), QPointF(35, 33.5), QPointF(35, 42.5)]))
    elif kind == 'x_history':
        p.setBrush(QColor('#ffffff')); p.setPen(pen(BLUE, 2.4)); p.drawEllipse(QPointF(24, 24), 16, 16)
        p.setPen(pen(ORANGE, 2.8)); p.drawLine(QPointF(24, 24), QPointF(24, 13)); p.drawLine(QPointF(24, 24), QPointF(32, 28))
        p.setPen(pen(BLUE, 2.6)); p.drawPolyline(QPolygonF([QPointF(5, 13), QPointF(8, 23), QPointF(17, 19)]))
    elif kind == 'x_pat_circ':
        pn = pen(ORANGE, 2.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(24, 24), 15, 15)
        for k in range(6):
            a = math.radians(-90 + 60 * k)
            cx, cy = 24 + 15 * math.cos(a), 24 + 15 * math.sin(a)
            p.setBrush(QColor(BLUE if k == 0 else BLUE_SOFT)); p.setPen(pen(BLUE, 2.0)); p.drawRoundedRect(QRectF(cx - 4.5, cy - 4.5, 9, 9), 2.2, 2.2)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 24), 2.6, 2.6)
    elif kind == 'x_pat_path':
        pn = pen(ORANGE, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawLine(QPointF(6, 40), QPointF(42, 8))
        for k in range(4):
            cx, cy = 10 + k * 9.5, 36 - k * 8.5
            p.setBrush(QColor(BLUE if k == 0 else BLUE_SOFT)); p.setPen(pen(BLUE, 2.0)); p.drawRoundedRect(QRectF(cx - 4.5, cy - 4.5, 9, 9), 2.2, 2.2)
    elif kind == 'x_offset':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRoundedRect(QRectF(14, 16, 20, 16), 2, 2)
        pn = pen(ORANGE, 2.6); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(5, 7, 38, 34), 6, 6)
        p.setPen(pen(ORANGE, 2.8)); p.drawLine(QPointF(25, 24), QPointF(43, 24)); p.drawPolyline(QPolygonF([QPointF(39, 20), QPointF(44, 24), QPointF(39, 28)]))
        p.drawPolyline(QPolygonF([QPointF(29, 20), QPointF(24, 24), QPointF(29, 28)]))
    elif kind == 'x_sfillet':
        body = QPainterPath(); body.moveTo(8, 42); body.lineTo(8, 24); body.arcTo(QRectF(8, 8, 32, 32), 180, -90); body.lineTo(42, 8); body.lineTo(42, 42); body.closeSubpath()
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawPath(body)
        pn = pen(INK, 2.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawPolyline(QPolygonF([QPointF(8, 24), QPointF(8, 8), QPointF(24, 8)]))
        arc = QPainterPath(); arc.moveTo(8, 24); arc.arcTo(QRectF(8, 8, 32, 32), 180, -90)
        p.setPen(pen(ORANGE, 3.4)); p.drawPath(arc)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(8, 24), 3, 3); p.drawEllipse(QPointF(24, 8), 3, 3)
    elif kind == 'x_sfit':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(5, 12, 38, 30))
        p.setBrush(QColor(255, 222, 180)); p.setPen(pen(ORANGE, 2.4)); p.drawEllipse(QPointF(24, 27), 7, 7)
        p.setPen(pen(ORANGE, 2.4)); p.drawLine(QPointF(8, 4), QPointF(18, 14)); p.drawPolyline(QPolygonF([QPointF(12, 14), QPointF(18, 14), QPointF(18, 8)]))
    elif kind == 'x_salign':
        p.setPen(pen(BLUE, 3.4)); p.drawLine(QPointF(4, 41), QPointF(44, 41))
        p.setBrush(QColor(255, 222, 180)); p.setPen(pen(ORANGE, 2.4)); p.drawRect(QRectF(12, 15, 24, 24))
        p.setPen(pen(ORANGE, 2.4)); p.drawLine(QPointF(24, 3), QPointF(24, 11)); p.drawPolyline(QPolygonF([QPointF(20, 8), QPointF(24, 12), QPointF(28, 8)]))
    elif kind == 'x_enclosure':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(13, 21, 11, 13)); p.drawEllipse(QPointF(31, 28), 6, 6)
        pn = pen(INK, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawRect(QRectF(5, 11, 38, 31))
        p.setPen(pen(ORANGE, 3.2))
        for x, y, dx, dy in ((5, 11, 1, 1), (43, 11, -1, 1), (5, 42, 1, -1), (43, 42, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + 7 * dx, y)); p.drawLine(QPointF(x, y), QPointF(x, y + 7 * dy))
    elif kind == 'x_enchole':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(6, 8, 30, 34))
        p.setBrush(QColor(255, 255, 255)); p.setPen(pen(INK, 2.2)); p.drawRoundedRect(QRectF(12, 19, 18, 9), 4, 4)
        p.setPen(pen(ORANGE, 3.0)); p.drawLine(QPointF(44, 23.5), QPointF(33, 23.5))
        p.drawPolyline(QPolygonF([QPointF(37, 19.5), QPointF(32.5, 23.5), QPointF(37, 27.5)]))
    elif kind == 'x_encvent':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(5, 7, 38, 34))
        p.setBrush(QColor(255, 255, 255)); p.setPen(pen(INK, 1.8))
        for y in (14, 22, 30):
            for x in (12, 20, 28, 36):
                p.drawEllipse(QPointF(x, y + (4 if x in (20, 36) else 0) - 2), 2.6, 2.6)
        p.setPen(pen(ORANGE, 2.6)); p.drawLine(QPointF(10, 44), QPointF(38, 44))
    elif kind == 'x_encrib':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawPolygon(QPolygonF([QPointF(4, 34), QPointF(30, 42), QPointF(44, 30), QPointF(18, 22)]))
        p.setBrush(QColor(255, 222, 180)); p.setPen(pen(ORANGE, 2.2))
        for k in range(3):
            x0, y0 = 11 + k * 9, 27 + k * 3
            p.drawPolygon(QPolygonF([QPointF(x0, y0), QPointF(x0 + 12, y0 - 9), QPointF(x0 + 12, y0 - 17), QPointF(x0, y0 - 8)]))
    elif kind == 'x_encext':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(12, 8, 24, 30))
        p.setBrush(QColor(255, 222, 180)); p.setPen(pen(ORANGE, 2.4))
        for x in (4, 36):
            p.drawRoundedRect(QRectF(x, 30, 8, 12), 2, 2)
        p.setBrush(QColor(255, 255, 255)); p.setPen(pen(INK, 1.8)); p.drawEllipse(QPointF(8, 37), 1.8, 1.8); p.drawEllipse(QPointF(40, 37), 1.8, 1.8)
    elif kind == 'x_encpart':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(5, 8, 38, 32))
        p.setBrush(QColor(255, 222, 180)); p.setPen(pen(ORANGE, 2.6)); p.drawRect(QRectF(21, 10, 4, 28))
    elif kind == 'x_encpanel':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(4, 8, 40, 32))
        p.setBrush(QColor(255, 255, 255)); p.setPen(pen(INK, 2.0)); p.drawRect(QRectF(9, 13, 18, 12))
        p.setBrush(QColor(255, 222, 180)); p.setPen(pen(ORANGE, 2.2)); p.drawEllipse(QPointF(35, 19), 4.5, 4.5); p.drawEllipse(QPointF(13, 33), 2.6, 2.6); p.drawEllipse(QPointF(23, 33), 2.6, 2.6)
    elif kind == 'x_enccable':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(4, 8, 12, 12)); p.drawRect(QRectF(32, 28, 12, 12))
        path = QPainterPath(QPointF(16, 14)); path.cubicTo(QPointF(30, 14), QPointF(18, 34), QPointF(32, 34))
        p.setBrush(Qt.NoBrush); p.setPen(pen(ORANGE, 3.2)); p.drawPath(path)
        p.setPen(pen(INK, 2.0)); p.drawRect(QRectF(20, 20, 6, 6))
    elif kind == 'x_encopt':
        p.setBrush(Qt.NoBrush); pn = pen(BLUE, 2.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawRect(QRectF(4, 6, 40, 36))
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(10, 14, 22, 22))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(44, 42), QPointF(34, 40), QPointF(42, 32)])); p.setPen(pen(ORANGE, 2.6)); p.drawLine(QPointF(32, 36), QPointF(40, 40))
    elif kind == 'x_encfit':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4))
        path = QPainterPath(QPointF(8, 30)); path.cubicTo(QPointF(4, 8), QPointF(40, 2), QPointF(42, 22)); path.cubicTo(QPointF(44, 40), QPointF(14, 46), QPointF(8, 30)); p.drawPath(path)
        p.setBrush(QColor(255, 222, 180)); p.setPen(pen(ORANGE, 2.2)); p.drawRect(QRectF(14, 18, 10, 10)); p.drawRect(QRectF(26, 22, 8, 10))
    elif kind == 'x_vent':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRoundedRect(QRectF(5, 7, 38, 34), 4, 4)
        p.setBrush(QColor(255, 255, 255)); p.setPen(pen(INK, 1.8))
        for r_ in range(3):
            for c_ in range(4 - (r_ % 2)):
                p.drawEllipse(QPointF(12 + c_ * 8 + (4 if r_ % 2 else 0), 15 + r_ * 9), 2.6, 2.6)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(36, 33), 3.2, 3.2)
    elif kind == 'x_tex':
        # tekstura geometryczna: płyta w rzucie izometrycznym z wypukłymi piramidkami (inna niż perforowana kratka wentylacji)
        P = lambda pts: QPolygonF([QPointF(*q) for q in pts])
        p.setPen(pen(BLUE, 2.2)); p.setBrush(QColor(BLUE_SOFT)); p.drawPolygon(P([(4, 24), (24, 14), (44, 24), (24, 34)]))
        p.setBrush(QColor('#c3d8ee')); p.drawPolygon(P([(4, 24), (24, 34), (24, 42), (4, 32)]))
        p.setBrush(QColor('#a9c6e4')); p.drawPolygon(P([(24, 34), (44, 24), (44, 32), (24, 42)]))
        for (cx, cy), hot in (((15, 24), False), ((30, 25), True)):
            base = ((cx - 6, cy), (cx, cy + 3), (cx + 6, cy), (cx, cy - 3)); apex = (cx, cy - 9)
            p.setPen(pen(INK, 1.6)); p.setBrush(QColor(ORANGE) if hot else QColor(255, 255, 255))
            p.drawPolygon(P([base[0], base[1], apex])); p.setBrush(QColor(255, 196, 120) if hot else QColor(232, 240, 250))
            p.drawPolygon(P([base[1], base[2], apex]))
    elif kind == 'x_enccheck':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawRect(QRectF(5, 10, 30, 28))
        p.setPen(pen(QColor(30, 132, 73), 3.4)); p.drawPolyline(QPolygonF([QPointF(12, 24), QPointF(18, 30), QPointF(30, 16)]))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(39, 37), 7, 7)
        p.setPen(pen(QColor(255, 255, 255), 2.2)); p.drawLine(QPointF(39, 33), QPointF(39, 38)); p.drawPoint(QPointF(39, 41))
    elif kind == 'x_axes':
        p.setPen(pen(INK, 2.6)); p.drawLine(QPointF(14, 36), QPointF(40, 36)); p.drawLine(QPointF(14, 36), QPointF(14, 8))
        p.setPen(pen(ORANGE, 2.6)); p.drawLine(QPointF(14, 36), QPointF(4, 44))
        p.setBrush(QColor(INK)); p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(44, 36), QPointF(37, 32), QPointF(37, 40)])); p.drawPolygon(QPolygonF([QPointF(14, 4), QPointF(10, 11), QPointF(18, 11)]))
    elif kind == 'x_smirror':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawPolygon(QPolygonF([QPointF(20, 8), QPointF(6, 40), QPointF(20, 40)]))
        p.setBrush(QColor(255, 222, 180)); p.setPen(pen(ORANGE, 2.4)); p.drawPolygon(QPolygonF([QPointF(28, 8), QPointF(42, 40), QPointF(28, 40)]))
        pn = pen(INK, 2.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawLine(QPointF(24, 3), QPointF(24, 45))
    elif kind == 'x_sjoin':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(Qt.NoPen); p.drawRect(QRectF(9, 9, 30, 30))
        p.setPen(pen(BLUE, 3.0)); p.drawLine(QPointF(9, 9), QPointF(39, 9)); p.drawLine(QPointF(39, 9), QPointF(39, 39))
        p.setPen(pen(ORANGE, 3.0)); p.drawLine(QPointF(39, 39), QPointF(9, 39)); p.drawLine(QPointF(9, 39), QPointF(9, 9))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen)
        for x, y in ((9, 9), (39, 9), (39, 39), (9, 39)):
            p.drawEllipse(QPointF(x, y), 3.4, 3.4)
    elif kind == 'x_sdim':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.4)); p.drawEllipse(QPointF(11, 31), 7, 7); p.drawEllipse(QPointF(37, 31), 7, 7)
        p.setPen(pen(ORANGE, 2.6)); p.setBrush(Qt.NoBrush); p.drawLine(QPointF(11, 13), QPointF(37, 13))
        p.drawLine(QPointF(11, 7), QPointF(11, 24)); p.drawLine(QPointF(37, 7), QPointF(37, 24))
        p.drawPolyline(QPolygonF([QPointF(16, 9), QPointF(11.5, 13), QPointF(16, 17)])); p.drawPolyline(QPolygonF([QPointF(32, 9), QPointF(36.5, 13), QPointF(32, 17)]))
        p.setBrush(QColor(INK)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(11, 31), 2.4, 2.4); p.drawEllipse(QPointF(37, 31), 2.4, 2.4)
    elif kind == 'x_text':
        p.setPen(pen(INK, 4.6)); p.drawLine(QPointF(10, 11), QPointF(34, 11)); p.drawLine(QPointF(22, 11), QPointF(22, 36))
        p.setPen(pen(BLUE, 2.4)); p.drawLine(QPointF(35, 20), QPointF(35, 36)); p.drawLine(QPointF(32, 20), QPointF(38, 20)); p.drawLine(QPointF(32, 36), QPointF(38, 36))
        p.setPen(pen(ORANGE, 3.2)); p.drawLine(QPointF(12, 42), QPointF(32, 42))
    elif kind == 'x_surface':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.2))
        p.drawPolygon(QPolygonF([QPointF(4, 34), QPointF(16, 18), QPointF(42, 18), QPointF(30, 34)]))
        p.setBrush(QColor(ORANGE)); p.setPen(pen('#ffffff', 1.6))
        p.drawPolygon(QPolygonF([QPointF(26, 20), QPointF(26, 40), QPointF(31.5, 34.5), QPointF(35.5, 44), QPointF(39, 42.4), QPointF(35, 33), QPointF(42, 32.5)]))
    elif kind == 'x_area':
        pn = pen(BLUE, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(QColor(207, 228, 251, 150))
        p.drawRect(QRectF(9, 13, 30, 22))
        p.setBrush(QColor('#ffffff')); p.setPen(pen(BLUE, 2.2))
        for cx, cy in ((9, 13), (39, 13), (9, 35), (39, 35)):
            p.drawRect(QRectF(cx - 3.2, cy - 3.2, 6.4, 6.4))
        p.setPen(pen(ORANGE, 3.0)); p.drawLine(QPointF(15, 19), QPointF(31, 29))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(34, 31), QPointF(26, 31), QPointF(31, 24)]))
    elif kind == 'sketch':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE)); p.drawRoundedRect(QRectF(8, 14, 28, 22), 3, 3)
        p.setPen(pen(ORANGE, 2.8)); p.drawLine(QPointF(30, 12), QPointF(42, 24))
        p.setBrush(QColor(ORANGE)); p.drawPolygon(QPolygonF([QPointF(28, 14), QPointF(26, 21), QPointF(34, 18)]))
    elif kind in ('f_new', 'f_save', 'f_saveas', 'f_open', 'f_import', 'f_export'):
        if kind == 'f_new':
            page = QPainterPath(); page.moveTo(12, 6); page.lineTo(29, 6); page.lineTo(37, 14); page.lineTo(37, 42); page.lineTo(12, 42); page.closeSubpath()
            fill(page, '#ffffff', INK)
            p.setPen(pen(INK, 2)); p.drawPolyline(QPolygonF([QPointF(29, 6), QPointF(29, 14), QPointF(37, 14)]))
            p.setPen(pen(BLUE, 3)); p.drawLine(QPointF(24.5, 22), QPointF(24.5, 36)); p.drawLine(QPointF(17.5, 29), QPointF(31.5, 29))
        elif kind in ('f_save', 'f_saveas'):
            body = QPainterPath(); body.moveTo(8, 8); body.lineTo(34, 8); body.lineTo(41, 15); body.lineTo(41, 41); body.lineTo(8, 41); body.closeSubpath()
            fill(body, BLUE_SOFT, BLUE)
            fill(_rounded(14, 8, 18, 10, 1.5), '#ffffff', BLUE)
            fill(_rounded(13, 26, 22, 15, 2), '#ffffff', BLUE)
            if kind == 'f_saveas':
                p.setPen(pen(ORANGE, 3)); p.drawLine(QPointF(30, 44), QPointF(44, 30))
                p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(28, 46), QPointF(29, 40), QPointF(34, 45)]))
        elif kind == 'f_open':
            back = QPainterPath(); back.moveTo(5, 12); back.lineTo(18, 12); back.lineTo(22, 17); back.lineTo(40, 17); back.lineTo(40, 40); back.lineTo(5, 40); back.closeSubpath()
            fill(back, BLUE_SOFT, BLUE)
            front = QPainterPath(); front.moveTo(5, 40); front.lineTo(11, 23); front.lineTo(45, 23); front.lineTo(39, 40); front.closeSubpath()
            fill(front, '#ffffff', BLUE)
        else:
            up = kind == 'f_export'
            tray = QPainterPath(); tray.moveTo(7, 30); tray.lineTo(7, 41); tray.lineTo(41, 41); tray.lineTo(41, 30)
            p.setBrush(Qt.NoBrush); p.setPen(pen(BLUE, 2.6)); p.drawPath(tray)
            p.setPen(pen(ORANGE if up else GREEN, 3))
            if up:
                p.drawLine(QPointF(24, 32), QPointF(24, 8)); p.drawPolyline(QPolygonF([QPointF(15, 17), QPointF(24, 8), QPointF(33, 17)]))
            else:
                p.drawLine(QPointF(24, 8), QPointF(24, 32)); p.drawPolyline(QPolygonF([QPointF(15, 23), QPointF(24, 32), QPointF(33, 23)]))
    elif kind.startswith('t_'):
        name = kind[2:]
        white = name.endswith('_w')
        name = name[:-2] if white else name
        ink = '#ffffff' if white else '#324c68'
        acc = '#ffb54d' if white else ORANGE
        soft = (QColor(255, 255, 255, 46) if white else QColor('#dbe9f8'))
        st = lambda c=ink, w=2.6: (p.setBrush(Qt.NoBrush), p.setPen(pen(c, w)))
        fl = lambda path, c, edge=ink, w=2.6: (p.setBrush(c if isinstance(c, QColor) else QColor(c)), p.setPen(pen(edge, w)), p.drawPath(path))
        poly = lambda pts: QPolygonF([QPointF(*q) for q in pts])
        if name in ('unfold_sheet', 'fold_sheet', 'sheet_sync'):
            outline=QPainterPath();outline.moveTo(5,32);outline.lineTo(22,32)
            if name=='unfold_sheet':
                outline.lineTo(42,32);outline.lineTo(42,38);outline.lineTo(5,38)
            else:
                outline.lineTo(22,12);outline.lineTo(29,12);outline.lineTo(29,38);outline.lineTo(5,38)
            outline.closeSubpath();fl(outline,soft)
            st(acc,3)
            if name=='sheet_sync':
                p.drawArc(QRectF(29,5,14,14),30*16,290*16)
                p.drawPolyline(poly([(39,4),(44,7),(40,11)]))
            elif name=='unfold_sheet':
                p.drawArc(QRectF(17,6,22,22),0,150*16)
                p.drawPolyline(poly([(35,18),(40,18),(40,12)]))
            else:
                p.drawArc(QRectF(29,12,14,17),0,140*16)
                p.drawPolyline(poly([(30,9),(28,15),(34,16)]))
        elif name == 'toolbox':
            # skrzynka narzędziowa: rączka, korpus, pomarańczowy zatrzask, w środku końcówki narzędzi
            st(ink, 2.6); p.drawRoundedRect(QRectF(17, 7, 14, 9), 3, 3)
            fl(_rounded(5, 15, 38, 26, 4), soft)
            st(ink, 2.2); p.drawLine(QPointF(5, 25), QPointF(43, 25))
            fl(_rounded(20, 21.5, 8, 7, 1.5), QColor(acc), acc, 1.2)
            st(acc, 2.6); p.drawLine(QPointF(12, 31), QPointF(12, 37)); p.drawLine(QPointF(36, 31), QPointF(36, 37))
        elif name == 'file':
            body = QPainterPath(); body.moveTo(8, 8); body.lineTo(34, 8); body.lineTo(41, 15); body.lineTo(41, 41); body.lineTo(8, 41); body.closeSubpath()
            fl(body, soft)
            fl(_rounded(14, 8, 17, 10, 1.5), QColor(acc), ink, 2.2)
            fl(_rounded(13, 26, 22, 15, 2), QColor(0, 0, 0, 0), ink, 2.4)
        elif name == 'sketch':
            fl(_rounded(7, 18, 26, 22, 3), soft)
            st(acc, 3.2); p.drawLine(QPointF(24, 30), QPointF(39, 12))
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(poly([(20, 33), (22, 26), (28, 31)]))
        elif name == 'extrude':
            fl(_rounded(8, 28, 26, 14, 2), soft)
            st(acc, 3.0); p.drawLine(QPointF(21, 24), QPointF(21, 6)); p.drawPolyline(poly([(14, 13), (21, 6), (28, 13)]))
            st(ink, 2.0); pn = pen(ink, 2.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawRect(QRectF(8, 10, 0, 0))
        elif name == 'revolve':
            prof = QPainterPath(); prof.moveTo(25, 8); prof.lineTo(38, 8); prof.lineTo(34, 24); prof.lineTo(38, 40); prof.lineTo(25, 40); prof.closeSubpath()
            fl(prof, soft)
            pn = pen(ink, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawLine(QPointF(24, 4), QPointF(24, 44))
            st(acc, 3.0); p.drawArc(QRectF(5, 29, 38, 14), 200 * 16, 140 * 16)
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(poly([(42, 33), (35, 31), (40, 40)]))
        elif name == 'thread':
            # śruba: łeb sześciokątny i trzpień z ukośnymi zwojami
            p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawPolygon(poly([(12, 6), (36, 6), (40, 12), (36, 18), (12, 18), (8, 12)]))
            p.drawRect(QRectF(16, 18, 16, 25))
            st(acc, 2.6)
            for y in (22, 28, 34, 40):
                p.drawLine(QPointF(16, y + 2.5), QPointF(32, y - 2.5))
        elif name == 'shell':
            cup = QPainterPath(); cup.moveTo(8, 9); cup.lineTo(8, 42); cup.lineTo(40, 42); cup.lineTo(40, 9); cup.lineTo(33, 9); cup.lineTo(33, 34); cup.lineTo(15, 34); cup.lineTo(15, 9); cup.closeSubpath()
            fl(cup, soft)
            st(acc, 3.0); p.drawLine(QPointF(16, 27), QPointF(32, 27)); p.drawPolyline(poly([(20, 22), (24, 27), (28, 22)]))
        elif name in ('sheet', 'rules', 'hem'):
            _draw_sheet_ops(p, name, ink, acc, soft, pen)
        elif name in PLY_TOOLS:
            _draw_ply_tool(p, name, ink, acc, soft, pen)
        elif name == 'flat':
            # rozwinięcie pudełka: dno z czterema ściankami (krzyż z wycięciami w narożnikach), linie gięcia tylko wewnątrz obrysu
            cross = QPainterPath(); cross.moveTo(15, 4); cross.lineTo(33, 4); cross.lineTo(33, 13); cross.lineTo(35, 15); cross.lineTo(44, 15)
            cross.lineTo(44, 33); cross.lineTo(35, 33); cross.lineTo(33, 35); cross.lineTo(33, 44); cross.lineTo(15, 44); cross.lineTo(15, 35)
            cross.lineTo(13, 33); cross.lineTo(4, 33); cross.lineTo(4, 15); cross.lineTo(13, 15); cross.lineTo(15, 13); cross.closeSubpath()
            fl(cross, soft, ink, 2.3)
            pn = pen(acc, 2.2); pn.setStyle(Qt.DashLine); pn.setDashPattern([2.2, 1.6]); p.setPen(pn); p.setBrush(Qt.NoBrush)
            for a, b in (((16, 15), (32, 15)), ((16, 33), (32, 33)), ((15, 16), (15, 32)), ((33, 16), (33, 32))):
                p.drawLine(QPointF(*a), QPointF(*b))
            st(ink, 1.6); p.drawEllipse(QPointF(24, 24), 3.2, 3.2)
        elif name == 'importdrawing':
            p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawRoundedRect(QRectF(5, 12, 30, 31), 3, 3)
            st(ink, 2.0); p.drawRect(QRectF(10, 20, 12, 9)); p.drawEllipse(QPointF(16, 24.5), 2.2, 2.2)
            st(ink, 1.6); p.drawLine(QPointF(10, 35), QPointF(22, 35)); p.drawLine(QPointF(26, 20), QPointF(26, 29))
            fl(_rounded(30, 3, 14, 17, 2), QColor('#ffffff') if not white else QColor(255, 255, 255, 60), ink, 2.0)
            st(acc, 3.0); p.drawLine(QPointF(37, 9), QPointF(37, 26)); p.drawPolyline(poly([(31.5, 21), (37, 27), (42.5, 21)]))
        elif name == 'flange':
            fl(_rounded(6, 30, 22, 7, 1.5), soft)
            fl(_rounded(24, 8, 7, 29, 1.5), soft)
            st(acc, 3.0); p.drawLine(QPointF(40, 14), QPointF(40, 4))
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(poly([(40, 2), (35, 9), (45, 9)]))
        elif name == 'sweep':
            fl(_circle(12, 35, 7.5), soft)
            path = QPainterPath(); path.moveTo(12, 35); path.cubicTo(12, 12, 36, 38, 38, 11)
            st(acc, 3.2); p.drawPath(path)
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(poly([(38, 6), (32, 14), (44, 14)]))
        elif name == 'loft':
            lower = poly([(5, 41), (30, 41), (42, 32), (17, 32)]); upper = poly([(15, 17), (27, 17), (34, 10), (22, 10)])
            st(ink, 2.2)
            for a, b in (((5, 41), (15, 17)), ((30, 41), (27, 17)), ((42, 32), (34, 10)), ((17, 32), (22, 10))):
                p.drawLine(QPointF(*a), QPointF(*b))
            p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawPolygon(lower)
            p.setBrush(QColor(acc)); p.setPen(pen(acc, 2.4)); p.drawPolygon(upper)
        elif name == 'wrapsketch':
            # Walec: pomarańczowy obrys szkicu biegnie po jego bocznej powierzchni.
            p.setBrush(soft);p.setPen(pen(ink, 2.4))
            p.drawEllipse(QRectF(9, 6, 30, 11))
            p.drawLine(QPointF(9, 11.5), QPointF(9, 37))
            p.drawLine(QPointF(39, 11.5), QPointF(39, 37))
            p.drawArc(QRectF(9, 31, 30, 11), 180*16, 180*16)
            st(acc, 3.2)
            curve=QPainterPath(QPointF(13, 28))
            curve.cubicTo(17, 19, 30, 19, 35, 27)
            curve.cubicTo(31, 34, 18, 34, 13, 28)
            p.drawPath(curve)
            p.setBrush(QColor(acc));p.setPen(Qt.NoPen);p.drawEllipse(QPointF(13, 28), 2.4, 2.4)
        elif name == 'wrapcorner':
            # Dwie ściany i linia załamania: szkic przechodzi przez narożnik.
            left=poly([(5, 10), (24, 18), (24, 43), (5, 35)])
            right=poly([(24, 18), (43, 10), (43, 35), (24, 43)])
            p.setBrush(soft);p.setPen(pen(ink, 2.4));p.drawPolygon(left)
            p.setBrush(Qt.NoBrush);p.drawPolygon(right)
            st(ink, 2.6);p.drawLine(QPointF(24, 18), QPointF(24, 43))
            st(acc, 3.4);p.drawPolyline(poly([(10, 27), (24, 33), (38, 27)]))
            p.setBrush(QColor(acc));p.setPen(Qt.NoPen)
            for point in ((10, 27), (38, 27)):p.drawEllipse(QPointF(*point), 2.2, 2.2)
        elif name == 'surface':
            lower = poly([(5, 30), (30, 30), (43, 40), (18, 40)]); upper = poly([(8, 10), (30, 10), (41, 19), (19, 19)])
            p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawPolygon(lower)
            p.setBrush(QColor(acc)); p.setPen(pen(acc, 2.2)); p.drawPolygon(upper)
            st(ink, 2.4); p.drawLine(QPointF(24, 22), QPointF(24, 28)); p.drawPolyline(poly([(20, 25), (24, 29), (28, 25)]))
        elif name == 'dist':
            fl(_circle(15, 22, 9), soft); st(ink, 2.4); p.drawEllipse(QPointF(15, 22), 9, 9); p.drawLine(QPointF(15, 18), QPointF(15, 26)); p.drawLine(QPointF(11, 22), QPointF(19, 22))
            st(ink, 2.6); p.drawLine(QPointF(42, 8), QPointF(42, 40))
            st(acc, 3.0); p.drawLine(QPointF(15, 22), QPointF(41, 22))
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(poly([(41, 22), (33, 18), (33, 26)]))
        elif name == 'detail':           # widok szczegółu: lupa nad fragmentem rysunku z literą
            st(ink, 2.0); p.drawPolyline(poly([(4, 40), (12, 30), (18, 34), (24, 22)]))
            fl(_circle(28, 20, 12), soft, ink, 2.6)
            st(acc, 2.4); p.drawPolyline(poly([(19, 27), (26, 17), (31, 21), (37, 12)]))
            st(ink, 4.0); p.drawLine(QPointF(37, 29), QPointF(45, 37))
            p.setPen(pen(acc, 2.0)); f = QFont('Arial'); f.setPixelSize(13); f.setBold(True); p.setFont(f); p.drawText(QRectF(2, 2, 14, 16), Qt.AlignCenter, 'A')
        elif name == 'dim':
            st(ink, 2.4); p.drawRect(QRectF(10, 7, 28, 14)); p.setBrush(soft); p.drawEllipse(QPointF(24, 14), 3.5, 3.5)
            st(ink, 2.0); p.drawLine(QPointF(10, 24), QPointF(10, 40)); p.drawLine(QPointF(38, 24), QPointF(38, 40))
            st(acc, 3.0); p.drawLine(QPointF(11, 34), QPointF(37, 34))
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(poly([(10, 34), (18, 30), (18, 38)])); p.drawPolygon(poly([(38, 34), (30, 30), (30, 38)]))
        elif name in ('drawing', 'autodrawing'):
            _draw_drawing(p, name, ink, acc, soft, pen)
        elif name == 'sheetdrawing':
            _draw_sheet_drawing(p, ink, acc, soft, pen)
        elif name in ('mate', 'align'):
            _draw_mate(p, name, ink, acc, soft, pen, '#7be0a8' if white else None)
        elif name in ('mdist', 'mangle', 'mrad', 'mprops'):
            _draw_measure(p, name, ink, acc, soft, pen)
        elif name == 'matchsize':
            _draw_matchsize(p, ink, acc, soft, pen)
        elif name == 'tilt':
            _draw_tilt(p, ink, acc, soft, pen)
        elif name == 'twist':
            _draw_twist(p, ink, acc, soft, pen)
        elif name == 'web':
            _draw_web(p, ink, acc, soft, pen)
        elif name == 'offplane':
            _draw_offplane(p, ink, acc, soft, pen)
        elif name == 'coil':
            _draw_coil(p, ink, acc, soft, pen)
        elif name == 'fastener':
            _draw_fastener(p, ink, acc, soft, pen)
        elif name == 'jar':
            _draw_jar(p, ink, acc, soft, pen)
        elif name in ('image', 'libimage'):
            _draw_image(p, ink, acc, soft, pen)
        elif name == 'cog':
            _draw_cog(p, ink, acc, soft, pen)
        elif name == 'enclosure':
            # obudowa: przerywana ramka (przestrzeń) wokół dwóch elementów, pomarańczowe narożniki
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(14, 22, 10, 12)); p.drawEllipse(QPointF(31, 28), 5, 5)
            pn = pen(ink, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawRect(QRectF(7, 13, 34, 28))
            p.setPen(pen(acc, 3.0))
            for x, y, dx, dy in ((7, 13, 1, 1), (41, 13, -1, 1), (7, 41, 1, -1), (41, 41, -1, -1)):
                p.drawLine(QPointF(x, y), QPointF(x + 6 * dx, y)); p.drawLine(QPointF(x, y), QPointF(x, y + 6 * dy))
        elif name == 'enccheck':
            # kontrola obudowy: obudowa z zielonym znacznikiem poprawności i pomarańczowym wykrzyknikiem
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(6, 11, 28, 26))
            p.setPen(pen(ink, 3.0)); p.drawPolyline(QPolygonF([QPointF(12, 24), QPointF(18, 30), QPointF(29, 17)]))
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(38, 36), 7, 7)
            p.setPen(pen(QColor(255, 255, 255), 2.2)); p.drawLine(QPointF(38, 32), QPointF(38, 37)); p.drawPoint(QPointF(38, 40))
        elif name == 'encpanel':
            # panel sterowania: ekran, pokrętło i przyciski (pomarańczowe)
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(4, 9, 40, 30))
            p.setBrush(QColor(255, 255, 255)); p.setPen(pen(ink, 1.8)); p.drawRect(QRectF(9, 14, 18, 11))
            p.setPen(pen(acc, 2.4)); p.drawEllipse(QPointF(35, 19.5), 4.6, 4.6); p.drawEllipse(QPointF(13, 32), 2.6, 2.6); p.drawEllipse(QPointF(23, 32), 2.6, 2.6)
        elif name == 'enccable':
            # prowadzenie przewodów: dwa złącza połączone pomarańczowym przewodem z uchwytem
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(4, 8, 12, 12)); p.drawRect(QRectF(32, 28, 12, 12))
            path = QPainterPath(QPointF(16, 14)); path.cubicTo(QPointF(30, 14), QPointF(18, 34), QPointF(32, 34))
            p.setBrush(Qt.NoBrush); p.setPen(pen(acc, 3.0)); p.drawPath(path)
            p.setPen(pen(ink, 1.8)); p.drawRect(QRectF(20, 20, 6, 6))
        elif name == 'encopt':
            # optymalizacja: obudowa przerywana dopasowana do mniejszej, pomarańczowa strzałka zmniejszania
            pn = pen(ink, 1.8); pn.setStyle(Qt.DashLine); p.setBrush(Qt.NoBrush); p.setPen(pn); p.drawRect(QRectF(4, 6, 40, 36))
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(10, 14, 22, 22))
            p.setPen(pen(acc, 2.6)); p.drawLine(QPointF(43, 41), QPointF(34, 37)); p.drawLine(QPointF(43, 41), QPointF(40, 33)); p.drawLine(QPointF(43, 41), QPointF(35, 43))
        elif name == 'encfit':
            # dopasowanie 3D: obły kształt obudowy otulający dwa komponenty (pomarańczowe)
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2))
            path = QPainterPath(QPointF(8, 30)); path.cubicTo(QPointF(4, 8), QPointF(40, 2), QPointF(42, 22)); path.cubicTo(QPointF(44, 40), QPointF(14, 46), QPointF(8, 30)); p.drawPath(path)
            p.setBrush(Qt.NoBrush); p.setPen(pen(acc, 2.4)); p.drawRect(QRectF(14, 18, 10, 10)); p.drawRect(QRectF(26, 22, 8, 10))
        elif name == 'encpart':
            # przegrody: wnętrze obudowy podzielone pomarańczową przegrodą na dwie komory
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(5, 9, 38, 30))
            p.setBrush(QColor(255, 255, 255)); p.setPen(pen(acc, 2.6)); p.drawRect(QRectF(21.5, 11, 4, 26))
        elif name == 'encext':
            # mocowania zewnętrzne: obudowa z dwoma uszami montażowymi (pomarańczowe) z otworami
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(13, 9, 22, 28))
            p.setBrush(QColor(255, 255, 255)); p.setPen(pen(acc, 2.4))
            for x in (4, 35):
                p.drawRoundedRect(QRectF(x, 29, 9, 12), 2, 2)
            p.setPen(pen(ink, 1.6)); p.drawEllipse(QPointF(8.5, 35), 1.9, 1.9); p.drawEllipse(QPointF(39.5, 35), 1.9, 1.9)
        elif name == 'encrib':
            # żebra wzmacniające: płyta w rzucie z trzema pomarańczowymi żebrami
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawPolygon(QPolygonF([QPointF(4, 34), QPointF(30, 42), QPointF(44, 30), QPointF(18, 22)]))
            p.setBrush(QColor(255, 255, 255)); p.setPen(pen(acc, 2.4))
            for k in range(3):
                x0, y0 = 11 + k * 9, 27 + k * 3
                p.drawPolygon(QPolygonF([QPointF(x0, y0), QPointF(x0 + 12, y0 - 9), QPointF(x0 + 12, y0 - 17), QPointF(x0, y0 - 8)]))
        elif name == 'encvent':
            # wentylacja: ścianka z rzędami otworów i pomarańczowe strzałki przepływu powietrza
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(7, 8, 26, 32))
            p.setBrush(QColor(255, 255, 255)); p.setPen(pen(ink, 1.6))
            for y in (15, 24, 33):
                for x in (14, 26):
                    p.drawEllipse(QPointF(x, y), 2.8, 2.8)
            p.setPen(pen(acc, 2.6))
            for y in (17, 31):
                p.drawLine(QPointF(36, y), QPointF(44, y)); p.drawPolyline(QPolygonF([QPointF(41, y - 3), QPointF(44, y), QPointF(41, y + 3)]))
        elif name == 'enchole':
            # otwór na element: ścianka z wycięciem złącza i pomarańczowa strzałka kierunku wycięcia
            p.setBrush(QColor(soft)); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(8, 9, 26, 32))
            p.setBrush(QColor(255, 255, 255)); p.drawRoundedRect(QRectF(13, 20, 16, 9), 4, 4)
            p.setPen(pen(acc, 3.0)); p.drawLine(QPointF(43, 24.5), QPointF(32, 24.5))
            p.drawPolyline(QPolygonF([QPointF(36, 20.5), QPointF(31.5, 24.5), QPointF(36, 28.5)]))
        elif name == 'gear':
            _draw_gear(p, 'tool', ink, acc, soft, pen)
        elif name == 'gearpair':
            _draw_gear(p, 'pair', ink, acc, soft, pen)
        elif name == 'gearsim':
            _draw_gear(p, 'sim', ink, acc, soft, pen)
        elif name == 'gearsys':
            _draw_gearsys(p, 'sys', ink, acc, soft, pen)
        elif name == 'link':
            _draw_link(p, ink, acc, soft, pen)
        elif name == 'color':
            # kolor: cztery kwadraciki palety, pomarańczowy wybrany (gruba ramka)
            _draw_color(p, ink, acc, pen)
        elif name == 'bool':
            a2, b2 = _rounded(6, 9, 25, 25, 4), _rounded(17, 15, 25, 25, 4)
            fl(a2, soft); fl(b2, QColor(0, 0, 0, 0))
            fl(a2.intersected(b2), QColor(acc), acc, 1.2)
            st(ink, 2.6); p.drawPath(a2); p.drawPath(b2)
        elif name == 'chamfer_tool':
            path2 = _poly_path([(8, 40), (8, 10), (26, 10), (40, 24), (40, 40)])
            fl(path2, soft)
            st(acc, 3.0); p.drawLine(26, 10, 40, 24)
        elif name in ('mod', 'fillet_tool'):
            path = QPainterPath(); path.moveTo(8, 40); path.lineTo(8, 14); path.lineTo(24, 14); path.arcTo(QRectF(12, 14, 24, 24), 90, -90); path.lineTo(40, 40); path.closeSubpath()
            path2 = QPainterPath(); path2.moveTo(8, 40); path2.lineTo(8, 10); path2.lineTo(24, 10); path2.arcTo(QRectF(8, 10, 32, 32), 90, -90); path2.lineTo(40, 40); path2.closeSubpath()
            fl(path2, soft)
            st(acc, 3.0); p.drawArc(QRectF(8, 10, 32, 32), 90 * 16, -90 * 16)
        elif name == 'split':
            # bryła rozcięta na dwie części (lekko rozsunięte), pomarańczowa linia cięcia w szczelinie
            fl(_poly_path([(5, 15), (21, 15), (17, 41), (5, 41)]), soft)
            fl(_poly_path([(27, 15), (43, 15), (43, 41), (23, 41)]), soft)
            st(acc, 3.0); p.drawLine(QPointF(25.5, 5), QPointF(19.5, 45))
        elif name == 'mirror':
            fl(QPainterPath(), QColor(0, 0, 0, 0))
            tri = QPainterPath(); tri.moveTo(21, 10); tri.lineTo(21, 40); tri.lineTo(5, 40); tri.closeSubpath()
            tri2 = QPainterPath(); tri2.moveTo(27, 10); tri2.lineTo(27, 40); tri2.lineTo(43, 40); tri2.closeSubpath()
            fl(tri, soft); fl(tri2, QColor(acc), acc, 2.0)
            pn = pen(ink, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawLine(QPointF(24, 5), QPointF(24, 44))
        elif name in ('undo', 'redo'):
            flip = name == 'redo'
            m = (lambda x: 48 - x) if flip else (lambda x: x)
            st(ink, 3.0)
            p.drawPolyline(poly([(m(15), 11), (m(7), 19), (m(15), 27)]))
            path = QPainterPath(); path.moveTo(m(8), 19); path.lineTo(m(28), 19); path.cubicTo(m(41), 19, m(41), 38, m(28), 38); path.lineTo(m(20), 38)
            p.drawPath(path)
        elif name.startswith('s_'):
            dot = lambda x, y, c=None: (p.setBrush(QColor(c or acc)), p.setPen(pen('#ffffff' if white else '#ffffff', 1.6)), p.drawEllipse(QPointF(x, y), 3.6, 3.6))
            sh = name[2:]
            if sh == 'line':
                st(ink, 3.0); p.drawLine(QPointF(10, 38), QPointF(38, 10)); dot(10, 38); dot(38, 10)
            elif sh == 'rect':
                fl(_rounded(8, 13, 32, 22, 2), soft); dot(8, 13); dot(40, 35)
            elif sh == 'circle':
                fl(_circle(24, 24, 15), soft); st(acc, 2.4); p.drawLine(QPointF(24, 24), QPointF(34.6, 13.4)); dot(24, 24, ink); dot(34.6, 13.4)
            elif sh == 'text':
                st(ink, 3.4); p.drawLine(QPointF(11, 12), QPointF(37, 12)); p.drawLine(QPointF(24, 12), QPointF(24, 38))
                st(acc, 3.0); p.drawLine(QPointF(17, 40), QPointF(31, 40))
            elif sh == 'ellipse':
                path = QPainterPath(); path.addEllipse(QRectF(6, 14, 36, 20)); fl(path, soft); dot(24, 24, acc)
            elif sh == 'slot':
                path = QPainterPath(); path.addRoundedRect(QRectF(6, 15, 36, 18), 9, 9); fl(path, soft); dot(15, 24); dot(33, 24)
            elif sh == 'polygon':
                pts = [(24 + 16 * math.sin(2 * math.pi * k / 5), 25 - 16 * math.cos(2 * math.pi * k / 5)) for k in range(5)]
                path = QPainterPath(); path.addPolygon(poly(pts + [pts[0]])); fl(path, soft); dot(24, 25, ink); dot(*pts[0])
            elif sh == 'arc':
                st(ink, 3.0); p.drawArc(QRectF(7, 17, 34, 34), 28 * 16, 124 * 16); dot(10.5, 30); dot(37.5, 30); dot(24, 17, ink)
            elif sh == 'point':
                st(ink, 2.4); p.drawLine(QPointF(24, 8), QPointF(24, 40)); p.drawLine(QPointF(8, 24), QPointF(40, 24)); dot(24, 24)
            elif sh == 'construction':
                pn = pen(acc, 3.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawLine(QPointF(9, 38), QPointF(39, 10)); dot(9, 38, ink); dot(39, 10, ink)
            elif sh == 'measure':
                st(ink, 2.6); p.drawLine(QPointF(8, 31), QPointF(40, 31)); p.drawLine(QPointF(8, 24), QPointF(8, 38)); p.drawLine(QPointF(40, 24), QPointF(40, 38))
                st(acc, 3.0); p.drawLine(QPointF(15, 17), QPointF(33, 17)); p.drawPolyline(poly([(19, 13), (14, 17), (19, 21)])); p.drawPolyline(poly([(29, 13), (34, 17), (29, 21)]))
            elif sh == 'offset':
                fl(_rounded(15, 17, 18, 14, 2), soft)
                pn = pen(acc, 2.6); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(6, 8, 36, 32), 5, 5)
                st(acc, 2.4); p.drawLine(QPointF(33, 24), QPointF(41, 24)); p.drawPolyline(poly([(38, 21), (41.5, 24), (38, 27)]))
            elif sh == 'sfillet':
                pn = pen(ink, 2.2); pn.setStyle(Qt.DashLine); p.setPen(pn); p.setBrush(Qt.NoBrush); p.drawPolyline(poly([(9, 22), (9, 9), (22, 9)]))
                st(ink, 2.8); p.drawLine(QPointF(9, 40), QPointF(9, 26)); p.drawLine(QPointF(26, 9), QPointF(40, 9))
                arc = QPainterPath(); arc.moveTo(9, 26); arc.arcTo(QRectF(9, 9, 34, 34), 180, -90)
                st(acc, 3.2); p.drawPath(arc); dot(9, 26); dot(26, 9)
            elif sh == 'smirror':
                # lustro szkicu: kształt, przerywana oś i jego odbicie (pomarańczowe)
                st(ink, 2.8); p.drawPolyline(poly([(20, 10), (8, 38), (20, 38)]))
                st(acc, 2.8); p.drawPolyline(poly([(28, 10), (40, 38), (28, 38)]))
                pn = pen(ink, 2.0); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawLine(QPointF(24, 5), QPointF(24, 44))
                dot(20, 10); dot(28, 10)
            elif sh == 'sjoin':
                # połącz szkice: cztery osobne odcinki, które stają się jednym obrysem (pomarańczowe węzły)
                st(ink, 2.8); p.drawLine(QPointF(10, 10), QPointF(38, 10)); p.drawLine(QPointF(38, 10), QPointF(38, 38))
                st(acc, 2.8); p.drawLine(QPointF(38, 38), QPointF(10, 38)); p.drawLine(QPointF(10, 38), QPointF(10, 10))
                dot(10, 10); dot(38, 10); dot(38, 38); dot(10, 38)
            elif sh == 'sdim':
                # wymiar: dwa okręgi i linia wymiarowa ze strzałkami między ich środkami
                st(ink, 2.4); p.drawEllipse(QPointF(11, 30), 6, 6); p.drawEllipse(QPointF(37, 30), 6, 6)
                st(acc, 2.6); p.drawLine(QPointF(11, 14), QPointF(37, 14)); p.drawLine(QPointF(11, 9), QPointF(11, 24)); p.drawLine(QPointF(37, 9), QPointF(37, 24))
                p.drawPolyline(poly([(16, 10), (11.5, 14), (16, 18)])); p.drawPolyline(poly([(32, 10), (36.5, 14), (32, 18)]))
                dot(11, 30, ink); dot(37, 30, ink)
            elif sh == 'sfit':
                # dopasowanie szkicu: ściana (prostokąt) i mały szkic przesuwany na jej środek
                st(ink, 2.4); p.drawRect(QRectF(5, 13, 38, 28))
                st(acc, 2.6); p.drawEllipse(QPointF(24, 27), 6, 6); p.drawLine(QPointF(10, 6), QPointF(19, 15))
                p.drawPolyline(poly([(13, 15), (19, 15), (19, 9)]))
                dot(24, 27)
            elif sh == 'salign':
                # wyrównanie szkicu: krawędź wzorcowa i linia szkicu dosunięta do niej
                st(ink, 3.0); p.drawLine(QPointF(6, 40), QPointF(42, 40))
                st(acc, 2.8); p.drawRect(QRectF(12, 14, 22, 22))
                p.drawLine(QPointF(23, 4), QPointF(23, 11)); p.drawPolyline(poly([(19, 8), (23, 12), (27, 8)]))
            elif sh == 'trim':
                st(ink, 2.8); p.drawLine(QPointF(14, 14), QPointF(40, 36)); p.drawLine(QPointF(14, 34), QPointF(40, 12))
                st(acc, 2.6); p.drawEllipse(QPointF(11, 12), 4.5, 4.5); p.drawEllipse(QPointF(11, 36), 4.5, 4.5)
        elif name in ('move', 'rotate'):
            if name == 'move':
                st(ink, 2.8)
                for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                    p.drawLine(QPointF(24, 24), QPointF(24 + dx * 16, 24 + dy * 16))
                    tip = (24 + dx * 18, 24 + dy * 18)
                    p.drawPolyline(poly([(tip[0] - dx * 6 - dy * 5, tip[1] - dy * 6 + dx * 5), tip, (tip[0] - dx * 6 + dy * 5, tip[1] - dy * 6 - dx * 5)]))
                p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 24), 4.2, 4.2)
            else:
                st(ink, 3.0); p.drawArc(QRectF(9, 9, 30, 30), 40 * 16, 270 * 16)
                p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(poly([(36, 10), (38, 22), (27, 17)]))
        elif name == 'cline':
            # linia konstrukcyjna wymiaru: purpurowa przerywana z kreskami na końcach i wartością
            pn = QPen(QColor('#9b30c8'), 3.0, Qt.DashLine, Qt.RoundCap); p.setPen(pn); p.drawLine(QPointF(7, 30), QPointF(41, 30))
            st('#9b30c8', 3.0); p.drawLine(QPointF(7, 22), QPointF(7, 38)); p.drawLine(QPointF(41, 22), QPointF(41, 38))
            p.setBrush(QColor('#ffffff')); p.setPen(QPen(QColor('#9b30c8'), 2.0)); p.drawRoundedRect(QRectF(14, 7, 20, 13), 3, 3)
            st('#9b30c8', 2.2); p.drawLine(QPointF(19, 13.5), QPointF(29, 13.5))
        elif name in ('step', 'stl', 'svg', 'dxf'):
            # plik importu: kartka z zagiętym rogiem i rodzajem pliku
            sheet = QPainterPath(); sheet.moveTo(10, 5); sheet.lineTo(30, 5); sheet.lineTo(39, 14); sheet.lineTo(39, 43); sheet.lineTo(10, 43); sheet.closeSubpath()
            fl(sheet, soft)
            st(ink, 2.0); p.drawPolyline(poly([(30, 5), (30, 14), (39, 14)]))
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawRoundedRect(QRectF(5, 22, 38, 15), 3, 3)
            font = QFont('Segoe UI'); font.setPixelSize(11); font.setBold(True); p.setFont(font)
            p.setPen(QColor('#ffffff')); p.drawText(QRectF(5, 22, 38, 15), Qt.AlignCenter, name.upper())
        elif name in ('eye', 'eyeoff'):
            eye = QPainterPath(); eye.moveTo(4, 24); eye.cubicTo(13, 9, 35, 9, 44, 24); eye.cubicTo(35, 39, 13, 39, 4, 24); eye.closeSubpath()
            fl(eye, soft)
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 24), 6, 6)
            if name == 'eyeoff':
                st(acc, 3.4); p.drawLine(QPointF(8, 41), QPointF(40, 7))
        elif name in ('lock', 'unlock'):
            st(ink, 3.0)
            sh = QPainterPath(); sh.moveTo(15, 22); sh.lineTo(15, 16); sh.arcTo(QRectF(15, 6, 18, 20), 180, -180)
            if name == 'lock':
                sh.lineTo(33, 22)
            else:
                sh.lineTo(33, 14)
            p.drawPath(sh)
            fl(_rounded(10, 22, 28, 20, 4), soft)
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 31), 3.2, 3.2)
        elif name == 'solid':
            top = QPainterPath(); top.moveTo(24, 7); top.lineTo(41, 15); top.lineTo(24, 23); top.lineTo(7, 15); top.closeSubpath()
            left = QPainterPath(); left.moveTo(7, 15); left.lineTo(24, 23); left.lineTo(24, 42); left.lineTo(7, 33); left.closeSubpath()
            right = QPainterPath(); right.moveTo(41, 15); right.lineTo(24, 23); right.lineTo(24, 42); right.lineTo(41, 33); right.closeSubpath()
            fl(left, soft); fl(right, QColor(0, 0, 0, 0)); fl(top, QColor(acc), acc, 2.0)
            st(ink, 2.6); p.drawPath(left); p.drawPath(right)
        elif name == 'trash':
            st(ink, 2.8); p.drawLine(QPointF(9, 13), QPointF(39, 13)); p.drawPolyline(poly([(19, 13), (19, 8), (29, 8), (29, 13)]))
            body = QPainterPath(); body.moveTo(12, 13); body.lineTo(14, 41); body.lineTo(34, 41); body.lineTo(36, 13)
            fl(body, soft)
            st(acc, 2.6); p.drawLine(QPointF(20, 20), QPointF(20, 34)); p.drawLine(QPointF(28, 20), QPointF(28, 34))
        elif name == 'home':
            path = QPainterPath(); path.moveTo(7, 24); path.lineTo(24, 8); path.lineTo(41, 24); path.lineTo(36, 24); path.lineTo(36, 40); path.lineTo(12, 40); path.lineTo(12, 24); path.closeSubpath()
            fl(path, soft)
            fl(_rounded(20, 28, 8, 12, 1.5), QColor(acc), acc, 1.2)
        elif name == 'persp':
            # perspektywa: sześcian, którego tylna ściana jest mniejsza (krawędzie zbiegają się do punktu)
            fl(_poly_path([(6, 14), (30, 14), (30, 40), (6, 40)]), soft)
            p.drawPolygon(poly([(22, 8), (36, 8), (36, 24), (22, 24)]))
            st(acc, 2.4)
            for a, b in (((6, 14), (22, 8)), ((30, 14), (36, 8)), ((30, 40), (36, 24))):
                p.drawLine(QPointF(*a), QPointF(*b))
            p.setPen(Qt.NoPen); p.setBrush(QColor(acc)); p.drawEllipse(QPointF(42, 4.5), 2.6, 2.6)
        elif name == 'keyboard':
            # klawiatura: obudowa z rzędami klawiszy i długim spacjonem w kolorze akcentu
            fl(_rounded(4, 12, 40, 26, 4), soft)
            st(ink, 2.4)
            for row, y in enumerate((18, 24)):
                for k in range(5 if row == 0 else 4):
                    x = 9 + k * 7 + (3 if row else 0)
                    p.drawPoint(QPointF(x, y))
            st(acc, 3.2); p.drawLine(QPointF(15, 32), QPointF(33, 32))
        elif name == 'grid':
            st(ink, 2.4)
            for k in (9, 19, 29, 39):
                p.drawLine(QPointF(k, 8), QPointF(k, 40)); p.drawLine(QPointF(8, k), QPointF(40, k))
            st(acc, 3.0); p.drawLine(QPointF(24, 6), QPointF(24, 42)); p.drawLine(QPointF(6, 24), QPointF(42, 24))
        elif name == 'vent':
            # wentylacja: perforowana płyta (kratka) z otworami w układzie sześciokątnym, jeden otwór pomarańczowy
            fl(_rounded(5, 7, 38, 34, 4), soft)
            for r_ in range(3):
                for c_ in range(4 - (r_ % 2)):
                    q = QPointF(12 + c_ * 8 + (4 if r_ % 2 else 0), 15 + r_ * 9)
                    p.setPen(pen(ink, 1.8)); p.setBrush(QColor(255, 255, 255) if (r_, c_) != (2, 3) else QColor(acc)); p.drawEllipse(q, 2.7, 2.7)
        elif name == 'tex':
            # tekstury: płyta w rzucie izometrycznym z wypukłymi piramidkami, jedna pomarańczowa
            P = lambda pts: QPolygonF([QPointF(*q) for q in pts])
            p.setPen(pen(ink, 2.2)); p.setBrush(soft); p.drawPolygon(P([(4, 24), (24, 14), (44, 24), (24, 34)]))
            p.setBrush(QColor(255, 255, 255, 70) if white else QColor('#c3d8ee')); p.drawPolygon(P([(4, 24), (24, 34), (24, 42), (4, 32)]))
            p.setBrush(QColor(255, 255, 255, 100) if white else QColor('#a9c6e4')); p.drawPolygon(P([(24, 34), (44, 24), (44, 32), (24, 42)]))
            for (cx, cy), hot in (((15, 24), False), ((30, 25), True)):
                base = ((cx - 6, cy), (cx, cy + 3), (cx + 6, cy), (cx, cy - 3)); apex = (cx, cy - 9)
                p.setPen(pen(ink, 1.6)); p.setBrush(QColor(acc) if hot else QColor(255, 255, 255))
                p.drawPolygon(P([base[0], base[1], apex])); p.setBrush(QColor(255, 220, 160) if hot else QColor(232, 240, 250))
                p.drawPolygon(P([base[1], base[2], apex]))
        elif name == 'pattern':
            for r in range(2):
                for c in range(2):
                    fl(_rounded(7 + c * 18, 7 + r * 18, 14, 14, 3), QColor(acc) if (r, c) == (0, 0) else soft)
        elif name == 'cut':
            fl(_rounded(8, 14, 32, 26, 3), soft)
            st(acc, 3.0); p.drawEllipse(QPointF(24, 27), 7, 7); p.drawLine(QPointF(24, 20), QPointF(24, 6)); p.drawPolyline(poly([(18, 13), (24, 20), (30, 13)]))
        elif name == 'text':
            st(ink, 3.4); p.drawLine(QPointF(11, 12), QPointF(37, 12)); p.drawLine(QPointF(24, 12), QPointF(24, 38))
            st(acc, 3.0); p.drawLine(QPointF(17, 40), QPointF(31, 40))
        elif name == 'history':
            st(ink, 2.4); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(24, 24), 16, 16)
            st(acc, 3.0); p.drawLine(QPointF(24, 24), QPointF(24, 13)); p.drawLine(QPointF(24, 24), QPointF(32, 28))
            st(acc, 3.0); p.drawPolyline(poly([(6, 12), (8, 21), (16, 18)]))
        elif name in ('libobj', 'libsketch', 'libimport', 'libtake', 'libplace', 'libfile', 'libsketchfile'):
            # biblioteka: półka z książkami-segregatorami; obiekt = sześcian, szkic = kontur, import = strzałka w dół
            if name in ('libobj', 'libsketch'):
                p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawRoundedRect(QRectF(5, 7, 38, 34), 4, 4)
                st(ink, 2.2); p.drawLine(QPointF(5, 16), QPointF(43, 16))
                for x in (11, 16):
                    p.drawLine(QPointF(x, 9.5), QPointF(x, 13.5))
            if name in ('libobj', 'libfile'):
                top = poly([(24, 19), (35, 24), (24, 29), (13, 24)]) if name == 'libobj' else poly([(24, 8), (38, 15), (24, 22), (10, 15)])
                dy = 0 if name == 'libobj' else 0
                p.setBrush(QColor(acc)); p.setPen(pen(ink, 2.0)); p.drawPolygon(top)
                if name == 'libobj':
                    p.setBrush(soft); p.drawPolygon(poly([(13, 24), (24, 29), (24, 38), (13, 33)])); p.drawPolygon(poly([(35, 24), (24, 29), (24, 38), (35, 33)]))
                else:
                    p.setBrush(soft); p.drawPolygon(poly([(10, 15), (24, 22), (24, 40), (10, 33)])); p.drawPolygon(poly([(38, 15), (24, 22), (24, 40), (38, 33)]))
            if name in ('libsketch', 'libsketchfile'):
                y0 = 20 if name == 'libsketch' else 8
                h = 18 if name == 'libsketch' else 32
                st(ink, 2.4); p.drawRoundedRect(QRectF(11, y0, 26, h), 3, 3)
                st(acc, 2.8); p.drawEllipse(QPointF(24, y0 + h / 2), h / 4, h / 4)
                p.setBrush(QColor(acc)); p.setPen(Qt.NoPen)
                for q in ((11, y0), (37, y0), (11, y0 + h), (37, y0 + h)):
                    p.drawEllipse(QPointF(*q), 2.4, 2.4)
            if name == 'libimport':
                fl(_rounded(8, 24, 32, 18, 3), soft, ink, 2.4)
                st(acc, 3.2); p.drawLine(QPointF(24, 5), QPointF(24, 30)); p.drawPolyline(poly([(16, 22), (24, 30), (32, 22)]))
            if name in ('libtake', 'libplace'):
                fl(_rounded(5, 26, 22, 16, 3), soft, ink, 2.2)            # pole robocze
                p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawRoundedRect(QRectF(27, 5, 16, 16), 3, 3)   # biblioteka
                st(ink, 1.8); p.drawLine(QPointF(27, 10), QPointF(43, 10))
                st(acc, 3.0)
                if name == 'libtake':      # z pola do biblioteki
                    p.drawLine(QPointF(16, 26), QPointF(16, 13)); p.drawLine(QPointF(16, 13), QPointF(26, 13)); p.drawPolyline(poly([(21, 8.5), (26, 13), (21, 17.5)]))
                else:                       # z biblioteki na pole
                    p.drawLine(QPointF(35, 21), QPointF(35, 34)); p.drawLine(QPointF(35, 34), QPointF(25, 34)); p.drawPolyline(poly([(30, 29.5), (25, 34), (30, 38.5)]))
        elif name in ('libback', 'libhome'):
            if name == 'libback':
                st(ink, 3.2); p.drawLine(QPointF(38, 24), QPointF(11, 24)); p.drawPolyline(poly([(21, 13), (10, 24), (21, 35)]))
            else:
                p.setBrush(soft); p.setPen(pen(ink, 2.6)); p.drawPolygon(poly([(8, 23), (24, 9), (40, 23), (36, 23), (36, 40), (12, 40), (12, 23)]))
                p.setBrush(QColor(acc)); p.setPen(pen(ink, 2.0)); p.drawRect(QRectF(20, 29, 8, 11))
        elif name in ('folder', 'folderadd'):
            body = QPainterPath()
            body.moveTo(6, 15); body.lineTo(6, 37); body.quadTo(6, 40, 9, 40); body.lineTo(39, 40); body.quadTo(42, 40, 42, 37)
            body.lineTo(42, 18); body.quadTo(42, 15, 39, 15); body.lineTo(23, 15); body.lineTo(19, 10); body.lineTo(9, 10)
            body.quadTo(6, 10, 6, 13); body.closeSubpath()
            p.setBrush(soft); p.setPen(pen(ink, 2.4)); p.drawPath(body)
            st(ink, 2.0); p.drawLine(QPointF(6, 20), QPointF(42, 20))
            if name == 'folderadd':
                st(acc, 3.0); p.drawLine(QPointF(24, 24), QPointF(24, 36)); p.drawLine(QPointF(18, 30), QPointF(30, 30))
            else:
                st(acc, 2.6); p.drawLine(QPointF(14, 30), QPointF(34, 30))
        elif name == 'section':
            _draw_section(p,ink,acc,soft,pen)
        elif name == 'scale':
            # mały i duży kwadrat ze wspólnym narożnikiem, pomarańczowa strzałka po przekątnej - zmiana rozmiaru
            dash = pen(ink, 2.2); dash.setStyle(Qt.DashLine); dash.setDashPattern([2.4, 1.8])
            p.setBrush(Qt.NoBrush); p.setPen(dash); p.drawRect(QRectF(7, 7, 34, 34))
            p.setBrush(soft); p.setPen(pen(ink, 2.6)); p.drawRect(QRectF(7, 25, 16, 16))
            st(acc, 3.0); p.drawLine(QPointF(20, 28), QPointF(37, 11))
            p.drawPolyline(poly([(28, 11), (37, 11), (37, 20)]))
        elif name == 'layers':
            for k, y in enumerate((30, 20, 10)):
                q = poly([(24, y + 8), (42, y), (24, y - 8 + 0), (6, y)])
                p.setBrush(soft if k else QColor(acc)); p.setPen(pen(ink if k else acc, 2.4)); p.drawPolygon(poly([(24, y + 9), (42, y), (24, y - 9), (6, y)]))
    elif kind == 'f_about':
        p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE, 2.6)); p.drawEllipse(QPointF(24, 24), 17, 17)
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(24, 15), 2.8, 2.8)
        p.setPen(pen(BLUE, 3.6)); p.drawLine(QPointF(24, 22), QPointF(24, 34))
    elif kind == 'f_help':
        fill(_rounded(7, 9, 34, 30, 3), '#ffffff', BLUE)
        p.setPen(pen(BLUE, 2.2)); p.drawLine(QPointF(24, 9), QPointF(24, 39))
        p.setPen(pen(BLUE_SOFT, 2.4))
        for y in (17, 23, 29):
            p.drawLine(QPointF(11, y), QPointF(20, y)); p.drawLine(QPointF(28, y), QPointF(37, y))
        p.setBrush(QColor(ORANGE)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(31, 9), QPointF(37, 9), QPointF(37, 21), QPointF(34, 18), QPointF(31, 21)]))
    elif kind in ('xray', 'xray_w'):
        ink = '#ffffff' if kind == 'xray_w' else '#324c68'
        p.setBrush(Qt.NoBrush)
        dashed = pen(ink, 1.8); dashed.setStyle(Qt.DashLine)
        p.setPen(dashed)
        p.drawRect(QRectF(15, 6, 24, 24)); p.drawLine(QPointF(15, 6), QPointF(6, 15)); p.drawLine(QPointF(39, 6), QPointF(30, 15)); p.drawLine(QPointF(39, 30), QPointF(30, 39))
        p.setPen(pen(ink, 2.4))
        p.drawRect(QRectF(6, 15, 24, 24)); p.drawLine(QPointF(6, 15), QPointF(15, 6)); p.drawLine(QPointF(30, 15), QPointF(39, 6)); p.drawLine(QPointF(30, 39), QPointF(39, 30))
        p.drawLine(QPointF(30, 15), QPointF(39, 6)); p.drawLine(QPointF(39, 6), QPointF(39, 30))
    elif kind.startswith('v_'):
        dot = lambda x, y, c=ORANGE: (p.setBrush(QColor(c)), p.setPen(Qt.NoPen), p.drawEllipse(QPointF(x, y), 3.2, 3.2))
        thin = lambda c=BLUE, w=2.2: (p.setBrush(Qt.NoBrush), p.setPen(pen(c, w)))
        if kind == 'v_rect2':
            fill(_rounded(8, 12, 32, 24, 2), BLUE_SOFT, BLUE); dot(8, 12); dot(40, 36)
        elif kind == 'v_rectC':
            fill(_rounded(8, 12, 32, 24, 2), BLUE_SOFT, BLUE); thin(ORANGE, 1.8); p.drawLine(QPointF(24, 24), QPointF(40, 12)); dot(24, 24, GREEN); dot(40, 12)
        elif kind == 'v_rect3':
            poly = QPolygonF([QPointF(6, 30), QPointF(26, 12), QPointF(42, 24), QPointF(22, 42)])
            p.setBrush(QColor(BLUE_SOFT)); p.setPen(pen(BLUE)); p.drawPolygon(poly); dot(6, 30); dot(26, 12); dot(22, 42)
        elif kind == 'v_circle':
            fill(_circle(24, 24, 15), BLUE_SOFT, BLUE); thin(ORANGE, 1.8); p.drawLine(QPointF(24, 24), QPointF(39, 24)); dot(24, 24, GREEN); dot(39, 24)
        elif kind == 'v_circle2':
            fill(_circle(24, 24, 15), BLUE_SOFT, BLUE); thin(ORANGE, 1.8); p.drawLine(QPointF(9, 24), QPointF(39, 24)); dot(9, 24); dot(39, 24)
        elif kind == 'v_circle3':
            fill(_circle(24, 24, 15), BLUE_SOFT, BLUE); dot(24, 9); dot(10.8, 31.5); dot(37.2, 31.5)
        elif kind == 'v_slot':
            path = QPainterPath(); path.addRoundedRect(QRectF(5, 15, 38, 18), 9, 9); fill(path, BLUE_SOFT, BLUE)
            thin(ORANGE, 1.8); p.drawLine(QPointF(14, 24), QPointF(34, 24)); dot(14, 24); dot(34, 24)
        elif kind == 'v_slotC':
            path = QPainterPath(); path.addRoundedRect(QRectF(5, 15, 38, 18), 9, 9); fill(path, BLUE_SOFT, BLUE)
            thin(ORANGE, 1.8); p.drawLine(QPointF(24, 24), QPointF(34, 24))
            pn = pen(ORANGE, 1.6); pn.setStyle(Qt.DashLine); p.setPen(pn); p.drawLine(QPointF(14, 24), QPointF(24, 24))
            dot(24, 24, GREEN); dot(34, 24)
        elif kind == 'v_tan':
            thin(INK, 2.4); p.drawLine(QPointF(6, 42), QPointF(42, 42)); p.drawLine(QPointF(6, 42), QPointF(6, 6))
            fill(_circle(22, 26, 16), BLUE_SOFT, BLUE); dot(6, 26, GREEN); dot(22, 42, GREEN)
    elif kind == 'check':
        p.setPen(pen('#ffffff', 4)); p.drawPolyline(QPolygonF([QPointF(11, 25), QPointF(21, 35), QPointF(38, 14)]))
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def badge(kind: str, color: str = BLUE, size: int = 34, plain: bool = False) -> QPixmap:
    """Okrągła plakietka z ikoną (nagłówek panelu)."""
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.transparent)
    if plain:       # sama grafika, bez zaokrąglonego kwadratu
        pm = pixmap(kind, size, scale)
        pm.setDevicePixelRatio(scale)
        return pm
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    tint, edge = QColor(color), QColor(color)
    tint.setAlpha(34); edge.setAlpha(120)
    p.setBrush(tint); p.setPen(QPen(edge, 1.4 * scale))
    p.drawRoundedRect(QRectF(scale, scale, (size - 2) * scale, (size - 2) * scale), 10 * scale, 10 * scale)
    p.end()
    kind = {'one': 't_extrude', 'union': 't_bool', 'fillet': 't_mod', 'chamfer': 't_mod', 'mirror': 't_mirror', 'sym': 't_mirror',
            'sketch': 't_sketch', 'extrude': 't_extrude', 'bool': 't_bool'}.get(kind, kind)
    inner = pixmap(kind, size - 8, scale)
    q = QPainter(pm)
    q.drawPixmap(4 * scale, 4 * scale, inner)
    q.end()
    pm.setDevicePixelRatio(scale)
    return pm


def _draw_thread_icon(p, kind, pen, fill):
    """Ikony gwintu: nagłówek panelu, wewnętrzny / zewnętrzny, prawy / lewy, cała długość / określona."""
    blue, soft, orange, ink = QColor(BLUE), QColor(BLUE_SOFT), QColor(ORANGE), QColor(INK)

    def stripes(x0, x1, ys, slope, colour, width=2.4):
        p.setPen(pen(colour, width))
        for y in ys:
            p.drawLine(QPointF(x0, y + slope), QPointF(x1, y - slope))

    if kind in ('x_thread', 'th_out'):
        p.setBrush(soft); p.setPen(pen(blue, 2.4)); p.drawPolygon(QPolygonF([QPointF(*q) for q in ((12, 5), (36, 5), (40, 11), (36, 17), (12, 17), (8, 11))]))
        p.drawRect(QRectF(16, 17, 16, 27))
        stripes(16, 32, (22, 28, 34, 40), 2.6, orange)
    elif kind == 'th_in':
        fill(_rounded(5, 7, 38, 36, 3), BLUE_SOFT, BLUE)
        p.setBrush(QColor('#ffffff')); p.setPen(pen(blue, 2.2)); p.drawRect(QRectF(17, 7, 14, 36))
        stripes(17, 31, (13, 20, 27, 34), 2.4, orange)
    elif kind in ('th_rh', 'th_lh'):
        p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawRect(QRectF(17, 6, 14, 36))
        stripes(17, 31, (12, 19, 26, 33, 40), 2.6 if kind == 'th_rh' else -2.6, orange)
        p.setPen(pen(ink, 2.2)); p.setBrush(Qt.NoBrush)
        arc = QPainterPath()
        rect = QRectF(5, 18, 38, 14)
        arc.arcMoveTo(rect, 200); arc.arcTo(rect, 200, 140 if kind == 'th_rh' else -140)
        p.drawPath(arc)
    elif kind in ('th_full', 'th_len'):
        p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawRect(QRectF(6, 15, 36, 18))
        span = (6, 42) if kind == 'th_full' else (6, 26)
        p.setPen(pen(orange, 2.4))
        for x in range(int(span[0]) + 3, int(span[1]), 5):
            p.drawLine(QPointF(x - 2, 33), QPointF(x + 2, 15))
        p.setPen(pen(ink, 2.0))
        p.drawLine(QPointF(span[0], 40), QPointF(span[1], 40))
        for x in span:
            p.drawLine(QPointF(x, 37), QPointF(x, 43))


# ---------------------------------------------------------------------------------------------------------------
# sklejka: narzędzia (t_ply...), nagłówki paneli (x_ply...) i obrazki pól
# ---------------------------------------------------------------------------------------------------------------
PLY_TOOLS = ('ply', 'ply_wall', 'ply_between', 'ply_joints', 'ply_cut', 'plydrawing', 'ply_unfold', 'ply_fold', 'tabwall')
PLY_HEADERS = {'x_ply': 'ply', 'x_plywall': 'ply_wall', 'x_plybetween': 'ply_between', 'x_plyjoints': 'ply_joints', 'x_plycut': 'ply_cut', 'x_plydrawing': 'plydrawing', 'x_tabwall': 'tabwall'}
PLY_ICONS = ('pm_laser', 'pm_cnc', 'pm_print', 'pl_up', 'pl_down', 'pl_thick', 'pw_on', 'pw_side', 'pw_height', 'pb_h', 'pb_v', 'pb_count',
             'pb_pos', 'pj_width', 'pj_fit', 'pj_tool', 'pj_depth', 'pc_sheet', 'pc_kerf', 'pc_all', 'pc_sel',
             'pd_dog', 'pd_tbone', 'pd_none')


def _slab(p, pts, depth, ink, soft, pen, layers=True, acc=None):
    """Płyta w rzucie izometrycznym: górna ściana (pts, 4 punkty) i boki o wysokości depth; warstwy sklejki na boku."""
    top = QPolygonF([QPointF(*q) for q in pts])
    a, b, c, d = pts
    for e0, e1 in ((d, c), (c, b)):
        side = QPolygonF([QPointF(*e0), QPointF(*e1), QPointF(e1[0], e1[1] + depth), QPointF(e0[0], e0[1] + depth)])
        p.setBrush(soft); p.setPen(pen(ink, 2.0)); p.drawPolygon(side)
        if layers:
            p.setPen(pen(acc or ink, 1.1))
            for k in (1, 2):
                y = depth * k / 3
                p.drawLine(QPointF(e0[0], e0[1] + y), QPointF(e1[0], e1[1] + y))
    p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawPolygon(top)


def _arrow(p, a, b, colour, pen, width=2.6, head=5.0):
    import math as _m
    p.setPen(pen(colour, width)); p.drawLine(QPointF(*a), QPointF(*b))
    ang = _m.atan2(b[1] - a[1], b[0] - a[0])
    l = (b[0] - head * _m.cos(ang - .45), b[1] - head * _m.sin(ang - .45))
    r = (b[0] - head * _m.cos(ang + .45), b[1] - head * _m.sin(ang + .45))
    p.drawPolyline(QPolygonF([QPointF(*l), QPointF(*b), QPointF(*r)]))


def _fingers(p, x0, x1, y, h, n, colour, pen, up=True, width=2.4):
    """Krawędź z noskami (wczepami) od x0 do x1 na wysokości y."""
    step = (x1 - x0) / n
    pts = [QPointF(x0, y)]
    for k in range(n):
        xa, xb = x0 + k * step, x0 + (k + 1) * step
        yy = y - h if (k % 2 == 0) == up else y
        pts += [QPointF(xa, yy), QPointF(xb, yy)]
    pts.append(QPointF(x1, y))
    p.setPen(pen(colour, width)); p.setBrush(Qt.NoBrush); p.drawPolyline(QPolygonF(pts))


def _draw_ply_tool(p, name, ink, acc, soft, pen):
    if name == 'ply':
        _slab(p, [(5, 24), (22, 14), (43, 22), (26, 32)], 7, ink, soft, pen, acc=acc)
        _arrow(p, (24, 21), (24, 4), acc, pen, 3.0)
    elif name == 'ply_wall':
        _slab(p, [(4, 30), (19, 22), (44, 30), (29, 38)], 5, ink, soft, pen, acc=acc)
        wall = QPolygonF([QPointF(19, 22), QPointF(19, 5), QPointF(44, 13), QPointF(44, 30)])
        p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawPolygon(wall)
        p.setPen(pen(ink, 2.0)); p.drawLine(QPointF(23, 6.3), QPointF(23, 23.3)); p.drawLine(QPointF(19, 5), QPointF(23, 6.3))
        _arrow(p, (32, 24), (32, 10), acc, pen, 2.8, 4.5)
    elif name == 'ply_between':
        p.setBrush(soft); p.setPen(pen(ink, 2.4))
        p.drawRect(QRectF(5, 6, 7, 36)); p.drawRect(QRectF(36, 6, 7, 36))
        p.setBrush(QColor(acc)); p.setPen(pen(acc, 1.8)); p.drawRect(QRectF(12, 21, 24, 6))
        _arrow(p, (24, 37), (24, 30), acc, pen, 2.4, 4)
        _arrow(p, (24, 11), (24, 18), acc, pen, 2.4, 4)
    elif name == 'ply_joints':
        body = QPainterPath()
        body.moveTo(6, 30); body.lineTo(6, 40); body.lineTo(42, 40); body.lineTo(42, 30); body.closeSubpath()
        p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawPath(body)
        wall = QPainterPath(); wall.moveTo(32, 6); wall.lineTo(42, 6); wall.lineTo(42, 30); wall.lineTo(32, 30); wall.closeSubpath()
        p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawPath(wall)
        # wczepy na styku (pomarańczowe)
        pts = [QPointF(6, 30), QPointF(32, 30)]
        y0, y1 = 30, 36
        xs = [32, 35.3, 38.6, 42]
        p.setPen(pen(acc, 2.6)); p.setBrush(Qt.NoBrush)
        zig = [QPointF(32, 30)]
        for k in range(3):
            a, b = xs[k], xs[k + 1]
            yy = y1 if k % 2 == 0 else y0
            zig += [QPointF(a, yy), QPointF(b, yy)]
        zig.append(QPointF(42, 30))
        p.drawPolyline(QPolygonF(zig))
        p.drawPolyline(QPolygonF([QPointF(32, 18), QPointF(35.3, 18), QPointF(35.3, 22), QPointF(38.6, 22), QPointF(38.6, 18), QPointF(42, 18)]))
    elif name == 'ply_cut':
        p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawRoundedRect(QRectF(4, 8, 40, 32), 2, 2)
        p.setBrush(Qt.NoBrush)
        _fingers(p, 9, 23, 18, 3, 5, ink, pen, True, 2.0)
        p.setPen(pen(ink, 2.0)); p.drawPolyline(QPolygonF([QPointF(9, 18), QPointF(9, 33), QPointF(23, 33), QPointF(23, 18)]))
        dash = pen(acc, 2.6); dash.setStyle(Qt.DashLine); dash.setDashPattern([2.2, 1.6]); p.setPen(dash)
        p.drawRect(QRectF(28, 15, 11, 18))
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(39, 15), 3.0, 3.0)
    elif name == 'tabwall':
        # blacha (płasko) i ścianka postawiona na krawędzi bez gięcia; pomarańczowe noski ścianki w gniazdach blachy
        p.setBrush(soft); p.setPen(pen(ink, 2.2))
        p.drawRect(QRectF(4, 30, 40, 8))
        p.drawRect(QRectF(33, 6, 8, 24))
        p.setPen(Qt.NoPen); p.setBrush(QColor(acc))
        p.drawRect(QRectF(34.2, 29, 5.6, 8))
        _arrow(p, (14, 22), (27, 12), acc, pen, 2.6, 4.5)
    elif name in ('ply_unfold', 'ply_fold'):
        p.setBrush(soft); p.setPen(pen(ink, 2.2))
        if name == 'ply_unfold':
            # płyty pudełka leżą płasko obok siebie (z noskami), strzałka - rozkładanie ścianki
            for x in (3, 18, 33):
                p.drawRect(QRectF(x, 32, 12, 7))
            p.setPen(pen(acc, 3)); p.setBrush(Qt.NoBrush); p.drawArc(QRectF(15, 6, 26, 26), 20 * 16, 150 * 16)
            p.drawPolyline(QPolygonF([QPointF(37, 11), QPointF(39.2, 15.6), QPointF(43.6, 13)]))
        else:
            # podstawa i ścianki postawione - pudełko złożone, strzałka - podnoszenie ścianki
            p.drawRect(QRectF(10, 34, 28, 7)); p.drawRect(QRectF(4, 12, 6, 29)); p.drawRect(QRectF(38, 12, 6, 29))
            p.setPen(pen(acc, 3)); p.setBrush(Qt.NoBrush); p.drawArc(QRectF(15, 9, 22, 22), 200 * 16, -150 * 16)
            p.drawPolyline(QPolygonF([QPointF(30.5, 6.5), QPointF(34.6, 10.6), QPointF(30.4, 13.6)]))
    elif name == 'plydrawing':
        p.setBrush(Qt.NoBrush); p.setPen(pen(ink, 2.2)); p.drawRoundedRect(QRectF(4, 6, 40, 36), 2, 2)
        p.setPen(pen(ink, 1.4)); p.drawLine(QPointF(28, 36), QPointF(44, 36)); p.drawLine(QPointF(28, 36), QPointF(28, 42))
        p.setBrush(soft); p.setPen(pen(ink, 1.8))
        p.drawRect(QRectF(8, 12, 12, 9)); p.drawRect(QRectF(23, 12, 16, 9)); p.drawRect(QRectF(8, 25, 16, 8))
        _fingers(p, 8, 20, 21, 2.2, 3, ink, pen, False, 1.4)
        _arrow(p, (14, 9.2), (8.6, 9.2), acc, pen, 1.6, 2.6); _arrow(p, (14, 9.2), (19.4, 9.2), acc, pen, 1.6, 2.6)
        p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawRect(QRectF(30, 38, 12, 2))


def _draw_ply_icon(p, kind, pen):
    blue, soft, acc, ink = BLUE, QColor(BLUE_SOFT), ORANGE, INK
    if kind in ('pm_laser', 'pm_cnc', 'pm_print'):
        if kind != 'pm_print':
            _slab(p, [(4, 34), (18, 27), (44, 34), (30, 41)], 4, blue, soft, pen, layers=False)
        if kind == 'pm_laser':
            p.setBrush(soft); p.setPen(pen(blue, 2.2))
            p.drawPolygon(QPolygonF([QPointF(15, 4), QPointF(33, 4), QPointF(29, 14), QPointF(19, 14)]))
            p.setPen(pen(RED, 2.6)); p.drawLine(QPointF(24, 14), QPointF(24, 33))
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(24, 29), QPointF(26, 33), QPointF(30, 34), QPointF(26, 35.5), QPointF(24, 39), QPointF(22, 35.5), QPointF(18, 34), QPointF(22, 33)]))
        elif kind == 'pm_cnc':
            p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawRoundedRect(QRectF(16, 2, 16, 12), 2, 2)
            p.setPen(pen(ink, 2.4)); p.drawLine(QPointF(24, 14), QPointF(24, 32))
            p.setPen(pen(ink, 1.6))
            for y in (18, 22, 26, 30):
                p.drawLine(QPointF(21.5, y + 1.5), QPointF(26.5, y - 1.5))
            p.setPen(pen(acc, 2.4)); p.setBrush(Qt.NoBrush); p.drawArc(QRectF(12, 15, 24, 9), 200 * 16, 140 * 16)
            p.setBrush(QColor(acc)); p.setPen(Qt.NoPen); p.drawPolygon(QPolygonF([QPointF(35, 18), QPointF(31, 16), QPointF(32, 21)]))
        else:
            p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawRoundedRect(QRectF(15, 2, 18, 10), 2, 2)
            p.drawPolygon(QPolygonF([QPointF(20, 12), QPointF(28, 12), QPointF(24, 18)]))
            p.setPen(pen(acc, 2.6)); p.drawLine(QPointF(24, 19), QPointF(24, 24))
            p.setBrush(soft); p.setPen(pen(blue, 2.0))
            for k, y in enumerate((38, 33, 28)):
                p.drawRoundedRect(QRectF(10 + k, y, 28 - 2 * k, 5), 2, 2)
            p.setPen(pen(acc, 2.4)); p.drawLine(QPointF(14, 28.5), QPointF(24, 28.5))
    elif kind in ('pl_up', 'pl_down'):
        dash = pen(ink, 1.8); dash.setStyle(Qt.DashLine); p.setPen(dash); p.setBrush(Qt.NoBrush)
        y = 30 if kind == 'pl_up' else 16
        p.drawPolygon(QPolygonF([QPointF(4, y), QPointF(18, y - 7), QPointF(44, y), QPointF(30, y + 7)]))
        top = 16 if kind == 'pl_up' else 22
        _slab(p, [(4, top), (18, top - 7), (44, top), (30, top + 7)], 8, blue, soft, pen, acc=acc)
        if kind == 'pl_up':
            _arrow(p, (40, 34), (40, 22), acc, pen, 2.4, 4)
        else:
            _arrow(p, (40, 12), (40, 26), acc, pen, 2.4, 4)
    elif kind == 'pl_thick':
        p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawRect(QRectF(4, 17, 30, 14))
        p.setPen(pen(blue, 1.1)); p.drawLine(QPointF(4, 21.7), QPointF(34, 21.7)); p.drawLine(QPointF(4, 26.3), QPointF(34, 26.3))
        _arrow(p, (41, 24), (41, 17), acc, pen, 2.2, 3.5); _arrow(p, (41, 24), (41, 31), acc, pen, 2.2, 3.5)
        p.setPen(pen(ink, 1.6)); p.drawLine(QPointF(36, 17), QPointF(45, 17)); p.drawLine(QPointF(36, 31), QPointF(45, 31))
    elif kind in ('pw_on', 'pw_side', 'pw_height'):
        p.setBrush(soft); p.setPen(pen(blue, 2.2))
        if kind == 'pw_side':
            p.drawRect(QRectF(5, 32, 30, 8)); p.setBrush(QColor(acc)); p.setPen(pen(acc, 1.8)); p.drawRect(QRectF(35, 8, 8, 32))
        else:
            p.drawRect(QRectF(5, 32, 38, 8)); p.setBrush(QColor(acc)); p.setPen(pen(acc, 1.8)); p.drawRect(QRectF(35, 8, 8, 24))
        if kind == 'pw_height':
            _arrow(p, (26, 30), (26, 10), ink, pen, 2.2, 4)
            p.setPen(pen(ink, 1.6)); p.drawLine(QPointF(21, 8), QPointF(34, 8))
    elif kind in ('pb_h', 'pb_v', 'pb_count', 'pb_pos'):
        p.setBrush(soft); p.setPen(pen(blue, 2.2))
        if kind == 'pb_v':
            p.drawRect(QRectF(5, 5, 38, 7)); p.drawRect(QRectF(5, 36, 38, 7))
            p.setBrush(QColor(acc)); p.setPen(pen(acc, 1.8)); p.drawRect(QRectF(21, 12, 6, 24))
        else:
            p.drawRect(QRectF(5, 5, 7, 38)); p.drawRect(QRectF(36, 5, 7, 38))
            p.setBrush(QColor(acc)); p.setPen(pen(acc, 1.8))
            if kind == 'pb_count':
                for y in (12, 22, 32):
                    p.drawRect(QRectF(12, y, 24, 4))
            else:
                p.drawRect(QRectF(12, 20 if kind == 'pb_pos' else 21, 24, 6))
            if kind == 'pb_pos':
                _arrow(p, (24, 43), (24, 28), ink, pen, 2.0, 3.5)
    elif kind in ('pj_width', 'pj_fit', 'pj_tool', 'pj_depth'):
        if kind == 'pj_width':
            p.setBrush(soft); p.setPen(Qt.NoPen); p.drawRect(QRectF(4, 26, 40, 14))
            _fingers(p, 4, 44, 26, 7, 5, blue, pen, True)
            _arrow(p, (20, 12), (12.5, 12), acc, pen, 2.0, 3); _arrow(p, (16, 12), (27.5, 12), acc, pen, 2.0, 3)
        elif kind == 'pj_fit':
            p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawRect(QRectF(4, 24, 40, 16))
            p.setBrush(QColor('#ffffff')); p.drawRect(QRectF(15, 24, 18, 10))
            p.setBrush(soft); p.setPen(pen(ink, 2.2)); p.drawRect(QRectF(17, 6, 14, 26))
            p.setPen(pen(acc, 2.4)); p.drawLine(QPointF(15.8, 26), QPointF(15.8, 33)); p.drawLine(QPointF(32.2, 26), QPointF(32.2, 33))
        elif kind == 'pj_tool':
            path = QPainterPath(); path.moveTo(4, 8); path.lineTo(18, 8); path.lineTo(18, 30); path.lineTo(30, 30); path.lineTo(30, 8); path.lineTo(44, 8)
            path.lineTo(44, 42); path.lineTo(4, 42); path.closeSubpath()
            p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawPath(path)
            p.setBrush(QColor('#ffffff')); p.setPen(pen(acc, 2.2))
            p.drawEllipse(QPointF(20.2, 27.8), 3.6, 3.6); p.drawEllipse(QPointF(27.8, 27.8), 3.6, 3.6)
        else:
            path = QPainterPath(); path.moveTo(4, 10); path.lineTo(16, 10); path.lineTo(16, 24); path.lineTo(32, 24); path.lineTo(32, 10); path.lineTo(44, 10)
            path.lineTo(44, 40); path.lineTo(4, 40); path.closeSubpath()
            p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawPath(path)
            _arrow(p, (24, 11), (24, 23), acc, pen, 2.2, 3.5)
            p.setPen(pen(acc, 1.6)); p.drawLine(QPointF(19, 10), QPointF(29, 10))
    elif kind in ('pd_dog', 'pd_tbone', 'pd_none'):
        # gniazdo (wcięcie) w płycie, narożniki dna: psia kość po skosie, T-kość w bok albo zaokrąglenie frezu
        path = QPainterPath(); path.moveTo(4, 8); path.lineTo(16, 8)
        if kind == 'pd_none':
            path.lineTo(16, 27); path.quadTo(16, 32, 21, 32); path.lineTo(27, 32); path.quadTo(32, 32, 32, 27)
        else:
            path.lineTo(16, 32); path.lineTo(32, 32)
        path.lineTo(32, 8); path.lineTo(44, 8); path.lineTo(44, 42); path.lineTo(4, 42); path.closeSubpath()
        p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawPath(path)
        if kind != 'pd_none':
            r = 3.8
            d = r / 1.4142
            if kind == 'pd_dog':          # koło po skosie, styczne do narożnika
                centres, top = ((16 + d, 32 - d), (32 - d, 32 - d)), 32 - 2 * d
            else:                         # koło na przedłużeniu boku - wycięcie wchodzi w bok gniazda
                centres, top = ((16, 32 - r), (32, 32 - r)), 32 - 2 * r
            p.setBrush(QColor('#ffffff')); p.setPen(pen(acc, 2.2))
            for c in centres:
                p.drawEllipse(QPointF(*c), r, r)
            p.setPen(Qt.NoPen); p.drawRect(QRectF(17.2, 9.2, 13.6, 21.6))
            p.setPen(pen(blue, 2.2)); p.drawLine(QPointF(16, 8), QPointF(16, top)); p.drawLine(QPointF(32, 8), QPointF(32, top))
    elif kind in ('pc_all', 'pc_sel'):
        for k, (x, y) in enumerate(((6, 8), (26, 8), (6, 27), (26, 27))):
            chosen = kind == 'pc_all' or k == 1
            p.setBrush(QColor(acc) if chosen else soft); p.setPen(pen(acc if chosen else blue, 2.0))
            p.drawRoundedRect(QRectF(x, y, 16, 13), 2, 2)
    elif kind in ('pc_sheet', 'pc_kerf'):
        if kind == 'pc_sheet':
            p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawRect(QRectF(4, 14, 40, 26))
            p.setBrush(QColor('#ffffff')); p.setPen(pen(ink, 1.8))
            p.drawRect(QRectF(8, 18, 13, 18)); p.drawRect(QRectF(24, 18, 16, 9))
            _arrow(p, (24, 8), (4.5, 8), acc, pen, 2.0, 3.2); _arrow(p, (24, 8), (43.5, 8), acc, pen, 2.0, 3.2)
        else:
            p.setBrush(soft); p.setPen(pen(blue, 2.2)); p.drawRect(QRectF(4, 20, 17, 20)); p.drawRect(QRectF(27, 20, 17, 20))
            p.setPen(pen(RED, 2.4)); p.drawLine(QPointF(24, 6), QPointF(24, 40))
            _arrow(p, (14, 13), (20.5, 13), acc, pen, 2.0, 3); _arrow(p, (34, 13), (27.5, 13), acc, pen, 2.0, 3)
