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


EPS = 1.02             # zapas: przekrój nie dotyka osi ani sąsiedniego zwoju
MIN_SIZE = .01
MAX_SIZE = 100000.0


def _clip(value, low, high):
    return max(low, min(high, value))


def fit(p, changed=()):
    """Parametry doprowadzone do poprawnych granic - bez błędów: edytowany parametr zatrzymuje się na najmniejszej / największej dozwolonej
    wartości (skok nie mniejszy niż wysokość przekroju, średnica nie mniejsza niż przekrój, wielkość nie większa niż średnica i skok),
    a pozostałe konflikty (np. po zmianie kształtu) usuwa zmniejszenie przekroju. changed - nazwy właśnie zmienianych parametrów."""
    p = {**DEFAULTS, **p}
    grooves = p['kind'] == 'grooves'
    for key in ('diameter', 'pitch', 'size', 'size2'):
        p[key] = _clip(float(p[key]), MIN_SIZE, MAX_SIZE)
    if grooves:
        p['turns'] = float(_clip(round(float(p['turns'])), 1, MAX_GROOVES))
        p['turns2'] = float(_clip(round(float(p['turns2'])), 0, MAX_GROOVES))
    else:
        p['turns'] = _clip(float(p['turns']), .05, MAX_TURNS)
        p['turns2'] = _clip(float(p['turns2']), 0.0, MAX_TURNS)
    axial = p['shape'] in ('round', 'square')

    def extent():
        return extent_of(p['shape'], p['size'], p['size2'])

    for name in changed:
        if name == 'pitch':
            p['pitch'] = min(MAX_SIZE, max(p['pitch'], extent() * EPS))
        elif name == 'diameter':
            p['diameter'] = min(MAX_SIZE, max(p['diameter'], p['size'] * EPS))
        elif name == 'size':
            p['size'] = max(MIN_SIZE, min(p['size'], p['diameter'] / EPS, p['pitch'] / EPS if axial else MAX_SIZE))
        elif name == 'size2' and not axial:
            p['size2'] = max(MIN_SIZE, min(p['size2'], p['pitch'] / EPS))
    p['size'] = max(MIN_SIZE, min(p['size'], p['diameter'] / EPS, p['pitch'] / EPS if axial else MAX_SIZE))
    if not axial:
        p['size2'] = max(MIN_SIZE, min(p['size2'], p['pitch'] / EPS))
    return p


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


def _helix_geometry(p):
    R = p['diameter'] / 2
    n1 = float(p['turns'])
    n2 = float(p['turns2']) if p['dir'] == 'two' else 0.0
    z0 = -n1 * p['pitch'] / 2 if p['dir'] == 'sym' else -n2 * p['pitch']
    return R, (n1 + n2) * p['pitch'], z0


def _helix_solid(p):
    R, total, z0 = _helix_geometry(p)
    path = cq.Wire.makeHelix(p['pitch'], total, R, lefthand=(p['hand'] == 'left'))
    prof = _profile(p['shape'], R, p['size'], p['size2'])
    solid = cq.Solid.sweep(prof, [], path, True, True)
    solid = cq.Shape.cast(solid.wrapped) if not isinstance(solid, cq.Shape) else solid
    return solid.moved(cq.Location(cq.Vector(0, 0, z0)))


def _helix_pieces(p):
    """Ten sam zwój pocięty na pojedyncze obroty (kopie jednego przeciągnięcia): operacja logiczna na kilkudziesięciu małych
    bryłach liczy się kilka razy szybciej niż na jednej długiej helisie (czas rośnie szybciej niż liniowo z liczbą obrotów)."""
    R, total, z0 = _helix_geometry(p)
    pitch = p['pitch']
    full = int(total / pitch + 1e-9)
    rest = total - full * pitch
    if full < 2:
        return [_helix_solid(p)]
    left = p['hand'] == 'left'
    prof = _profile(p['shape'], R, p['size'], p['size2'])

    def sweep(length):
        solid = cq.Solid.sweep(prof, [], cq.Wire.makeHelix(pitch, length, R, lefthand=left), True, True)
        return cq.Shape.cast(solid.wrapped) if not isinstance(solid, cq.Shape) else solid

    one = sweep(pitch)
    pieces = [one.moved(cq.Location(cq.Vector(0, 0, z0 + i * pitch))) for i in range(full)]
    if rest > 1e-6 * pitch:
        pieces.append(sweep(rest).moved(cq.Location(cq.Vector(0, 0, z0 + full * pitch))))
    return pieces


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


def local_frame(frame, p):
    """Układ zwoju w świecie (origin, X, Y, Z) - z odwróceniem osi, obrotem początku i przesunięciami: punkt lokalny (a, b, c) = origin + X a + Y b + Z c."""
    origin, xdir, normal = (np.asarray(v, float) for v in frame)
    if p.get('reverse'):
        normal = -normal
    normal = normal / np.linalg.norm(normal)
    xdir = xdir - normal * float(xdir @ normal)
    xdir = xdir / np.linalg.norm(xdir)
    ydir = np.cross(normal, xdir)
    origin = origin + xdir * float(p['u']) + ydir * float(p['v']) + normal * float(p['w'])
    a = math.radians(float(p['angle']))
    x = xdir * math.cos(a) + ydir * math.sin(a)
    y = -xdir * math.sin(a) + ydir * math.cos(a)
    return origin, x, y, normal


def z_range(p):
    """(z dolne, z górne) osi zwoju w układzie lokalnym: koniec helisy albo skrajne pierścienie."""
    p = fit(p)
    n1, n2 = p['turns'], (p['turns2'] if p['dir'] == 'two' else 0.0)
    if p['kind'] == 'grooves':
        n1, n2 = int(round(n1)), int(round(n2))
        if p['dir'] == 'sym':
            half = (n1 - 1) / 2 * p['pitch']
            return -half, half
        return -n2 * p['pitch'], (n1 - 1) * p['pitch']
    if p['dir'] == 'sym':
        return -n1 * p['pitch'] / 2, n1 * p['pitch'] / 2
    return -n2 * p['pitch'], n1 * p['pitch']


def build_tool(frame, p, pieces=False):
    """Bryła zwoju (albo zestaw pierścieni) w układzie świata. frame = (origin, xdir, normal) - oś zwoju to normalna."""
    p = fit(p)
    check(p)
    origin, xdir, normal = (np.asarray(v, float) for v in frame)
    if p.get('reverse'):
        normal = -normal
    xdir = xdir - normal * float(xdir @ normal)
    if np.linalg.norm(xdir) < 1e-9:
        raise CadError('Nie można ustalić osi zwoju.')
    try:
        if p['kind'] == 'helix':
            parts = _helix_pieces(p) if pieces else [_helix_solid(p)]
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
        try:
            result = result.clean()
        except Exception:
            pass                        # czyszczenie ścian bywa niewykonalne dla helisy; wynik surowy jest poprawny
        return kernel.valid(result)
    except CadError:
        raise
    except Exception as exc:
        raise CadError('Operacja na bryłach nie powiodła się. Sprawdź położenie zwoju.') from exc


def build_result(base, op, frame, p):
    """Kształt po operacji: base - bryła docelowa (None dla Nowa). Dla Nowa zwraca sam zwój. Zwój poza bryłą nie jest błędem (wynik bez zmian / osobny element) - uwagę podaje note()."""
    new = op == 'new' or base is None
    tool = build_tool(frame, p, pieces=not new)
    if new:
        return tool
    solids = list(tool.Solids())
    if op not in ('join', 'cut', 'intersect'):
        raise CadError('Nieznana operacja.')
    return _bool(op, base, solids)


def note(base, op, result):
    """Podpowiedź, gdy zwój nie działa na bryłę (zamiast błędu): tekst albo None."""
    if base is None or op in ('new', 'intersect'):
        return None
    if op == 'cut' and abs(float(result.Volume()) - float(base.Volume())) < 1e-6:
        return 'Zwój nie przecina bryły - nic nie zostanie wycięte. Przesuń go w głąb bryły.'
    if op == 'join' and len(result.Solids()) > len(base.Solids()):
        return 'Zwój nie dotyka bryły - powstanie osobny element. Przesuń go albo zwiększ średnicę.'
    return None
