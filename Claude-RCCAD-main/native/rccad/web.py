"""SIEĆ (Edycja → Sieć): ścianki prostopadłe do płaszczyzny szkicu z linii. Idą od szkicu w głąb bryły, końce linii dochodzą do bryły,
a ścianka wypełnia tylko prześwit (nie wchodzi w materiał). Wynik jest dodawany do bryły (suma)."""
from __future__ import annotations

import cadquery as cq
import numpy as np

from . import kernel

SIDES = (('Symetrycznie', 'sym'), ('Jedna strona', 'one'), ('Druga strona', 'two'))
EXTENTS = (('Do następnej ściany', 'next'), ('Przez całość', 'through'), ('Na głębokość', 'depth'))


def _vec(a):
    return cq.Vector(*[float(c) for c in a])


def _strip(p0, p1, perp, lo, hi, d, length):
    """Prostokątna ścianka od p0 do p1, grubość od lo do hi wzdłuż perp (w płaszczyźnie szkicu), wysunięta o length wzdłuż d."""
    pts = [p0 + perp * lo, p1 + perp * lo, p1 + perp * hi, p0 + perp * hi]
    face = cq.Face.makeFromWires(cq.Wire.makePolygon([_vec(p) for p in pts], close=True))
    return cq.Solid.extrudeLinear(face, _vec(d * length))


def _curve_wall(edge, n, d, lo, hi, length):
    """Ścianka wzdłuż krzywej (łuk, spline): powierzchnia prostokreślna z krzywej, pogrubiona symetrycznie / jednostronnie."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Vec
    v = d * length
    face = cq.Face(BRepPrimAPI_MakePrism(edge.wrapped, gp_Vec(*[float(c) for c in v])).Shape())
    parts = []
    if hi > 0:
        parts.append(face.thicken(float(hi)))
    if lo < 0:
        parts.append(face.thicken(float(lo)))
    return parts[0].fuse(*parts[1:]) if len(parts) > 1 else parts[0]


def _walls_for_group(edges, n, origin, d, thickness, side, length, extend_by):
    """(ścianki pierwotne, ścianki z wydłużonymi końcami) dla krawędzi leżących w jednej płaszczyźnie."""
    lo, hi = {'sym': (-thickness / 2, thickness / 2), 'one': (0.0, thickness), 'two': (-thickness, 0.0)}[side]
    base, ext = [], []
    for edge in edges:
        if edge.geomType() == 'LINE':
            p0 = np.array(edge.startPoint().toTuple(), float)
            p1 = np.array(edge.endPoint().toTuple(), float)
            t = p1 - p0
            ln = float(np.linalg.norm(t))
            if ln < 1e-6:
                continue
            t /= ln
            perp = np.cross(n, t)
            perp /= np.linalg.norm(perp)
            base.append(_strip(p0, p1, perp, lo, hi, d, length))
            if extend_by > 0:
                ext.append(_strip(p0 - t * extend_by, p1 + t * extend_by, perp, lo, hi, d, length))
        else:
            wall = _curve_wall(edge, n, d, lo, hi, length)
            base.append(wall)
    return base, ext


def _union(shapes):
    shapes = [s for s in shapes if s is not None]
    if not shapes:
        return None
    first = shapes[0]
    return first.fuse(*shapes[1:]).clean() if len(shapes) > 1 else first


def build_web(shape, sketches, thickness, side='sym', extent='next', depth=10.0, reverse=False, extend=True):
    """sketches: lista (kształt szkicu, płaszczyzna). Zwraca (nowa bryła, liczba dodanych kawałków)."""
    thickness = float(thickness)
    if thickness <= 1e-6:
        raise kernel.CadError('Grubość sieci musi być większa od zera.')
    box = kernel.bounds(shape)
    lo_b = np.array((box.xmin, box.ymin, box.zmin), float)
    hi_b = np.array((box.xmax, box.ymax, box.zmax), float)
    diag = float(np.linalg.norm(hi_b - lo_b))
    centre = (lo_b + hi_b) / 2
    length = diag * 2.0 + 10.0 if extent != 'depth' else float(depth)
    if length <= 1e-6:
        raise kernel.CadError('Głębokość sieci musi być większa od zera.')
    bbox = cq.Solid.makeBox(*(hi_b - lo_b), pnt=_vec(lo_b))          # dokładnie obwiednia bryły: żadnego naddatku, który zostawiałby cienki pasek na zewnętrznych ścianach
    # grupy krawędzi według płaszczyzny szkicu
    groups = {}
    for sk_shape, plane in sketches:
        fr = kernel.actual_frame(sk_shape, plane)
        frame = kernel.frame_of(fr)
        n = np.array(frame.normal, float)
        n /= np.linalg.norm(n)
        o = np.array(frame.origin, float)
        key = (tuple(np.round(n, 5)), round(float(n @ o), 4))
        groups.setdefault(key, dict(n=n, o=o, edges=[]))['edges'].extend(sk_shape.Edges())
    added = []
    for g in groups.values():
        n, o = g['n'], g['o']
        d = n if float((centre - o) @ n) >= 0 else -n          # w głąb: w stronę bryły
        if reverse:
            d = -d
        base, ext = _walls_for_group(g['edges'], n, o, d, thickness, side, length, diag * 2 if extend else 0.0)
        if not base:
            continue
        orig = _union(base)
        full = _union(ext) if ext else orig
        if full is not orig and ext:
            full = _union([full, orig])
        try:
            clipped = full.intersect(bbox)
            void = clipped.cut(shape)
            seed = orig.intersect(bbox).cut(shape)
        except Exception as exc:
            raise kernel.CadError('Nie udało się policzyć sieci - sprawdź szkic i bryłę.') from exc
        seeds = [s for s in seed.Solids() if s.Volume() > 1e-6]
        for piece in void.Solids():
            if piece.Volume() <= 1e-6:
                continue
            pts = np.array([v.toTuple() for v in piece.Vertices()], float)
            along = (pts - o) @ d
            if float(along.max() - along.min()) < 0.05:             # cienki pasek przy płaszczyźnie (poza bryłą) - nie jest prześwitem
                continue
            if extent == 'next':                                    # kawałek musi zaczynać się na płaszczyźnie szkicu (pierwsza ściana na drodze)
                if float(along.min()) > 1e-3:
                    continue
            if not any(s.intersect(piece).Volume() > 1e-6 or _touch(s, piece) for s in seeds):
                continue
            added.append(piece)
    if not added:
        raise kernel.CadError('Sieć nie ma gdzie wejść: linie nie dochodzą do pustej przestrzeni w bryle (zmień kierunek, zakres albo szkic).')
    result = shape.fuse(*added)
    result = kernel.valid(result.clean())
    return kernel.heal_steps(result), len(added)


def _touch(a, b):
    """Kawałek stykający się ze ścianką pierwotną (wspólna ściana, zerowa objętość części wspólnej)."""
    try:
        return a.distance(b) < 1e-4
    except Exception:
        return False


def build_web_shape(shape, sketches, thickness, side, extent, depth, reverse, extend):
    """Tylko bryła wynikowa - do liczenia w procesie roboczym (history.offloaded_shape)."""
    return build_web(shape, sketches, thickness, side, extent, depth, reverse, extend)[0]
