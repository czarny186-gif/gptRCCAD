"""Śruby i nakrętki (zakładka Bryła → Śruby i nakrętki): silnik geometrii bez Qt.

Śruba i nakrętka powstają w osi Z (łeb nad płaszczyzną z = 0, trzon w stronę +Z; nakrętka od z = 0 do wysokości), potem
dostają położenie (oś i punkt). Gwint jest domyślnie kosmetyczny (opis przy bryle, rdzeń do średnicy nominalnej / wiertła),
a po zaznaczeniu „prawdziwe zwoje” budują się zwoje z fazowanymi zakończeniami (threads.real_shape) - także z luzem do druku 3D.
Wymiary łbów i nakrętek: tabele ISO dla gwintu M (4017, 4762, 7380, 10642, 4032), dla pozostałych rozmiarów interpolacja."""
from __future__ import annotations

import math

import numpy as np

from . import threads as th

MAKES = [('Śruba i nakrętka (komplet)', 'both'), ('Tylko śruba', 'bolt'), ('Tylko nakrętka', 'nut')]
LAYOUTS = [('Nakręcona na śrubę', 'assembled'), ('Obok siebie (do druku)', 'apart')]
HEADS = [('Sześciokątny', 'hex'), ('Sześciokątny z kołnierzem', 'hexflange'), ('Kwadratowy', 'square'), ('Walcowy (imbus)', 'cap'),
         ('Soczewkowy (button)', 'button'), ('Stożkowy (wpuszczany)', 'flat'), ('Półokrągły (pan)', 'pan'),
         ('Bez łba (pręt gwintowany)', 'none'), ('Bez łba, z napędem (set / grub)', 'set')]
DRIVES = [('Brak (klucz płaski / nasadowy)', 'none'), ('Imbus (sześciokąt wewnętrzny)', 'hex'), ('Torx', 'torx'),
          ('Torx z kołkiem (security)', 'torxpin'), ('Krzyżak Phillips', 'phillips'), ('Krzyżak Pozidriv', 'pozidriv'),
          ('Płaski (prosty)', 'slot'), ('Kwadrat (Robertson)', 'square'), ('Dwa otwory (spanner)', 'spanner'),
          ('Tri-wing (trzy skrzydła)', 'triwing')]
NUTS = [('Sześciokątna', 'hex'), ('Sześciokątna niska', 'thin'), ('Sześciokątna długa (łącznik)', 'long'), ('Kwadratowa', 'square'),
        ('Z kołnierzem', 'flange'), ('Samohamowna (z kołnierzem na wierzchu)', 'nylock'), ('Kołpakowa (cap)', 'acorn'),
        ('Skrzydełkowa', 'wing'), ('Okrągła radełkowana', 'round'), ('Koronowa (z rowkami)', 'castle')]
NUT_CHAMFERS = [('Obie strony', 'both'), ('Góra', 'top'), ('Dół', 'bottom'), ('Bez fazy', 'none')]
TIP_MODES = [('Standardowa 45°', 'auto'), ('Własna', 'custom'), ('Brak', 'none')]
THREAD_MODES = [('Gwint na całej długości', 'full'), ('Gwint na zadanej długości (od końca)', 'length')]
AXES = [('+Z', (0, 0, 1)), ('−Z', (0, 0, -1)), ('+X', (1, 0, 0)), ('−X', (-1, 0, 0)), ('+Y', (0, 1, 0)), ('−Y', (0, -1, 0))]
ROUND_HEADS = ('cap', 'button', 'flat', 'pan', 'set')       # łby z napędem (wgłębieniem)

DEFAULTS = dict(
    make='both', layout='assembled', standard='M', size='M10', custom_d=10.0, custom_pitch=1.5, hand='right',
    length=40.0, thread_mode='full', thread_len=20.0, head='hex', drive='none', head_chamfer=True,
    tip_mode='auto', tip=1.0, nut_shape='hex', nut_chamfer='both', nut_csink=True, nut_offset=1.5,
    s_override=0.0, k_override=0.0, m_override=0.0, clearance=0.0, real=False, x=0.0, y=0.0, z=0.0, axis='+Z')

# ---------------------------------------------------------------------------
# wymiary (mm) wg średnicy nominalnej: tabele ISO, pośrednie rozmiary - interpolacja liniowa
# ---------------------------------------------------------------------------
HEX_BOLT = {1.6: (3.2, 1.1), 2: (4, 1.4), 2.5: (5, 1.7), 3: (5.5, 2), 4: (7, 2.8), 5: (8, 3.5), 6: (10, 4), 8: (13, 5.3), 10: (16, 6.4),
            12: (18, 7.5), 14: (21, 8.8), 16: (24, 10), 18: (27, 11.5), 20: (30, 12.5), 22: (34, 14), 24: (36, 15), 27: (41, 17),
            30: (46, 18.7), 33: (50, 21), 36: (55, 22.5), 42: (65, 26), 48: (75, 30), 56: (85, 35), 64: (95, 40)}
NUT_M = {1.6: 1.3, 2: 1.6, 2.5: 2, 3: 2.4, 4: 3.2, 5: 4.7, 6: 5.2, 8: 6.8, 10: 8.4, 12: 10.8, 14: 12.8, 16: 14.8, 18: 15.8, 20: 18,
         22: 19.4, 24: 21.5, 27: 23.8, 30: 25.6, 33: 28.7, 36: 31, 42: 34, 48: 38, 56: 45, 64: 51}
CAP = {1.6: (3, 1.6, 1.5), 2: (3.8, 2, 1.5), 2.5: (4.5, 2.5, 2), 3: (5.5, 3, 2.5), 4: (7, 4, 3), 5: (8.5, 5, 4), 6: (10, 6, 5),
       8: (13, 8, 6), 10: (16, 10, 8), 12: (18, 12, 10), 14: (21, 14, 12), 16: (24, 16, 14), 20: (30, 20, 17), 24: (36, 24, 19),
       30: (45, 30, 22), 36: (54, 36, 27), 48: (72, 48, 36), 64: (96, 64, 48)}
TORX = [(2.2, 'T6', 1.75), (2.8, 'T8', 2.4), (3.4, 'T10', 2.8), (4.5, 'T20', 3.95), (5.5, 'T25', 4.5), (7, 'T30', 5.6),
        (9, 'T45', 7.93), (11, 'T50', 8.95), (13, 'T55', 11.3), (1e9, 'T60', 13.45)]


def _lookup(table, d):
    """Wartość(i) z tabeli dla średnicy d: dokładna, interpolowana albo skalowana proporcjonalnie poza zakresem."""
    keys = sorted(table)
    if d <= keys[0]:
        k = keys[0]
        scale = d / k
        v = table[k]
        return tuple(x * scale for x in v) if isinstance(v, tuple) else v * scale
    if d >= keys[-1]:
        k = keys[-1]
        scale = d / k
        v = table[k]
        return tuple(x * scale for x in v) if isinstance(v, tuple) else v * scale
    for lo, hi in zip(keys, keys[1:]):
        if lo <= d <= hi:
            t = (d - lo) / (hi - lo) if hi > lo else 0.0
            a, b = table[lo], table[hi]
            if isinstance(a, tuple):
                return tuple(x + (y - x) * t for x, y in zip(a, b))
            return a + (b - a) * t
    raise KeyError(d)


class FastenerError(ValueError):
    pass


def merged(params):
    p = dict(DEFAULTS)
    p.update({k: v for k, v in (params or {}).items() if k in DEFAULTS})
    return p


def thread_spec(p):
    """(norma, nazwa rozmiaru, d, skok) - rozmiar własny (X) z pól średnicy i skoku."""
    standard = p['standard']
    if standard not in th.STANDARDS:
        raise FastenerError('Nieznana norma gwintu.')
    if standard == 'X':
        d, pitch = float(p['custom_d']), float(p['custom_pitch'])
        if d <= 0 or pitch <= 0 or pitch > d:
            raise FastenerError('Gwint własny: średnica i skok muszą być dodatnie, skok nie większy niż średnica.')
        return standard, th.custom_name(d, pitch), d, pitch
    try:
        _, d, pitch = th.size(standard, p['size'])
    except StopIteration:
        raise FastenerError('Nieznany rozmiar gwintu.') from None
    return standard, p['size'], float(d), float(pitch)


def dims(p):
    """Wymiary łba, nakrętki i napędu (mm) z parametrów: słownik z kluczami s, k (łeb), dk, key (napęd), m (nakrętka)."""
    standard, name, d, pitch = thread_spec(p)
    s, k = _lookup(HEX_BOLT, d)
    dk, kc, key = _lookup(CAP, d)
    m = _lookup(NUT_M, d)
    head = p['head']
    out = dict(d=d, pitch=pitch, s=s, k=k, dk=dk, key=key, m=m)
    if head == 'cap':
        out.update(k=kc, dk=dk)
    elif head == 'button':
        out.update(dk=1.75 * d, k=.55 * d, key=max(1.3, .5 * d))
    elif head == 'flat':
        dk2 = 2.0 * d
        out.update(dk=dk2, k=(dk2 - d) / 2, key=max(1.3, .5 * d))
    elif head == 'pan':
        out.update(dk=2.0 * d, k=.75 * d, key=max(1.3, .5 * d))
    elif head == 'square':
        out.update(s=s, k=.7 * d)
    elif head == 'hexflange':
        out.update(k=.9 * d)
    elif head in ('none', 'set'):
        out.update(k=0.0, key=max(1.3, .5 * d))
    if p['s_override'] > 0:
        out['s'] = float(p['s_override'])
    if p['k_override'] > 0 and head not in ('none', 'set'):
        out['k'] = float(p['k_override'])
    shape = p['nut_shape']
    out['m'] = {'thin': .5 * d, 'long': 3.0 * d, 'square': .8 * d, 'flange': d, 'nylock': .85 * d, 'acorn': .95 * d, 'wing': 1.2 * d,
                'round': .9 * d, 'castle': 1.0 * d}.get(shape, m)
    if p['m_override'] > 0:
        out['m'] = float(p['m_override'])
    return out


def drive_default(head):
    """Napęd domyślny dla łba: imbus w łbach walcowych / soczewkowych / stożkowych / bez łba, bez napędu w sześciokątnych."""
    return 'hex' if head in ROUND_HEADS else 'none'


def check(p):
    """Lista komunikatów o błędach parametrów (pusta - można budować)."""
    errors = []
    try:
        standard, name, d, pitch = thread_spec(p)
    except FastenerError as exc:
        return [str(exc)]
    D = dims(p)
    if p['make'] != 'nut':
        if p['length'] <= 0 or p['length'] > 5000:
            errors.append('Długość śruby: podaj liczbę dodatnią (do 5000 mm).')
        elif p['head'] == 'flat' and p['length'] <= D['k']:
            errors.append(f'Śruba ze łbem stożkowym musi być dłuższa niż łeb ({D["k"]:.1f} mm).')
        elif p['length'] < pitch:
            errors.append('Śruba krótsza niż jeden skok gwintu.')
        if p['thread_mode'] == 'length' and p['thread_len'] < pitch:
            errors.append('Długość gwintu: co najmniej jeden skok.')
        if p['drive'] != 'none' and p['head'] not in ROUND_HEADS:
            errors.append('Napęd (wgłębienie) mają łby walcowe, soczewkowe, stożkowe, półokrągłe i śruby bez łba z napędem.')
        if p['head'] in ROUND_HEADS and p['drive'] != 'none' and p['head'] != 'set' and D['k'] < 1.2:
            errors.append('Łeb jest za niski na napęd.')
    if p['make'] != 'bolt':
        if D['m'] <= 0:
            errors.append('Wysokość nakrętki musi być dodatnia.')
    if p['clearance'] < 0 or p['clearance'] > .6 * pitch + .3:
        errors.append('Luz do druku 3D: od 0 do około połowy skoku gwintu.')
    return errors


def _name_bolt(p):
    standard, name, d, pitch = thread_spec(p)
    head = {v: t for t, v in HEADS}[p['head']]
    return f'Śruba {name}×{p["length"]:g} ({head.lower()})'


def _name_nut(p):
    standard, name, d, pitch = thread_spec(p)
    return f'Nakrętka {name} ({ {v: t for t, v in NUTS}[p["nut_shape"]].lower() })'


def name(p):
    p = merged(p)
    return {'bolt': _name_bolt, 'nut': _name_nut}.get(p['make'], lambda q: f'{_name_bolt(q)} + {_name_nut(q)}')(p)


# ---------------------------------------------------------------------------
# narzędzia geometrii (oś Z)
# ---------------------------------------------------------------------------
def _cq():
    import cadquery as cq
    return cq


def _revolve(points):
    cq = _cq()
    return cq.Workplane('XZ').polyline([(float(r), float(z)) for r, z in points]).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()


def _prism(sides, across_flats, z0, z1):
    """Graniastosłup foremny o danej szerokości między ścianami (sides = 4 / 6)."""
    cq = _cq()
    circ = across_flats / math.cos(math.pi / sides)
    wp = cq.Workplane('XY').workplane(offset=z0).polygon(sides, circ)
    return wp.extrude(z1 - z0).val()


def _cyl(r, z0, z1):
    cq = _cq()
    return cq.Solid.makeCylinder(float(r), float(z1 - z0), cq.Vector(0, 0, float(z0)), cq.Vector(0, 0, 1))


def _box(x0, x1, y0, y1, z0, z1):
    cq = _cq()
    return cq.Workplane('XY').box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0)).val()


def _one(shape):
    solids = shape.Solids() if hasattr(shape, 'Solids') else []
    return solids[0] if len(solids) == 1 else shape


def _fuse(a, b):
    return _one(a.fuse(b).clean())


def _cut(a, b):
    return _one(a.cut(b))


def _common(a, b):
    return _one(a.intersect(b))


def _dome(R, wall, apex, z0, sign):
    """Bryła obrotowa: ścianka walcowa o wysokości wall, nad nią czasza kulista do wysokości apex (od z0, w stronę sign)."""
    cq = _cq()
    rise = apex - wall
    if rise <= 1e-6:
        return _revolve([(0, z0), (R, z0), (R, z0 + sign * apex), (0, z0 + sign * apex)])
    rs = (R * R + rise * rise) / (2 * rise)
    cz = apex - rs                                # środek kuli (wysokość względem z0)
    a0 = math.atan2(wall - cz, R)
    a1 = math.pi / 2
    am = (a0 + a1) / 2
    mid = (rs * math.cos(am), cz + rs * math.sin(am))
    wp = cq.Workplane('XZ').moveTo(0, z0).lineTo(R, z0)
    if wall > 1e-6:
        wp = wp.lineTo(R, z0 + sign * wall)
    wp = wp.threePointArc((mid[0], z0 + sign * mid[1]), (0, z0 + sign * apex)).close()
    return wp.revolve(360, (0, 0, 0), (0, 1, 0)).val()


def _chamfered_prism(sides, s, z0, z1, bottom, top, circle=.95, angle=30.0):
    """Graniastosłup z fazą 30° na górze i / lub dole (średnica fazy ~ 0,95 szerokości między ścianami)."""
    body = _prism(sides, s, z0, z1)
    if not (bottom or top):
        return body
    Re = s / math.cos(math.pi / sides) / 2 + .05
    rc = s * circle / 2
    dz = (Re - rc) * math.tan(math.radians(angle))
    dz = min(dz, (z1 - z0) * .45)
    pts = [(0, z0)]
    pts += [(rc, z0), (Re, z0 + dz)] if bottom else [(Re, z0)]
    pts += [(Re, z1 - dz), (rc, z1)] if top else [(Re, z1)]
    pts += [(0, z1)]
    return _common(body, _revolve(pts))


# ---------------------------------------------------------------------------
# napędy łba (wgłębienia): bryła do odjęcia, wnętrze łba od z = z_top w głąb (kierunek sign)
# ---------------------------------------------------------------------------
def _star(radius_out, lobes=6):
    """Zarys sześciopłatkowy (Torx): okrąg rdzenia i sześć płatków."""
    cq = _cq()
    ri = radius_out * .72
    rl = radius_out * .2
    base = cq.Workplane('XY').circle(ri).extrude(1).val()
    solids = [base]
    for i in range(lobes):
        a = 2 * math.pi * i / lobes
        c = (radius_out - rl) * math.cos(a), (radius_out - rl) * math.sin(a)
        solids.append(cq.Workplane('XY').center(*c).circle(rl).extrude(1).val())
    out = solids[0]
    for s in solids[1:]:
        out = out.fuse(s)
    return out.clean()


def _drive_tool(kind, D, d, z_top, depth, sign, head_r):
    """Bryła wgłębienia napędu: profil wyciągnięty od z_top (poza łbem) w głąb o depth (sign = kierunek do wnętrza łba)."""
    cq = _cq()
    key = D['key']
    z_a, z_b = (z_top - sign * 0.5, z_top + sign * depth)         # od 0,5 mm przed powierzchnią
    lo, hi = min(z_a, z_b), max(z_a, z_b)
    h = hi - lo
    span = min(key * 3.2 if kind in ('phillips', 'pozidriv') else key, head_r * 1.6)

    def extrude(wp):
        return wp.extrude(h).val()

    def at(wp_func):
        return wp_func(cq.Workplane('XY').workplane(offset=lo))

    if kind == 'hex':
        return at(lambda wp: extrude(wp.polygon(6, key / math.cos(math.pi / 6))))
    if kind in ('torx', 'torxpin'):
        A = next(a for dmax, _n, a in TORX if d <= dmax)
        star = _star(A / 2)
        tool = star.translate((0, 0, lo)).scale(1) if False else _extrude_star(A / 2, lo, h)
        if kind == 'torxpin':
            tool = tool.cut(_cyl(A * .09, lo - 1, hi + 1))
        return tool
    if kind == 'square':
        side = max(1.2, .55 * d)
        return at(lambda wp: extrude(wp.rect(side, side)))
    if kind == 'slot':
        w = max(.5, .27 * d if d < 24 else .2 * d)
        return _box(-head_r * 1.2, head_r * 1.2, -w / 2, w / 2, lo, hi)
    if kind in ('phillips', 'pozidriv'):
        arm = min(max(d * .55, 1.8), head_r * .8)
        w = max(.5, arm * .22)
        tool = _box(-arm, arm, -w / 2, w / 2, lo, hi).fuse(_box(-w / 2, w / 2, -arm, arm, lo, hi))
        if kind == 'pozidriv':
            for ang in (45, 135):
                tool = tool.fuse(_box(-arm * .62, arm * .62, -w * .2, w * .2, lo, hi).rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), ang))
        return tool.clean()
    if kind == 'spanner':
        off = head_r * .55
        r = max(.5, head_r * .12)
        return _cyl(r, lo, hi).translate((off, 0, 0)).fuse(_cyl(r, lo, hi).translate((-off, 0, 0)))
    if kind == 'triwing':
        arm = min(max(d * .55, 1.8), head_r * .8)
        w = max(.45, arm * .18)
        out = None
        for i in range(3):
            slot = _box(0, arm, -w / 2, w / 2, lo, hi).translate((0, w * .7, 0)).rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 120 * i)
            out = slot if out is None else out.fuse(slot)
        return out.clean()
    raise FastenerError('Nieznany rodzaj napędu.')


def _extrude_star(radius_out, lo, h):
    cq = _cq()
    ri = radius_out * .72
    rl = radius_out * .2
    out = cq.Workplane('XY').workplane(offset=lo).circle(ri).extrude(h).val()
    for i in range(6):
        a = 2 * math.pi * i / 6
        cx, cy = (radius_out - rl) * math.cos(a), (radius_out - rl) * math.sin(a)
        out = out.fuse(cq.Workplane('XY').workplane(offset=lo).center(cx, cy).circle(rl).extrude(h).val())
    return out.clean()


# ---------------------------------------------------------------------------
# śruba
# ---------------------------------------------------------------------------
def _tip_size(p, pitch, r):
    mode = p['tip_mode']
    if mode == 'none':
        return 0.0
    c = pitch if mode == 'auto' else float(p['tip'])
    return max(0.0, min(c, r * .6))


def build_bolt(p):
    """(bryła, gwinty) śruby w osi Z: łeb od z = −k do 0, trzon od 0 do długości."""
    D = dims(p)
    standard, name, d, pitch = thread_spec(p)
    r = d / 2
    head, L = p['head'], float(p['length'])
    k = D['k'] if head not in ('none', 'set') else 0.0
    tip = _tip_size(p, pitch, r)
    shank_len = L - k if head == 'flat' else L
    # trzon: obrót (z chamfrem na końcu; bez łba także chamfer od strony z = 0)
    pts = []
    if head in ('none', 'set'):
        pts += [(0, 0)] + ([(r - tip, 0), (r, tip)] if tip else [(r, 0)])
    else:
        pts += [(0, -.3), (r, -.3)]
    pts += [(r, shank_len - tip), (r - tip, shank_len)] if tip else [(r, shank_len)]
    pts += [(0, shank_len)]
    shaft = _revolve(pts)
    if head == 'none' or head == 'set':
        body = shaft
    else:
        body = _fuse(_head_solid(p, D, d, k), shaft)
        if p['drive'] != 'none' and head in ROUND_HEADS:
            body = _cut(body, _drive_tool(p['drive'], D, d, -k, min(k * .6, max(D['key'] * 1.1, 1.5)), 1, D['dk'] / 2))
    if head == 'set' and p['drive'] != 'none':
        body = _cut(body, _drive_tool(p['drive'], D, d, 0.0, min(shank_len * .45, D['key'] * 1.2 + 1), 1, r * 1.6))
    start = 0.0 if p['thread_mode'] == 'full' else max(0.0, shank_len - float(p['thread_len']))
    info = dict(origin=[0.0, 0.0, 0.0], axis=[0.0, 0.0, 1.0], internal=False)
    thread = th.make_thread(info, standard, name, p['hand'], start, shank_len, p['clearance'])
    return body, [thread]


def _head_solid(p, D, d, k):
    head = p['head']
    chamfer = bool(p['head_chamfer'])
    s = D['s']
    if head == 'hex':
        return _chamfered_prism(6, s, -k, 0, False, chamfer)
    if head == 'hexflange':
        fl = d * 2.0 if s < d * 2.0 else s * 1.3
        t = max(.25 * k, 1.0)
        flange = _revolve([(0, 0), (fl / 2, 0), (fl / 2, -t * .6), (fl / 2 - t * .6, -t), (0, -t)])
        return _fuse(flange, _chamfered_prism(6, s, -k, -t + .01, False, chamfer))
    if head == 'square':
        return _chamfered_prism(4, s, -k, 0, False, chamfer, circle=.97)
    if head == 'cap':
        R, c = D['dk'] / 2, min(k * .12, .8)
        return _revolve([(0, 0), (R, 0), (R, -k + (c if chamfer else 0)), (R - (c if chamfer else 0), -k), (0, -k)])
    if head == 'button':
        return _dome(D['dk'] / 2, k * .1, k, 0.0, -1)
    if head == 'pan':
        return _dome(D['dk'] / 2, k * .45, k, 0.0, -1)
    if head == 'flat':
        R = D['dk'] / 2
        return _revolve([(0, 0), (d / 2, 0), (R, -k), (0, -k)])
    raise FastenerError('Nieznany rodzaj łba.')


# ---------------------------------------------------------------------------
# nakrętka
# ---------------------------------------------------------------------------
def build_nut(p):
    """(bryła, gwinty) nakrętki w osi Z: od z = 0 do wysokości; otwór pod gwint, pogłębienia i fazy."""
    D = dims(p)
    standard, name, d, pitch = thread_spec(p)
    shape, m, s = p['nut_shape'], D['m'], D['s']
    chamfer_b = p['nut_chamfer'] in ('both', 'bottom')
    chamfer_t = p['nut_chamfer'] in ('both', 'top')
    body_h = m
    if shape in ('hex', 'thin', 'long'):
        body = _chamfered_prism(6, s, 0, m, chamfer_b, chamfer_t)
    elif shape == 'square':
        body = _chamfered_prism(4, s, 0, m, chamfer_b, chamfer_t, circle=.97)
    elif shape == 'flange':
        fl, t = max(d * 2.1, s * 1.25), max(m * .22, 1.0)
        flange = _revolve([(0, 0), (fl / 2 - t * .5, 0), (fl / 2, t * .5), (fl / 2, t), (0, t)])
        body = _fuse(flange, _chamfered_prism(6, s, t - .01, m, False, chamfer_t))
    elif shape == 'nylock':
        hex_h = m * .6
        collar = _revolve([(0, hex_h - .01), (s * .46, hex_h - .01), (s * .46, m - s * .06), (s * .4, m), (0, m)])
        body = _fuse(_chamfered_prism(6, s, 0, hex_h, chamfer_b, False), collar)
    elif shape == 'acorn':
        hd = s * .5
        body_h = m + hd
        dome = _dome(s / 2 * .98, 0, hd, m - .01, 1)
        body = _fuse(_chamfered_prism(6, s, 0, m, chamfer_b, False), dome)
    elif shape == 'wing':
        bd = max(d * 1.9, s * 1.0)
        body = _revolve([(0, 0), (bd / 2, 0), (bd / 2, m), (0, m)])
        t = max(d * .35, 1.2)
        for sign in (1, -1):
            poly = [(sign * bd * .3, 0), (sign * (bd / 2 + 1.6 * d), m * .9), (sign * (bd / 2 + 1.6 * d), m + 1.4 * d),
                    (sign * (bd / 2 + .3 * d), m + .6 * d), (sign * bd * .3, m + .6 * d)]
            cq = _cq()
            wing = cq.Workplane('XZ').polyline(poly).close().extrude(t / 2, both=True).val()
            body = _fuse(body, wing)
        body_h = m + 1.4 * d
    elif shape == 'round':
        dia = max(d * 2.2, s * 1.1)
        body = _revolve([(0, 0), (dia / 2 - .4, 0), (dia / 2, .4), (dia / 2, m - .4), (dia / 2 - .4, m), (0, m)])
        cq = _cq()
        grooves = [_cyl(dia * .035, -1, m + 1).translate((dia / 2 * math.cos(2 * math.pi * i / 24), dia / 2 * math.sin(2 * math.pi * i / 24), 0))
                   for i in range(24)]
        body = _cut(body, cq.Compound.makeCompound(grooves))
    elif shape == 'castle':
        body = _chamfered_prism(6, s, 0, m, chamfer_b, chamfer_t)
        cq = _cq()
        w, depth = max(d * .28, 1.2), m * .55
        slots = [_box(-s, s, -w / 2, w / 2, m - depth, m + 1).rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), a) for a in (0, 60, 120)]
        body = _cut(body, cq.Compound.makeCompound(slots))
    else:
        raise FastenerError('Nieznany kształt nakrętki.')
    rh = th.bore(standard, d, pitch, True) / 2
    blind = shape == 'acorn'
    hole_top = m + .3 * (body_h - m) if blind else m
    cs = max(0.0, d / 2 * 1.04 - rh) if p['nut_csink'] else 0.0
    cs = min(cs, m * .3)
    if blind:
        pts = [(0, -.5), (d / 2 * 1.04 + .5, -.5), (rh, cs), (rh, hole_top), (0, hole_top)] if cs else [(0, -.5), (rh, -.5), (rh, hole_top), (0, hole_top)]
    elif cs:
        pts = [(0, -.5), (rh + cs + .5, -.5), (rh, cs), (rh, m - cs), (rh + cs + .5, m + .5), (0, m + .5)]
        if shape == 'nylock':
            pts = [(0, -.5), (rh + cs + .5, -.5), (rh, cs), (rh, m + .5), (0, m + .5)]
    else:
        pts = [(0, -.5), (rh, -.5), (rh, m + .5), (0, m + .5)]
    if shape == 'wing':
        pts = [(0, -.5), (rh + cs + .5, -.5), (rh, cs), (rh, m + .5), (0, m + .5)] if cs else [(0, -.5), (rh, -.5), (rh, m + .5), (0, m + .5)]
    body = _cut(body, _revolve(pts))
    info = dict(origin=[0.0, 0.0, 0.0], axis=[0.0, 0.0, 1.0], internal=True)
    thread = th.make_thread(info, standard, name, p['hand'], 0.0, hole_top if not blind else m, p['clearance'])
    return body, [thread]


# ---------------------------------------------------------------------------
# komplet: położenie części
# ---------------------------------------------------------------------------
def layout_offsets(p):
    """Przesunięcia (x, y, z) śruby i nakrętki w układzie lokalnym (przed ustawieniem w osi i punkcie)."""
    D = dims(p)
    standard, name, d, pitch = thread_spec(p)
    k = D['k'] if p['head'] not in ('none', 'set') else 0.0
    L = float(p['length'])
    shank = L - k if p['head'] == 'flat' else L
    if p['layout'] == 'apart' or p['make'] != 'both':
        gap = 4.0
        head_w = max(D['s'] / math.cos(math.pi / 6) if p['head'] in ('hex', 'hexflange') else D['dk'], d * 1.4)
        nut_w = max(D['s'] / math.cos(math.pi / 6), d * 2.2)
        nx = (head_w + nut_w) / 2 + gap if p['make'] == 'both' else 0.0
        return (0.0, 0.0, k), (nx, 0.0, 0.0)               # obie części stoją na stole (łeb śruby na płaszczyźnie z = 0 wyżej o k)
    top = shank - float(p['nut_offset']) - D['m']
    return (0.0, 0.0, 0.0), (0.0, 0.0, max(0.0, top))


def build_parts(params):
    """Części zestawu w układzie lokalnym (przed położeniem): [{'name', 'shape', 'threads', 'part'}] - także w procesie liczącym."""
    p = merged(params)
    errors = check(p)
    if errors:
        raise FastenerError(errors[0])
    bolt_off, nut_off = layout_offsets(p)
    out = []
    parts = []
    if p['make'] in ('both', 'bolt'):
        parts.append(('bolt', _name_bolt(p), build_bolt, bolt_off))
    if p['make'] in ('both', 'nut'):
        parts.append(('nut', _name_nut(p), build_nut, nut_off))
    for part, label, builder, off in parts:
        shape, threads = builder(p)
        if p['real']:
            shape = th.real_shape(shape, threads)
            threads = []
        shape = shape.translate(tuple(off)) if any(off) else shape
        if any(off):
            m = np.eye(4)
            m[:3, 3] = off
            threads = [th.transformed(t, m) for t in threads]
        out.append(dict(name=label, shape=shape, threads=[dict(t) for t in threads], part=part))
    return out


def placement(p):
    """Macierz 3×4: oś lokalna Z na wybraną oś, początek w punkcie (x, y, z)."""
    from . import kernel
    p = merged(p)
    axis = dict(AXES).get(p['axis'], (0, 0, 1))
    rot = np.asarray(kernel.rotation_between([0, 0, 1], list(axis)), float)
    m = np.zeros((3, 4))
    m[:, :3] = rot[:3, :3]
    m[:, 3] = (p['x'], p['y'], p['z'])
    return m
