"""Łączniki między częściami po przecięciu bryły (Edycja → Przetnij bryłę → Łączniki).

Na powierzchni cięcia powstają łączniki: po stronie „męskiej” wystaje bolec / czop / wpust, po „żeńskiej” jest pasujące
gniazdo powiększone o luz do druku 3D. Rozmiar i liczbę łączników można dobrać automatycznie z kształtu przekroju
(największa odległość od krawędzi → średnica, rozkład z maksymalnym rozstawem). Rodzaje: kołek okrągły, czop kwadratowy,
czop sześciokątny, wpust prostokątny, jaskółczy ogon (oba wpusty - wzdłuż przekroju) oraz osobny kołek (gniazda w obu częściach).
"""
from __future__ import annotations

import math

import numpy as np

KINDS = [('pin', 'Kołek okrągły (bolec)'), ('square', 'Czop kwadratowy'), ('hex', 'Czop sześciokątny'),
         ('tongue', 'Wpust prostokątny (pióro)'), ('dovetail', 'Jaskółczy ogon'), ('dowel', 'Osobny kołek (gniazda w obu częściach)')]
STRIPE = ('tongue', 'dovetail')
DEFAULT = dict(enabled=False, kind='pin', count=0, size=0.0, depth=0.0, male=1, printing=True, clearance=0.2)


def spec_of(recipe):
    """Ustawienia łączników z przepisu cięcia albo None, gdy wyłączone / niedostępne dla metody."""
    joint = (recipe or {}).get('joint')
    if not joint or not joint.get('enabled') or recipe.get('method') not in ('plane', 'face'):
        return None
    return dict(DEFAULT, **joint)


def _basis(n):
    helper = np.array([1.0, 0, 0]) if abs(n[0]) < .9 else np.array([0, 1.0, 0])
    u = np.cross(n, helper)
    u /= np.linalg.norm(u)
    return u, np.cross(n, u)


def _contact_faces(a, b, n, o):
    """Płaskie ściany leżące na płaszczyźnie cięcia po obu częściach (styk): lista ścian a, które dotykają b."""
    out = []
    for f in a.Faces():
        if f.geomType() != 'PLANE':
            continue
        c = np.array(f.Center().toTuple())
        if abs(float((c - o) @ n)) > 1e-3 or abs(abs(float(np.array(f.normalAt().toTuple()) @ n)) - 1) > 1e-6:
            continue
        for g in b.Faces():
            if g.geomType() == 'PLANE' and abs(float((np.array(g.Center().toTuple()) - o) @ n)) < 1e-3:
                try:
                    common = f.intersect(g)
                    out.extend(x for x in common.Faces() if x.Area() > 1.0)
                except Exception:
                    pass
    return out


def _outline(face, u, v, o):
    """Brzegi ściany w układzie (u, v) jako odcinki (N×2×2) i obwiednia."""
    segs = []
    for wire in face.Wires():
        for e in wire.Edges():
            n = max(8, int(math.ceil(e.Length() / .8)))
            pts = np.array([e.positionAt(t / n).toTuple() for t in range(n + 1)]) - o
            xy = np.stack([pts @ u, pts @ v], axis=1)
            segs.append(np.stack([xy[:-1], xy[1:]], axis=1))
    return np.concatenate(segs)


def _dist_inside(points, segs):
    """(odległość do brzegu, czy w środku - parzysta reguła) dla punktów 2D."""
    a, b = segs[:, 0][None], segs[:, 1][None]
    p = points[:, None]
    ab = b - a
    t = np.clip(((p - a) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-12), 0, 1)
    d = np.linalg.norm(p - (a + t[..., None] * ab), axis=-1).min(axis=1)
    px, py = points[:, 0:1], points[:, 1:2]
    ay, by, ax, bx = a[..., 1], b[..., 1], a[..., 0], b[..., 0]
    cross = ((ay > py) != (by > py)) & (px < (bx - ax) * (py - ay) / np.where(by == ay, 1e-12, by - ay) + ax)
    return d, (cross.sum(axis=1) % 2) == 1


def plan(face, n, o, spec, h_limit):
    """Rozmieszczenie łączników na ścianie styku: (średnica, wysokość, [(środek 3D, kierunek wzdłuż 3D lub None, długość)])."""
    u, v = _basis(n)
    segs = _outline(face, u, v, o)
    lo, hi = segs.reshape(-1, 2).min(axis=0), segs.reshape(-1, 2).max(axis=0)
    step = max(.5, float(max(hi - lo)) / 70)
    gx, gy = np.meshgrid(np.arange(lo[0], hi[0] + step, step), np.arange(lo[1], hi[1] + step, step))
    cand = np.stack([gx.ravel(), gy.ravel()], axis=1)
    dist, inside = _dist_inside(cand, segs)
    dist = np.where(inside, dist, -1.0)
    if dist.max() <= 1.2:
        raise ValueError('Powierzchnia cięcia jest za mała na łączniki.')
    size = float(spec['size']) or float(np.clip(.3 * dist.max(), 3.0, 12.0))
    size = min(size, 1.7 * dist.max())
    depth = float(spec['depth']) or float(np.clip(1.2 * size, 3.0, 15.0))
    depth = min(depth, h_limit)
    if depth < 1.0:
        raise ValueError('Części są za cienkie na łączniki.')
    margin = size / 2 + max(1.5, .25 * size)
    stripe = spec['kind'] in STRIPE
    area = float(face.Area())
    sep = 3.2 * size
    want = int(spec['count']) or int(np.clip(round(area / (1.6 * sep * sep)), 1, 6))
    long_u0 = (hi[0] - lo[0]) >= (hi[1] - lo[1])
    if stripe:
        across = float((hi[1] - lo[1]) if long_u0 else (hi[0] - lo[0])) - 2 * margin
        want = min(want, 8) if int(spec['count']) else int(np.clip(across / (3.5 * size) + 1, 1, 3))      # auto: 1-3 wpusty w poprzek
    center = (lo + hi) / 2                        # środek przekroju: łączniki rozkładają się symetrycznie względem niego
    long_u = (hi[0] - lo[0]) >= (hi[1] - lo[1])
    axis2 = np.array([1.0, 0]) if long_u else np.array([0, 1.0])
    perp = axis2[::-1]

    def valid(points):
        d, ins = _dist_inside(np.asarray(points, float), segs)
        return ins & (d >= margin)

    def layout(scale):
        """Symetryczny układ względem środka: 1 = dokładnie środek; paski równolegle; inaczej siatka r×c z parzystym doborem par."""
        ext = (hi - lo) - 2 * margin
        ext = np.maximum(ext, 0.0) * scale
        if stripe:
            offs = [(i - (want - 1) / 2) * (ext @ perp / max(want, 1) if want > 1 else 0) * (want / max(want - 1, 1)) for i in range(want)]
            return [center + perp * o for o in offs]
        if want == 1:
            return [center.copy()]
        best = None
        for r in range(1, 9):
            for c in range(1, 9):
                if (want % 2 == 1) and (r % 2 == 0 or c % 2 == 0):
                    continue                      # nieparzysta liczba łączników wymaga środkowego punktu siatki
                cells = r * c - (1 if (r % 2 and c % 2 and want % 2 == 0) else 0)
                if cells < want:
                    continue
                ratio = abs(math.log(max((r + .5) / (c + .5), 1e-3)) - math.log(max((ext[1] + 1) / (ext[0] + 1), 1e-3)))
                score = (cells - want, ratio)
                if best is None or score < best[0]:
                    best = (score, r, c)
        _, r, c = best
        pu = ext[0] / (c - 1) if c > 1 else 0.0
        pv = ext[1] / (r - 1) if r > 1 else 0.0
        cells = [(center[0] + (j - (c - 1) / 2) * pu, center[1] + (i - (r - 1) / 2) * pv, i, j) for i in range(r) for j in range(c)]
        mid = ((r - 1) / 2, (c - 1) / 2)
        zero = [q for q in cells if (q[2], q[3]) == mid]
        rest = sorted([q for q in cells if (q[2], q[3]) != mid], key=lambda q: -((q[0] - center[0]) ** 2 + (q[1] - center[1]) ** 2))
        chosen_cells = (zero if want % 2 == 1 else []) + rest[:want - (1 if want % 2 == 1 else 0)]
        return [np.array(q[:2]) for q in chosen_cells]

    def spread(pts):
        """Łączniki nie mogą na siebie nachodzić (min. odstęp 1.4 × rozmiar; paski - odstęp w poprzek)."""
        if len(pts) < 2:
            return True
        arr = np.array(pts)
        if stripe:
            q = np.sort(arr @ perp)
            return float(np.min(np.diff(q))) >= 1.4 * size
        d = np.linalg.norm(arr[:, None] - arr[None], axis=-1) + np.eye(len(arr)) * 1e9
        return float(d.min()) >= 1.4 * size

    chosen = None
    while want >= 1 and chosen is None:
        for scale in (1.0, .85, .7, .55, .4, .25):
            pts = layout(scale)
            if all(valid(pts)) and spread(pts):
                chosen = pts
                break
        if chosen is None:
            want -= 1                             # nie mieści się tyle łączników - o jeden mniej, nadal symetrycznie
    if chosen is None:
        want = 1
    if chosen is None:                            # zły kształt przekroju: zostaw tylko symetryczne pary, które się mieszczą
        pts = layout(1.0)
        ok = valid(pts)
        keep = [q for q, good in zip(pts, ok) if good and valid([2 * center - q])[0]]
        chosen = keep or [cand[int(np.argmax(dist))]]
    items = []
    for c in chosen:
        if stripe:
            reach = []
            for sgn in (1, -1):                   # pasek rośnie symetrycznie od środka, dopóki mieści się z marginesem
                s_ = 0.0
                while s_ < 0.45 * float(max(hi - lo)):
                    d, ins = _dist_inside((c + sgn * (s_ + step) * axis2)[None], segs)
                    if not ins[0] or d[0] < margin:
                        break
                    s_ += step
                reach.append(s_)
            length = max(2 * min(reach), 2 * size)
            items.append((o + u * c[0] + v * c[1], u * axis2[0] + v * axis2[1], float(length)))
        else:
            items.append((o + u * c[0] + v * c[1], None, 0.0))
    return size, depth, items


def _solid(kind, center, along, length, size, depth, n_into, grow, clearance_end):
    """Bryła łącznika: od płaszczyzny cięcia (z zakładką do strony męskiej) na głębokość depth w stronę n_into."""
    import cadquery as cq
    z0, h = -.4, depth + clearance_end + .4
    n_into = np.asarray(n_into, float)
    s = size + 2 * grow
    if kind in STRIPE:
        u = np.asarray(along, float)
        side = np.cross(n_into, u)
        side /= np.linalg.norm(side)
        wb = s * .8 if kind == 'dovetail' else s
        wt = s * 1.25 + 2 * grow if kind == 'dovetail' else s
        z1 = z0 + h
        pts = [(-wb / 2, z0), (wb / 2, z0), (wt / 2, z1), (-wt / 2, z1)] if kind == 'dovetail' else [(-s / 2, z0), (s / 2, z0), (s / 2, z1), (-s / 2, z1)]
        if kind == 'dovetail':                    # szerszy na końcu: nie wysuwa się wzdłuż normalnej
            pts = [(-wb / 2, z0), (wb / 2, z0), (wt / 2, z1), (-wt / 2, z1)]
        plane = cq.Plane(origin=tuple(center), xDir=tuple(side), normal=tuple(np.cross(side, n_into)))
        return cq.Workplane(plane).polyline(pts).close().extrude((length + 2 * grow) / 2, both=True).val()
    plane = cq.Plane(origin=tuple(np.asarray(center) + n_into * z0), xDir=tuple(_basis(n_into)[0]), normal=tuple(n_into))
    wp = cq.Workplane(plane)
    if kind == 'square':
        wp = wp.rect(s, s)
    elif kind == 'hex':
        wp = wp.polygon(6, s / math.cos(math.pi / 6))
    else:
        wp = wp.circle(s / 2)
    return wp.extrude(h).val()


def apply(parts, n, o, spec):
    """parts: [(kształt, strona)] po przecięciu płaszczyzną (n, o). Zwraca (części z łącznikami, osobne kołki [kształt], liczba łączników).
    Łączniki powstają między każdą parą części po przeciwnych stronach, które mają wspólną ścianę na płaszczyźnie cięcia."""
    import cadquery as cq
    from . import kernel
    n = np.asarray(n, float) / np.linalg.norm(n)
    o = np.asarray(o, float)
    shapes = {i: s for i, (s, _) in enumerate(parts)}
    sides = {i: side for i, (_, side) in enumerate(parts)}
    male_side = int(spec['male'])
    clearance = float(spec['clearance']) if spec['printing'] else 0.0
    dowels, total = [], 0
    for i in list(shapes):
        for j in list(shapes):
            if not (sides[i] == 1 and sides[j] == 2):
                continue
            faces = _contact_faces(shapes[i], shapes[j], n, o)
            if not faces:
                continue
            m, f = (i, j) if male_side == 1 else (j, i)            # część męska i żeńska
            into = -n if sides[m] == 1 else n                       # kierunek od płaszczyzny w głąb części żeńskiej
            ext = lambda sh: (lambda bb: abs(bb.xlen * n[0]) + abs(bb.ylen * n[1]) + abs(bb.zlen * n[2]))(sh.BoundingBox())
            limit = .6 * min(ext(shapes[m]), ext(shapes[f]))
            face = max(faces, key=lambda x: x.Area())
            try:
                size, depth, items = plan(face, n, o, spec, limit if spec['kind'] != 'dowel' else .5 * ext(shapes[f]))
            except ValueError as exc:
                raise kernel.CadError(str(exc))
            for centre, along, length in items:
                if spec['kind'] == 'dowel':
                    hole = lambda sgn: _solid('pin', centre, None, 0, size, depth, sgn * n, clearance, clearance)
                    shapes[i] = kernel.boolean('subtract', shapes[i], [hole(-1 if sides[i] == 1 else 1)])
                    shapes[j] = kernel.boolean('subtract', shapes[j], [hole(-1 if sides[j] == 1 else 1)])
                    dowels.append(cq.Workplane(cq.Plane(origin=tuple(centre - n * depth), xDir=tuple(_basis(n)[0]), normal=tuple(n))).circle(size / 2)
                                  .extrude(2 * depth).val())
                else:
                    peg = _solid(spec['kind'], centre, along, length, size, depth, into, 0.0, 0.0)
                    gap = _solid(spec['kind'], centre, along, length, size, depth, into, clearance, clearance)
                    shapes[m] = kernel.boolean('union', shapes[m], [peg])
                    shapes[f] = kernel.boolean('subtract', shapes[f], [gap])
                total += 1
    return [(shapes[i], sides[i]) for i in shapes], dowels, total
