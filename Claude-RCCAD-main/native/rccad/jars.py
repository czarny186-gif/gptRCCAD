"""POJEMNIKI Z GWINTEM (zakładka Bryła): okrągły pojemnik (podstawa) i wieczko zamykane gwintem - bez Qt.

Każda część to kubek w osi Z: dno w z = 0, otwarty koniec w z = wysokość. Jedna część ma gwint wewnętrzny („nakrętka”), druga zewnętrzny
(czop na końcu). Średnica gwintu wynika ze średnicy pojemnika i grubości ścianki nakrętki, więc gwint nie ma ograniczeń średnicy - rodzaj
(profil zwoju), skok, wysokość, liczba zwojów i kierunek ustawia się niezależnie. Zwoje są prawdziwe (B-Rep) z fazowanymi zakończeniami
(rccad.threads.real_shape); luz do druku 3D rozchyla zwoje na promień. Krok historii 'jar' w history.run_jar."""
from __future__ import annotations

import math

import numpy as np

from . import threads as th

PROFILES = [('Metryczny trójkątny 60°', 'M'), ('Trapezowy 30°', 'Tr'), ('Okrągły (słoiki, armatura)', 'Rd'),
            ('Butelkowy 40° (PCO, GL)', 'GL'), ('Słoikowy płytki (twist / Mason)', 'MASON')]
NUT_ON = [('Wieczko ma gwint wewnętrzny (nakrętka), podstawa zewnętrzny', 'lid'),
          ('Podstawa ma gwint wewnętrzny (nakrętka), wieczko zewnętrzny', 'base')]
LAYOUTS = [('Obok siebie (do druku)', 'apart'), ('Zamknięty (wieczko nakręcone)', 'assembled'), ('Rozsunięty (wieczko nad podstawą)', 'exploded')]
HANDS = [('Prawy', 'right'), ('Lewy', 'left')]
TEXTURES = [('Brak', 'none'), ('Rowki proste (radełko)', 'knurl_straight'), ('Radełkowanie krzyżowe', 'knurl_cross'),
            ('Plaster miodu', 'honeycomb'), ('Kropki', 'dots'), ('Piramidki', 'pyramids'), ('Łuski', 'scales'), ('Trójkąty', 'triangles')]
TEX_ON = [('Podstawa i wieczko', 'both'), ('Tylko podstawa', 'base'), ('Tylko wieczko', 'lid')]
TEX_MODES = [('Wgłębienia', 'concave'), ('Wypustki', 'convex')]

DEFAULTS = dict(
    diameter=60.0, base_h=40.0, lid_h=20.0, nut_on='lid', profile='M', pitch=3.0, thread_h=10.0, hand='right', starts=1,
    wall_base=2.4, wall_lid=2.4, floor_base=2.0, floor_lid=2.0, clearance=0.3, edge=0.6, layout='apart', gap=10.0,
    texture='none', tex_on='both', tex_mode='concave', tex_size=4.0, tex_depth=0.6, tex_margin=1.5,
    x=0.0, y=0.0, z=0.0)

COLLAR = 3.0                   # wysokość pogrubionej ścianki pod ramieniem czopa (mm)
MIN_WALL = 1.2                 # najcieńsza ścianka pod gwintem części z gwintem zewnętrznym (mm)


class JarError(ValueError):
    pass


def merged(params):
    p = dict(DEFAULTS)
    p.update({k: v for k, v in (params or {}).items() if k in DEFAULTS})
    p['starts'] = int(max(1, round(float(p['starts']))))
    return p


def thread_d(p):
    """Średnica nominalna gwintu: wnętrze części z gwintem wewnętrznym (nakrętki) - średnica pojemnika minus dwie ścianki."""
    wall = p['wall_lid'] if p['nut_on'] == 'lid' else p['wall_base']
    return float(p['diameter']) - 2 * float(wall)


def _core(p, internal):
    return th.core(p['profile'], thread_d(p), float(p['pitch']), internal)


def check(p):
    """Lista komunikatów o błędach parametrów (pusta - można budować)."""
    err = []
    D, T, pitch = float(p['diameter']), float(p['thread_h']), float(p['pitch'])
    if p['profile'] not in th.STANDARDS:
        err.append('Nieznany rodzaj gwintu.')
        return err
    if D < 8:
        err.append('Średnica pojemnika musi wynosić co najmniej 8 mm.')
    if min(p['wall_base'], p['wall_lid']) < .4:
        err.append('Ścianka podstawy i wieczka musi mieć co najmniej 0,4 mm.')
    if min(p['floor_base'], p['floor_lid']) < .4:
        err.append('Dno podstawy i wieczka musi mieć co najmniej 0,4 mm.')
    if pitch < .3:
        err.append('Skok gwintu musi wynosić co najmniej 0,3 mm.')
    if err:
        return err
    d = thread_d(p)
    if d < 6:
        err.append(f'Średnica gwintu wychodzi {d:.1f} mm - zmniejsz ściankę nakrętki albo zwiększ średnicę pojemnika.')
        return err
    if pitch > d / 3:
        err.append(f'Skok gwintu ({pitch:g} mm) jest za duży dla średnicy gwintu {d:.1f} mm (największy: {d / 3:.1f} mm).')
    if T < 1.5 * pitch:
        err.append(f'Wysokość gwintu musi wynosić co najmniej 1,5 skoku ({1.5 * pitch:.1f} mm).')
    nut_h, ext_h = (p['lid_h'], p['base_h']) if p['nut_on'] == 'lid' else (p['base_h'], p['lid_h'])
    nut_floor, ext_floor = (p['floor_lid'], p['floor_base']) if p['nut_on'] == 'lid' else (p['floor_base'], p['floor_lid'])
    if nut_h < nut_floor + T + .5:
        err.append(f'Część z gwintem wewnętrznym ({"wieczko" if p["nut_on"] == "lid" else "podstawa"}) jest za niska: potrzeba co najmniej '
                   f'{nut_floor + T + .5:.1f} mm (dno + wysokość gwintu).')
    if ext_h < ext_floor + T + .5:
        err.append(f'Część z gwintem zewnętrznym ({"podstawa" if p["nut_on"] == "lid" else "wieczko"}) jest za niska: potrzeba co najmniej '
                   f'{ext_floor + T + .5:.1f} mm (dno + wysokość gwintu).')
    ri = _core(p, False) / 2 - float(p['clearance']) / 2 - MIN_WALL
    if ri < 2:
        err.append('Za mała średnica albo za głęboki gwint: pod gwintem zewnętrznym nie zostaje miejsce na wnętrze.')
    if p['texture'] != 'none' and float(p['tex_size']) < .8:
        err.append('Element tekstury musi mieć co najmniej 0,8 mm.')
    return err


def name(p):
    p = merged(p)
    return f'Pojemnik Ø{p["diameter"]:g}×{p["base_h"]:g} z wieczkiem'


def _cq():
    import cadquery
    return cadquery


def _revolve(points):
    cq = _cq()
    return cq.Workplane('XZ').polyline([(float(x), float(z)) for x, z in points]).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()


def _cyl(r, z0, z1):
    cq = _cq()
    return cq.Solid.makeCylinder(float(r), float(z1 - z0), cq.Vector(0, 0, float(z0)), cq.Vector(0, 0, 1))


def _thread(p, internal, z0, z1):
    std, d, pitch = p['profile'], thread_d(p), float(p['pitch'])
    c = float(p['clearance']) / 2          # luz całkowity rozkłada się po połowie na gwint wewnętrzny i zewnętrzny
    return dict(standard=std, size=th.custom_name(d, pitch), d=float(d), pitch=pitch, hand=p['hand'], internal=bool(internal),
                origin=[0.0, 0.0, 0.0], axis=[0.0, 0.0, 1.0], radius=float(th.bore(std, d, pitch, internal) / 2),
                other=float(d if internal else th.core(std, d, pitch, internal)), start=float(z0), end=float(z1),
                clearance=float(c), starts=int(p['starts']))


RETRY = (0.0, -0.07, 0.07, -0.19, 0.19, -0.31)


def _threaded(p, body, internal, H, T):
    """Gwint na końcu części. Pojedyncze układy wymiarów (np. skok i wysokość gwintu w całkowitej liczbie zwojów) kończą się w
    OpenCascade błędem sumy brył - wtedy początek gwintu jest przesuwany o ułamek milimetra (zwój nie zmienia się widocznie)."""
    from . import kernel
    last = None
    for off in RETRY:
        thread = _thread(p, internal, H - T + off, H)
        try:
            return th.real_shape(body, [thread]), thread
        except kernel.CadError as exc:
            last = exc
    raise last


def _center(thread):
    """Oś środkowa zwoju przy kącie 0 (z): początek gwintu + połowa szerokości zwoju u dna - faza zwoju potrzebna do spasowania."""
    return float(thread['start']) + th._profile(thread)[2] / 2


def _outer_profile(R, H, e, tail):
    """Obrys zewnętrzny kubka (obrót): faska na dolnej krawędzi, dalej tail = [(r, z), ...] aż do osi."""
    pts = [(0, 0)]
    pts += [(R - e, 0), (R, e)] if e > 1e-6 else [(R, 0)]
    return pts + tail


def build_nut(p, H, floor):
    """Kubek z gwintem wewnętrznym: bryła pełna → gwint (zwoje i fazy wlotu liczone na pełnej bryle) → wnętrze."""
    from . import kernel
    D, T, e = float(p['diameter']), float(p['thread_h']), float(p['edge'])
    R = D / 2
    tail = [(R, H - e), (R - e, H), (0, H)] if e > 1e-6 else [(R, H), (0, H)]
    body = _revolve(_outer_profile(R, H, e, tail))
    body, thread = _threaded(p, body, True, H, T)
    r_root, _rc, _wr, _wc = th._profile(thread)
    cavity = _cyl(r_root - th.OVERLAP, floor, thread['start'])
    return kernel.boolean('subtract', body, [cavity]), _center(thread)


def build_ext(p, H, floor):
    """Kubek z czopem z gwintem zewnętrznym na końcu: ścianka pod gwintem ma co najmniej MIN_WALL."""
    from . import kernel
    D, T, e = float(p['diameter']), float(p['thread_h']), float(p['edge'])
    R, d = D / 2, thread_d(p)
    wall = p['wall_base'] if p['nut_on'] == 'lid' else p['wall_lid']
    body = _revolve(_outer_profile(R, H, e, [(R, H - T), (d / 2, H - T), (d / 2, H), (0, H)]))
    body, thread = _threaded(p, body, False, H, T)
    ri = R - float(wall)
    ri_s = min(ri, _core(p, False) / 2 - float(p['clearance']) / 2 - MIN_WALL)
    if ri_s < ri - 1e-6:
        # cienka ścianka pojemnika nie sięga pod czop (ścianka wieczka + głębokość gwintu je zasłaniają): pod ramieniem czopa ścianka
        # grubieje stożkiem 45° (bez podpór w druku) na wysokości kołnierza, żeby czop opierał się o materiał
        z_top = max(floor + (ri - ri_s) + .5, H - T - COLLAR)
        bore = _revolve([(0, floor), (ri, floor), (ri, z_top - (ri - ri_s)), (ri_s, z_top), (ri_s, H + 1), (0, H + 1)])
    else:
        bore = _revolve([(0, floor), (ri, floor), (ri, H + 1), (0, H + 1)])
    return kernel.boolean('subtract', body, [bore]), _center(thread)


def _textured(shape, p, H, part, bid):
    """Tekstura na bocznej powierzchni walcowej części (silnik tekstur: rccad.tex_engine), w układzie lokalnym części."""
    from . import kernel, tex_engine as te, tex_patterns as tp
    from . import vent_feature as vf
    from .document import Body
    R, e, T = float(p['diameter']) / 2, float(p['edge']), float(p['thread_h'])
    ext = (part == 'base') == (p['nut_on'] == 'lid')          # część z czopem: powierzchnia kończy się na ramieniu
    top = H - T if ext else H - e
    zmid = (e + top) / 2
    body = Body(name(p), shape, 'solid', id=bid).prepared()
    face, _n = kernel.face_at(body.shape, (1.0, 0.0, 0.0), (R, 0.0, zmid), curved=True)
    ref = vf.face_refs(body.shape, [face.wrapped if hasattr(face, 'wrapped') else face])[0]
    ref['point'], ref['normal'] = [R, 0.0, zmid], [1.0, 0.0, 0.0]
    recipe = te.new_recipe(body.id, [ref])
    recipe['p'] = dict(tp.DEFAULTS, pattern=p['texture'], mode=p['tex_mode'], size=float(p['tex_size']), depth=float(p['tex_depth']),
                       height=float(p['tex_depth']), margin=float(p['tex_margin']), fit='auto', accuracy='exact')
    out = te.run([body], recipe)
    return next(b for b in out if b.id == body.id).shape


def _assembly_z(p):
    return float(p['base_h']) + float(p['lid_h']) - float(p['thread_h'])


def build_parts(params):
    """Części w układzie lokalnym: [{'name', 'shape', 'threads', 'part'}] (podstawa, wieczko) w wybranym układzie."""
    p = merged(params)
    errors = check(p)
    if errors:
        raise JarError(errors[0])
    lid_nut = p['nut_on'] == 'lid'
    base, zs_base = (build_ext if lid_nut else build_nut)(p, float(p['base_h']), float(p['floor_base']))
    lid, zs_lid = (build_nut if lid_nut else build_ext)(p, float(p['lid_h']), float(p['floor_lid']))
    if p['texture'] != 'none':
        if p['tex_on'] in ('both', 'base'):
            base = _textured(base, p, float(p['base_h']), 'base', 'jar-base')
        if p['tex_on'] in ('both', 'lid'):
            lid = _textured(lid, p, float(p['lid_h']), 'lid', 'jar-lid')
    D = float(p['diameter'])
    if p['layout'] == 'apart':
        lid = lid.translate((D + 10.0, 0.0, 0.0))
    else:
        flipped = lid.rotate(_cq().Vector(0, 0, 0), _cq().Vector(1, 0, 0), 180)
        # faza: zwój wieczka po odwróceniu ma leżeć dokładnie w środku rowka zwoju podstawy (inaczej zwoje by się przecinały)
        P, h = float(p['pitch']), 1.0 if p['hand'] == 'right' else -1.0
        delta = ((_assembly_z(p) - zs_lid) - zs_base) % P
        alpha = 360.0 * (delta - P / 2) / (h * P * int(p['starts']))
        flipped = flipped.rotate(_cq().Vector(0, 0, 0), _cq().Vector(0, 0, 1), alpha)
        lift = _assembly_z(p) + (float(p['gap']) if p['layout'] == 'exploded' else 0.0)
        lid = flipped.translate((0.0, 0.0, lift))
    return [dict(name='Pojemnik — podstawa', shape=base, threads=[], part='base'),
            dict(name='Pojemnik — wieczko', shape=lid, threads=[], part='lid')]


def placement(p):
    """Macierz 3×4: bez obrotu, początek w punkcie (x, y, z)."""
    p = merged(p)
    m = np.zeros((3, 4))
    m[:, :3] = np.eye(3)
    m[:, 3] = (p['x'], p['y'], p['z'])
    return m
