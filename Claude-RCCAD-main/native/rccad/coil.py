"""ZWÓJ (zakładka Bryła): sprężyna / gwint śrubowy (spirala) albo rowkowanie (pierścienie, nie spiralne) z profilu o wybranym kształcie.

Geometria czysta (bez Qt): oś zwoju to normalna układu (punkt, kierunek X, normalna) - płaszczyzny albo ściany bryły, na której zwój leży na płasko.
Wynik to prawdziwa bryła B-Rep (przeciągnięcie profilu po helisie albo obrót profilu wokół osi), łączona z bryłą operacją Nowa / Połącz / Wytnij / Wspólna."""
from __future__ import annotations

import math

import cadquery as cq
import numpy as np

from . import kernel
from .kernel import CadError

KINDS = (('Spirala', 'helix'), ('Rowkowanie', 'grooves'))
DIRS = (('Jedna strona', 'one'), ('Symetrycznie', 'sym'), ('Dwie strony', 'two'))
HANDS = (('Prawy', 'right'), ('Lewy', 'left'))
SHAPES = (('Okrągły', 'round'), ('Kwadratowy', 'square'), ('Prostokątny', 'rect'), ('Trójkątny', 'tri'), ('Trapezowy', 'trap'))
OPS = (('Nowa', 'new'), ('Połącz', 'join'), ('Wytnij', 'cut'), ('Wspólna', 'intersect'))
MAX_GROOVES = 400
MAX_TURNS = 400

DEFAULTS = dict(kind='helix', dir='one', diameter=20.0, turns=5.0, turns2=2.0, pitch=4.0, hand='right', shape='round', size=2.0, size2=2.0,
                u=0.0, v=0.0, w=0.0, angle=0.0, reverse=False, op='join')


def extent_of(shape, size, size2):
    """Wymiar profilu wzdłuż osi (to on musi się zmieścić w skoku)."""
    return float(size) if shape == 'round' else float(size if shape == 'square' else size2)


def check(p):
    """Poprawność parametrów - ten sam komunikat w panelu i przy zapisie kroku."""
    if p['diameter'] <= 0 or p['size'] <= 0 or p['pitch'] <= 0:
        raise CadError('Średnica, wielkość i skok muszą być dodatnie.')
    if p['shape'] not in ('round', 'square') and p['size2'] <= 0:
        raise CadError('Wysokość przekroju musi być dodatnia.')
    if p['kind'] == 'helix' and (p['turns'] <= 0 or p['turns'] > MAX_TURNS):
        raise CadError(f'Liczba obrotów: od 0 do {MAX_TURNS}.')
    if p['kind'] == 'grooves' and not 1 <= int(round(p['turns'])) <= MAX_GROOVES:
        raise CadError(f'Liczba rowków: od 1 do {MAX_GROOVES}.')
    if p['size'] / 2 >= p['diameter'] / 2 - 1e-6:
        raise CadError('Średnica jest za mała dla tego przekroju: przekrój dotykałby osi. Zwiększ średnicę albo zmniejsz wielkość.')
    if extent_of(p['shape'], p['size'], p['size2']) >= p['pitch'] - 1e-6:
        raise CadError('Skok musi być większy niż wysokość przekroju - inaczej sąsiednie zwoje by się przecinały. Zwiększ skok albo zmniejsz wielkość.')


def _profile(shape, R, a, b):
    """Przekrój w płaszczyźnie XZ (X promieniowo, Z wzdłuż osi) ze środkiem w (R, 0, 0)."""
    if shape == 'round':
        return cq.Wire.makeCircle(a / 2, cq.Vector(R, 0, 0), cq.Vector(0, 1, 0))
    if shape == 'square':
        b = a
    hx, hz = a / 2, b / 2
    if shape == 'tri':
        pts = [(R - hx, -hz), (R - hx, hz), (R + hx, 0)]
    elif shape == 'trap':
        pts = [(R - hx, -hz), (R - hx, hz), (R + hx, hz / 2), (R + hx, -hz / 2)]
    else:
        pts = [(R - hx, -hz), (R + hx, -hz), (R + hx, hz), (R - hx, hz)]
    return cq.Wire.makePolygon([cq.Vector(x, 0, z) for x, z in pts], close=True)


def _helix_solid(p):
    R = p['diameter'] / 2
    n1 = float(p['turns'])
    n2 = float(p['turns2']) if p['dir'] == 'two' else 0.0
    if p['dir'] == 'sym':
        z0 = -n1 * p['pitch'] / 2
    else:
        z0 = -n2 * p['pitch']
    total = (n1 + n2) * p['pitch']
    path = cq.Wire.makeHelix(p['pitch'], total, R, lefthand=(p['hand'] == 'left'))
    prof = _profile(p['shape'], R, p['size'], p['size2'])
    solid = cq.Solid.sweep(prof, [], path, True, True)
    solid = cq.Shape.cast(solid.wrapped) if not isinstance(solid, cq.Shape) else solid
    return solid.moved(cq.Location(cq.Vector(0, 0, z0)))


def _ring_solids(p):
    R = p['diameter'] / 2
    n = int(round(p['turns']))
    n2 = int(round(p['turns2'])) if p['dir'] == 'two' else 0
    if p['dir'] == 'sym':
        zs = [(i - (n - 1) / 2) * p['pitch'] for i in range(n)]
    else:
        zs = [i * p['pitch'] for i in range(-n2, n)]
    face = cq.Face.makeFromWires(_profile(p['shape'], R, p['size'], p['size2']))
    ring = cq.Solid.revolve(face, 360, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    return [ring.moved(cq.Location(cq.Vector(0, 0, z))) for z in zs]


def build_tool(frame, p):
    """Bryła zwoju (albo zestaw pierścieni) w układzie świata. frame = (origin, xdir, normal) - oś zwoju to normalna."""
    p = {**DEFAULTS, **p}
    check(p)
    origin, xdir, normal = (np.asarray(v, float) for v in frame)
    if p.get('reverse'):
        normal = -normal
    xdir = xdir - normal * float(xdir @ normal)
    if np.linalg.norm(xdir) < 1e-9:
        raise CadError('Nie można ustalić osi zwoju.')
    try:
        if p['kind'] == 'helix':
            parts = [_helix_solid(p)]
        else:
            parts = _ring_solids(p)
        solid = cq.Compound.makeCompound(parts) if len(parts) > 1 else parts[0]
        solid = solid.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), float(p['angle'])) if p['angle'] else solid
        solid = solid.moved(cq.Location(cq.Vector(float(p['u']), float(p['v']), float(p['w']))))
        plane = cq.Plane(origin=cq.Vector(*map(float, origin)), xDir=cq.Vector(*map(float, xdir)), normal=cq.Vector(*map(float, normal)))
        solid = solid.moved(cq.Location(plane))
    except CadError:
        raise
    except Exception as exc:
        raise CadError('Nie udało się zbudować zwoju dla tych wymiarów. Zmień skok, wielkość albo liczbę obrotów.') from exc
    if solid is None or solid.wrapped.IsNull() or not solid.Solids() or solid.Volume() <= 1e-8:
        raise CadError('Zwój wyszedł pusty. Zmień wymiary.')
    for part in solid.Solids():
        if not kernel.is_valid(part):
            raise CadError('Zwój o tych wymiarach jest niepoprawną geometrią. Zmień skok, wielkość albo liczbę obrotów.')
    return solid


def _bool(op, base, solids):
    """Operacja logiczna z tolerancją 1e-4: powierzchnia helisy (B-spline) przecina się z walcem / płaszczyzną bez tej tolerancji niepoprawnie
    (np. zwój o średnicy równej średnicy walca daje pusty wynik)."""
    try:
        if op == 'join':
            result = base.fuse(*solids, tol=1e-4)
        elif op == 'cut':
            result = base.cut(*solids, tol=1e-4)
        else:
            result = base.intersect(*solids, tol=1e-4)
        return kernel.valid(result.clean())
    except CadError:
        raise
    except Exception as exc:
        raise CadError('Operacja na bryłach nie powiodła się. Sprawdź położenie zwoju.') from exc


def build_result(base, op, frame, p):
    """Kształt po operacji: base - bryła docelowa (None dla Nowa). Dla Nowa zwraca sam zwój."""
    tool = build_tool(frame, p)
    if op == 'new' or base is None:
        return tool
    solids = list(tool.Solids())
    before = len(base.Solids())
    if op not in ('join', 'cut', 'intersect'):
        raise CadError('Nieznana operacja.')
    result = _bool(op, base, solids)
    if op == 'join' and len(result.Solids()) > before:
        raise CadError('Zwój nie dotyka bryły, więc nie ma z czym się połączyć. Przesuń go albo zwiększ średnicę.')
    if op == 'cut' and abs(float(result.Volume()) - float(base.Volume())) < 1e-6:
        raise CadError('Zwój nie przecina bryły - nic by nie wycięto. Przesuń go w głąb bryły.')
    return result
