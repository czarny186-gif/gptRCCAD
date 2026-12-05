"""Układy przekładni (zakładka Przekładnie → Układy): przekładnia planetarna, zębatka z kołem, para jodełkowa, para stożkowa, ślimak
ze ślimacznicą. Silnik bez Qt - korzysta z pary kół (gears.pair), zarysu (gears.profile) i brył kół (gears.occ).

Każdy układ zwraca SystemResult: części (nazwa, bryła w położeniu zazębienia, parametry koła), wyniki kontroli i informacje do wyświetlenia.
Układ współrzędnych: koło 1 / słońce / koło z zębatką - oś Z w początku układu; reszta wg opisu w funkcji."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, fields

import numpy as np

from .pair import PairParams, solve as solve_pair
from .params import Check, GearParams, derived, validate
from .profile import GearError, profile

KINDS = ('planetary', 'rack', 'herringbone', 'bevel', 'worm')
TITLES = {'planetary': 'Planetarna', 'rack': 'Koło z zębatką', 'herringbone': 'Jodełkowa', 'bevel': 'Stożkowa', 'worm': 'Ślimakowa'}
LONG_TITLES = {'planetary': 'Przekładnia planetarna (słońce, satelity, koło koronowe)', 'rack': 'Koło zębate z zębatką (listwą)',
               'herringbone': 'Para jodełkowa (zęby daszkowe)', 'bevel': 'Para stożkowa (zęby proste, osie pod kątem 90°)',
               'worm': 'Przekładnia ślimakowa (ślimak i ślimacznica)'}


@dataclass
class SystemParams:
    kind: str = 'planetary'
    module: float = 2.0                 # moduł normalny (ślimak: moduł osiowy; stożkowa: moduł zewnętrzny)
    pressure: float = 20.0
    helix: float = 0.0                  # kąt pochylenia (planetarna, zębatka, jodełkowa); 0 = zęby proste
    hand: str = 'right'
    width: float = 12.0
    backlash: float = 0.1
    # planetarna
    z_sun: int = 20
    z_planet: int = 16
    planets: int = 3
    z_ring: int = 0                     # 0 = z_sun + 2·z_planet
    sun_bore: float = 5.0
    planet_bore: float = 4.0
    ring_rim: float = 0.0               # 0 = dobrana sama
    carrier: bool = True                # nośnik: płyta z osiami satelitów
    carrier_thick: float = 4.0
    # zębatka
    pinion_teeth: int = 20
    rack_teeth: int = 10
    rack_base: float = 8.0              # grubość listwy pod stopami zębów
    pinion_shift: float = 0.0
    pinion_bore: float = 5.0
    # jodełkowa, stożkowa
    teeth1: int = 20
    teeth2: int = 40
    groove: float = 0.0                 # jodełkowa: rowek środkowy
    bore1: float = 5.0
    bore2: float = 8.0
    face: float = 0.0                   # stożkowa: szerokość uzębienia (0 = R/3)
    hub: float = 8.0                    # stożkowa: wysokość piasty z tyłu koła
    # ślimakowa
    starts: int = 1
    q: float = 10.0                     # współczynnik średnicy ślimaka: d₁ = q·m
    wheel_teeth: int = 30
    worm_length: float = 32.0
    worm_bore: float = 0.0
    wheel_bore: float = 6.0
    wheel_width: float = 0.0            # 0 = dobrana sama

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        names = {f.name for f in fields(cls)}
        p = cls(**{k: v for k, v in dict(data or {}).items() if k in names})
        for k in ('z_sun', 'z_planet', 'planets', 'z_ring', 'pinion_teeth', 'rack_teeth', 'teeth1', 'teeth2', 'starts', 'wheel_teeth'):
            setattr(p, k, int(round(getattr(p, k))))
        p.carrier = bool(p.carrier)
        return p


@dataclass
class Part:
    name: str
    shape: object                       # bryła w położeniu zazębienia
    gear: dict | None = None            # parametry koła (GearParams) - gdy część jest kołem z generatora
    place: list | None = None           # macierz 3x4 położenia koła z generatora


@dataclass
class SystemResult:
    params: SystemParams
    parts: list = field(default_factory=list)
    checks: list = field(default_factory=list)
    info: dict = field(default_factory=dict)

    @property
    def ok(self):
        return not any(c.level == 'error' for c in self.checks)


def _cq():
    import cadquery
    return cadquery


def _matrix(angle, x=0.0, y=0.0, z=0.0):
    c, s = math.cos(angle), math.sin(angle)
    return [[c, -s, 0.0, float(x)], [s, c, 0.0, float(y)], [0.0, 0.0, 1.0, float(z)]]


def _placed(shape, matrix):
    from OCP.gp import gp_Trsf
    import cadquery as cq
    M = np.asarray(matrix, float)
    t = gp_Trsf()
    t.SetValues(*[float(M[i, j]) for i in range(3) for j in range(4)])
    return shape.moved(cq.Location(t))


def _gear_solid(gp):
    from . import occ
    return occ.gear_solid(gp)


def name_of(p):
    p = p if isinstance(p, SystemParams) else SystemParams.from_dict(p)
    t = TITLES[p.kind]
    if p.kind == 'planetary':
        return f'Przekładnia planetarna z{p.z_sun}/{p.z_planet}×{p.planets} m{p.module:g}'
    if p.kind == 'rack':
        return f'Koło z{p.pinion_teeth} z zębatką m{p.module:g}'
    if p.kind == 'worm':
        return f'Przekładnia ślimakowa {p.starts}/{p.wheel_teeth} m{p.module:g}'
    return f'Para {t.lower()} z{p.teeth1}/{p.teeth2} m{p.module:g}'


def check_params(p: SystemParams):
    """Błędy parametrów (lista komunikatów), zanim cokolwiek zostanie zbudowane."""
    err = []
    if p.kind not in KINDS:
        return ['Nieznany rodzaj przekładni.']
    if p.module <= 0 or p.width <= 0:
        err.append('Moduł i szerokość muszą być dodatnie.')
    if p.kind == 'planetary':
        zr = p.z_ring or p.z_sun + 2 * p.z_planet
        if p.planets < 2 or p.planets > 8:
            err.append('Liczba satelitów: 2 ... 8.')
        elif (p.z_sun + zr) % p.planets:
            ok = [n for n in range(2, 9) if (p.z_sun + zr) % n == 0]
            err.append(f'Warunek składania: (z słońca + z koła koronowego) = {p.z_sun + zr} musi dzielić się przez liczbę satelitów '
                       f'({p.planets}). Dla tych zębów możliwe: {", ".join(map(str, ok)) or "żadna liczba 2...8"}.')
        if zr != p.z_sun + 2 * p.z_planet:
            err.append(f'Koło koronowe musi mieć z = z słońca + 2·z satelity = {p.z_sun + 2 * p.z_planet} zębów (bez korekcji).')
    if p.kind == 'worm':
        if not 1 <= p.starts <= 6:
            err.append('Liczba zwojów ślimaka: 1 ... 6.')
        if p.q < 5:
            err.append('Współczynnik średnicy ślimaka q musi wynosić co najmniej 5.')
        if p.wheel_teeth < 17 or p.wheel_teeth <= p.starts:
            err.append('Ślimacznica: co najmniej 17 zębów (i więcej niż zwojów ślimaka).')
    if p.kind == 'rack' and not 2 <= p.rack_teeth <= 200:
        err.append('Liczba zębów zębatki: 2 ... 200.')
    if p.kind == 'bevel':
        if p.teeth1 < 8 or p.teeth2 < 8:
            err.append('Koła stożkowe: co najmniej 8 zębów.')
    return err


# ============================================================================================================ planetarna
def solve_planetary(p: SystemParams) -> SystemResult:
    res = SystemResult(p)
    zs, zp = p.z_sun, p.z_planet
    zr = p.z_ring or zs + 2 * zp
    base = dict(module=p.module, pressure=p.pressure, helix=p.helix, width=p.width, backlash=p.backlash)
    # wieniec liczy się pierwszy (korekcja dobierana sama usuwa interferencję), potem słońce dopasowane do tej samej odległości osi
    ring = solve_pair(PairParams(kind='internal', teeth1=zp, teeth2=zr, hand=p.hand, bore1=p.planet_bore, rim_diameter=p.ring_rim,
                                 auto_shift=True, **base))
    res.checks += [Check(c.level, 'z_ring', f'Koło koronowe: {c.message}') for c in ring.checks]
    if not ring.ok:
        return res
    a = ring.center
    sp = solve_pair(PairParams(kind='external', teeth1=zp, teeth2=zs, hand=p.hand, bore1=p.planet_bore, bore2=p.sun_bore, center=a,
                               auto_shift=False, shift1=ring.gear1.shift, **base))
    res.checks += [Check(c.level, 'z_sun', f'Słońce: {c.message}') for c in sp.checks]
    if not sp.ok:
        return res
    gp_ = ring.gear1
    n = p.planets
    if 2 * a * math.sin(math.pi / n) < derived(gp_)['da'] + .5:
        res.checks.append(Check('error', 'planets', f'Satelity ({n}) zderzają się ze sobą - zmniejsz liczbę satelitów albo ich zęby.'))
        return res
    sun_gear, ring_gear = sp.gear2, ring.gear2
    angles = [2 * math.pi * k / n for k in range(n)]
    theta = [math.pi + math.pi / zp + phi * (1 + zs / zp) for phi in angles]
    ring_rot = angles[0] + math.pi / zr + (theta[0] - angles[0]) * zp / zr
    res.parts.append(('Słońce', sun_gear, _matrix(0.0)))
    res.parts.append(('Koło koronowe', ring_gear, _matrix(ring_rot)))
    for k, (phi, th) in enumerate(zip(angles, theta)):
        res.parts.append((f'Satelita {k + 1}', gp_, _matrix(th, a * math.cos(phi), a * math.sin(phi))))
    res.info = dict(ratio_ring_fixed=1 + zr / zs, ratio_carrier_fixed=-zr / zs, center=a, z_ring=zr, planets=n)
    return res


def carrier_solids(p, a, gp_, z0):
    """Nośnik satelitów: płyta z otworem centralnym i osie satelitów (sworznie) przez otwory satelitów."""
    import cadquery as cq
    n = p.planets
    pin_d = max(p.planet_bore - .4, 1.0)
    outer = a + max(pin_d, 4.0) * 1.2 + 2.0
    plate = cq.Workplane('XY').circle(outer).extrude(p.carrier_thick).translate((0, 0, z0 - p.carrier_thick - .5))
    plate = plate.cut(cq.Workplane('XY').circle(max(p.sun_bore / 2 + 2.0, 3.0)).extrude(p.carrier_thick + 2).translate((0, 0, z0 - p.carrier_thick - 1)))
    shape = plate.val()
    pins = []
    for k in range(n):
        phi = 2 * math.pi * k / n
        pin = cq.Workplane('XY').circle(pin_d / 2).extrude(p.carrier_thick + .5 + p.width + 1.0).translate(
            (a * math.cos(phi), a * math.sin(phi), z0 - p.carrier_thick - .5))
        pins.append(pin.val())
    return shape, pins


def build_planetary(p: SystemParams) -> SystemResult:
    res = solve_planetary(p)
    if not res.ok:
        return res
    built = []
    cache = {}
    for name, gp_, place in res.parts:
        key = repr(gp_.to_dict())
        if key not in cache:
            cache[key] = _gear_solid(gp_)
        built.append(Part(name, _placed(cache[key], place), gp_.to_dict(), place))
    if p.carrier and p.planet_bore > 1.2:
        plate, pins = carrier_solids(p, res.info['center'], res.parts[2][1], 0.0)
        built.append(Part('Nośnik', plate))
        built += [Part(f'Oś satelity {k + 1}', pin) for k, pin in enumerate(pins)]
    res.parts = built
    return res


# ============================================================================================================ zębatka z kołem
def rack_solid(p: SystemParams, pinion: GearParams):
    """Zębatka (listwa): przekrój poprzeczny to trapez zęba o kącie przyporu czołowym; zęby skośne - przekrój wyciągnięty ukośnie."""
    cq = _cq()
    beta = math.radians(p.helix)
    mt = p.module / math.cos(beta)
    alpha_t = math.atan(math.tan(math.radians(p.pressure)) / math.cos(beta))
    pitch = math.pi * mt
    s = pitch / 2
    ha, hf = p.module, 1.25 * p.module
    h_tip, h_root = s / 2 - ha * math.tan(alpha_t), s / 2 + hf * math.tan(alpha_t)
    n = p.rack_teeth
    xs = [k * pitch for k in range(n)]
    base_y = -hf - p.rack_base
    pts = [(xs[0] - pitch / 2, base_y), (xs[-1] + pitch / 2, base_y), (xs[-1] + pitch / 2, -hf)]
    for xc in reversed(xs):
        pts += [(xc + h_root, -hf), (xc + h_tip, ha), (xc - h_tip, ha), (xc - h_root, -hf)]
    pts.append((xs[0] - pitch / 2, -hf))
    cleaned = [pts[0]]
    for q in pts[1:]:
        if math.hypot(q[0] - cleaned[-1][0], q[1] - cleaned[-1][1]) > 1e-9:
            cleaned.append(q)
    wire = cq.Wire.makePolygon([cq.Vector(x, y, 0) for x, y in cleaned], close=True)
    skew = p.width * math.tan(beta) * (1 if p.hand == 'right' else -1)
    solid = cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), cq.Vector(skew, 0, p.width))
    return solid, xs, pitch


def build_rack(p: SystemParams) -> SystemResult:
    res = SystemResult(p)
    helical = p.helix > 0
    gp_ = GearParams(kind='helical_ext' if helical else 'spur_ext', module=p.module, teeth=p.pinion_teeth, pressure=p.pressure,
                     helix=p.helix if helical else 15.0, hand=p.hand, width=p.width, shift=p.pinion_shift, backlash=p.backlash,
                     bore=p.pinion_bore)
    res.checks += validate(gp_)
    if any(c.level == 'error' for c in res.checks):
        return res
    prof = profile(gp_)
    d = derived(gp_)
    rack, xs, pitch = rack_solid(p, gp_)
    r_pitch = d['d'] / 2
    px = xs[len(xs) // 2]
    cy = r_pitch + p.pinion_shift * p.module                  # kółko toczne dotyka prostej tocznej zębatki (korekcja odsuwa koło)
    clearance = cy - d['da'] / 2 - (-1.25 * p.module)         # głowa zęba koła nad dnem wrębu zębatki: odległość od linii stóp
    clearance = cy - d['da'] / 2 + 1.25 * p.module if False else (cy - d['da'] / 2) - (-1.25 * p.module)
    res.info = dict(pinion_pitch_d=d['d'], rack_pitch=pitch, rack_length=len(xs) * pitch, travel_per_rev=math.pi * d['d'])
    place = _matrix(-math.pi / 2 - math.pi / p.pinion_teeth, px, cy)
    res.parts = [Part('Zębatka', rack), Part('Koło z zębatką', _placed(_gear_solid(gp_), place), gp_.to_dict(), place)]
    return res


# ============================================================================================================ jodełkowa
def herringbone_solid(gp: GearParams, groove: float):
    """Koło daszkowe: dwie połówki o przeciwnych skosach (druga to odbicie pierwszej). Bez rowka powłoka jest zszywana z
    ścian obu połówek (bez operacji logicznych - o rząd szybciej); z rowkiem środkowym o średnicy stóp - suma z walcem."""
    import cadquery as cq
    from . import occ
    half = (float(gp.width) - groove) / 2
    hp = GearParams.from_dict(dict(gp.to_dict(), width=half))
    if groove <= 1e-9:
        prof = profile(hp)
        outline = occ.outline_wire(hp)
        bore = occ.bore_wire(hp)
        holes = [bore] if bore is not None else []
        faces = occ._teeth_lateral(hp, half)
        mirrored = [cq.Face(f.mirror('XY', cq.Vector(0, 0, half)).wrapped) for f in faces]
        faces = faces + mirrored
        faces.append(occ.plane_face(outline, holes))
        faces.append(occ.plane_face(outline, holes, 2 * half))
        if bore is not None:
            faces += occ._lateral(bore, 0.0, 2 * half)
        shape = occ._sew(faces)
        if shape is not None and occ.solid_report(shape)['ok']:
            sol = shape.Solids()
            shape = sol[0] if len(sol) == 1 else shape
            occ.remember_box(shape, GearParams.from_dict(dict(gp.to_dict(), width=2 * half)))
            return shape
    one = _gear_solid(hp)
    other = one.mirror('XY').translate((0, 0, 2 * half + groove))
    core = cq.Workplane('XY').circle(derived(gp)['df'] / 2).extrude(groove + 2e-3).translate((0, 0, half - 1e-3)).val() if groove > 1e-9 else None
    shape = one.fuse(other) if core is None else one.fuse(other).fuse(core)
    if gp.bore > 0 and core is not None:
        shape = shape.cut(cq.Workplane('XY').circle(gp.bore / 2).extrude(gp.width + 2).translate((0, 0, -1)).val())
    shape = shape.clean()
    return shape.Solids()[0] if len(shape.Solids()) == 1 else shape


def build_herringbone(p: SystemParams) -> SystemResult:
    res = SystemResult(p)
    hel = p.helix if p.helix > 0 else 25.0
    pp = PairParams(kind='external', teeth1=p.teeth1, teeth2=p.teeth2, module=p.module, pressure=p.pressure, helix=hel, hand=p.hand,
                    width=(p.width - p.groove) / 2, backlash=p.backlash, bore1=p.bore1, bore2=p.bore2)
    pr = solve_pair(pp)
    res.checks += pr.checks
    if not pr.ok:
        return res
    for name, gp_, place in (('Koło daszkowe 1', pr.gear1, pr.place1), ('Koło daszkowe 2', pr.gear2, pr.place2)):
        full = GearParams.from_dict(dict(gp_.to_dict(), width=p.width))
        res.parts.append(Part(name, _placed(herringbone_solid(full, p.groove), place), full.to_dict(), None))
    res.info = dict(ratio=pr.ratio, center=pr.center, contact_ratio=pr.contact_ratio, alpha_w=pr.alpha_w)
    return res


# ============================================================================================================ stożkowa
def bevel_blank(p: SystemParams, z, z_other, bore, hub):
    """Koło stożkowe o zębach prostych (przybliżenie Tredgolda): zarys zęba koła zastępczego o z/cos δ zębach naniesiony na okrąg
    podziałowy koła, wyciągnięty do wierzchołka stożka (przejście między dwoma przekrojami podobnymi względem wierzchołka)."""
    cq = _cq()
    m = p.module
    delta = math.atan2(z, z_other)
    r = m * z / 2
    R = r / math.sin(delta)
    b = p.face or R / 3
    zv = max(8, round(z / math.cos(delta)))
    mv = m                                   # ten sam moduł obu kół - zarysy zębów obu kół są sprzężone
    gv = GearParams(kind='spur_ext', module=mv, teeth=zv, pressure=p.pressure, helix=15.0, hand='right', width=1.0, shift=0.0,
                    backlash=p.backlash)
    from . import occ
    prof = profile(gv)
    tooth = occ.tooth_wire(gv)
    shift = r - mv * zv / 2
    from OCP.gp import gp_Trsf, gp_Vec, gp_Ax1, gp_Pnt, gp_Dir
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform, BRepBuilderAPI_MakeWire, BRepBuilderAPI_MakeEdge
    from OCP.TopoDS import TopoDS
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.gp import gp_GTrsf, gp_Mat, gp_XYZ
    from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform
    # zarys zęba koła zastępczego leży na stożku dopełniającym, a przekrój jest płaski: wysokość zęba w kierunku promieniowym
    # wydłuża się o 1/cos δ (wymiar styczny zostaje), a zarys przesuwa się z promienia podziałowego koła zastępczego na rzeczywisty
    cd = 1.0 / math.cos(delta)
    gt = gp_GTrsf()
    gt.SetVectorialPart(gp_Mat(cd, 0, 0, 0, 1, 0, 0, 0, 1))
    gt.SetTranslationPart(gp_XYZ(r - (mv * zv / 2) * cd, 0, 0))
    base_edges = []
    ex = TopExp_Explorer(BRepBuilderAPI_GTransform(tooth.wrapped, gt, True).Shape(), TopAbs_EDGE)
    while ex.More():
        base_edges.append(TopoDS.Edge_s(ex.Current()))
        ex.Next()
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve

    def rot(e, ang):
        t = gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), ang)
        return TopoDS.Edge_s(BRepBuilderAPI_Transform(e, t, True).Shape())

    def ends(edges):
        a = BRepAdaptor_Curve(edges[0])
        z_ = BRepAdaptor_Curve(edges[-1])
        return a.Value(a.FirstParameter()), z_.Value(z_.LastParameter())
    first, last = ends(base_edges)
    builder = BRepBuilderAPI_MakeWire()
    step = 2 * math.pi / z
    prev_end = None
    for i in range(z):
        edges = [rot(e, i * step) for e in base_edges]
        s, e_ = ends(edges)
        if prev_end is not None and prev_end.Distance(s) > 1e-7:
            builder.Add(BRepBuilderAPI_MakeEdge(prev_end, s).Edge())
        for e in edges:
            builder.Add(e)
        prev_end = e_
    s0 = ends([rot(e, 0) for e in base_edges])[0]
    if prev_end.Distance(s0) > 1e-7:
        builder.Add(BRepBuilderAPI_MakeEdge(prev_end, s0).Edge())
    wire_o = cq.Wire(builder.Wire())
    k = (R - b) / R
    H = r / math.tan(delta)
    wire_o = wire_o.translate(cq.Vector(0, 0, H))
    tf = gp_Trsf()
    tf.SetScale(gp_Pnt(0, 0, 0), k)
    wire_i = cq.Wire(TopoDS.Wire_s(BRepBuilderAPI_Transform(wire_o.wrapped, tf, True).Shape()))
    teeth = cq.Solid.makeLoft([wire_i, wire_o], True)
    shape = teeth
    if hub > 0:
        r_hub = max(bore / 2 + 2.5, min(prof.rf * 0 + r * .55, r * .75))
        shape = shape.fuse(cq.Workplane('XY').circle(r_hub).extrude(hub).translate((0, 0, H)).val())
    if bore > 0:
        shape = shape.cut(cq.Workplane('XY').circle(bore / 2).extrude(H * 2 + hub).translate((0, 0, -H * .5)).val())
    shape = shape.clean()
    info = dict(delta=math.degrees(delta), R=R, b=b, r=r, H=H)
    return (shape.Solids()[0] if len(shape.Solids()) == 1 else shape), info


def build_bevel(p: SystemParams) -> SystemResult:
    res = SystemResult(p)
    s1, i1 = bevel_blank(p, p.teeth1, p.teeth2, p.bore1, p.hub)
    s2, i2 = bevel_blank(p, p.teeth2, p.teeth1, p.bore2, p.hub)
    if i1['b'] > i1['R'] / 3 + 1e-9:
        res.checks.append(Check('warning', 'face', f'Szerokość uzębienia {i1["b"]:.2f} mm jest większa niż R/3 = {i1["R"] / 3:.2f} mm (zalecane do R/3).'))
    # koło 2: oś lokalna Z -> globalna X (obrót o 180° wokół osi (1,0,1)/√2), wrąb naprzeciw zęba zębnika
    rot = [[0.0, 0.0, 1.0, 0.0], [0.0, -1.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0]]
    turn = _matrix(math.pi / p.teeth2)
    s2 = _placed(_placed(s2, turn), rot)
    res.parts = [Part('Koło stożkowe 1', s1), Part('Koło stożkowe 2', s2)]
    res.info = dict(ratio=p.teeth2 / p.teeth1, delta1=i1['delta'], delta2=i2['delta'], R=i1['R'], b=i1['b'])
    return res


# ============================================================================================================ ślimakowa
def worm_solid(p: SystemParams):
    """Ślimak: walec z prawdziwym zwojem trapezowym (kąt przyporu α w przekroju osiowym), zwoje 1-6; oś X, od x = 0 do długości."""
    import cadquery as cq
    from .. import threads as th
    m = p.module
    d1 = p.q * m
    da = d1 + 2 * m
    depth = 2.25 * m
    alpha = math.radians(p.pressure)
    pitch = math.pi * m
    w_crest = max(.15 * m, pitch / 2 - 2 * m * math.tan(alpha))
    L = p.worm_length
    body = cq.Workplane('XY').circle(da / 2).extrude(L).val()
    thread = dict(standard='Tr', size=f'Ślimak m{m:g}', d=da, pitch=pitch, hand=p.hand, internal=False, origin=[0, 0, 0], axis=[0, 0, 1],
                  radius=da / 2 - depth, other=da, start=0.0, end=L, clearance=0.0, starts=int(p.starts), angle=2 * p.pressure,
                  depth=depth, w_crest=w_crest, w_root_limit=.97)
    worm = th.real_shape(body, [thread])
    if p.worm_bore > 0:
        worm = worm.cut(cq.Workplane('XY').circle(p.worm_bore / 2).extrude(L + 2).translate((0, 0, -1)).val())
    return worm


WORM_PHASE = {'right': 3.34, 'left': 0.2}      # faza osiowa zwoju względem osi ślimacznicy (mm, modulo skok)


def build_worm(p: SystemParams) -> SystemResult:
    cq = _cq()
    res = SystemResult(p)
    m = p.module
    d1 = p.q * m
    lead = math.pi * m * p.starts
    gamma = math.atan(lead / (math.pi * d1))
    z2 = p.wheel_teeth
    d2 = z2 * m
    a = (d1 + d2) / 2
    mn = m * math.cos(gamma)
    width = p.wheel_width or round(.75 * (d1 + 2 * m), 2)
    gp_ = GearParams(kind='helical_ext', module=mn, teeth=z2, pressure=p.pressure, helix=math.degrees(gamma), hand=p.hand, width=width,
                     shift=0.0, backlash=p.backlash, bore=p.wheel_bore)
    res.checks += validate(gp_)
    if any(c.level == 'error' for c in res.checks):
        return res
    wheel = _gear_solid(gp_)
    from . import occ
    # faza: ząb ślimacznicy w płaszczyźnie środkowej (tam leży oś ślimaka) wypada dokładnie na osi +Y, a zwój ślimaka ma stałą,
    # wyznaczoną doświadczalnie fazę osiową (WORM_PHASE) - dzięki temu ślimacznica wchodzi w rowki ślimaka bez szukania
    pitch_ang = 2 * math.pi / z2
    psi = (math.pi / 2 - occ.twist_angle(gp_) / 2) % pitch_ang
    wheel = _placed(wheel, _matrix(psi))
    worm = worm_solid(p)
    L = p.worm_length
    P = math.pi * m
    c = WORM_PHASE[p.hand] + (1 if p.hand == 'right' else -1) * (p.starts - 1) * P / 4   # kolejne zwoje - przesunięcie o ćwierć skoku
    tx = c - round((L / 2 + c) / P) * P
    worm_pl = _placed(worm, [[0.0, 0.0, 1.0, tx], [0.0, 1.0, 0.0, a], [-1.0, 0.0, 0.0, width / 2]])
    wheel_gear = Part('Ślimacznica', wheel, gp_.to_dict(), _matrix(psi))
    removed = 0.0
    try:                                         # „frezowanie obwiedniowe”: ślimacznica przycięta ślimakiem - zęby dokładnie sprzężone
        cut = wheel.cut(worm_pl)
        if cut.isValid() and len(cut.Solids()) == 1 and cut.Volume() > .9 * wheel.Volume():
            wheel_gear = Part('Ślimacznica', cut.Solids()[0])
            removed = wheel.Volume() - cut.Volume()
    except Exception:
        pass
    res.parts = [Part('Ślimak', worm_pl), wheel_gear]
    res.info['hob_removed'] = removed
    res.info.update(ratio=z2 / p.starts, lead_angle=math.degrees(gamma), center=a, d1=d1, d2=d2,
                    self_locking=math.degrees(gamma) < 5.0)
    if math.degrees(gamma) < 5:
        res.checks.append(Check('warning', 'q', f'Kąt wzniosu ślimaka {math.degrees(gamma):.1f}° (< 5°): przekładnia samohamowna (nie da się napędzić od strony ślimacznicy).'))
    return res


def build(p) -> SystemResult:
    """Cały układ (bryły B-Rep) z parametrów."""
    p = p if isinstance(p, SystemParams) else SystemParams.from_dict(p)
    errors = check_params(p)
    if errors:
        raise GearError(errors[0])
    fn = dict(planetary=build_planetary, rack=build_rack, herringbone=build_herringbone, bevel=build_bevel, worm=build_worm)[p.kind]
    res = fn(p)
    bad = [c for c in res.checks if c.level == 'error']
    if bad:
        raise GearError(bad[0].message)
    return res
