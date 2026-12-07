"""Obraz-podkład: kliknięcie ściany bryły dopasowuje rozmiar obrazu do ściany i ustawia go na jej środku."""
import math
import unittest

import cadquery as cq
import numpy as np

from rccad import kernel
from rccad.image_ui import ImageTools


class ImageFitTests(unittest.TestCase):
    def face(self, solid, selector):
        return solid.faces(selector).val()

    def fit(self, solid, selector, w, h):
        face = self.face(solid, selector)
        n = face.normalAt().toTuple()
        frame = kernel.face_frame(face.Center().toTuple(), n)
        return ImageTools._image_fit_to_face(dict(info=dict(w=w, h=h)), frame, face)

    def test_wide_image_fits_width_of_face(self):
        box = cq.Workplane('XY').box(80, 40, 10)
        width, center, fw, fh, uv = self.fit(box, '>Z', 400, 200)         # obraz 2:1 na ścianie 80 × 40
        self.assertAlmostEqual(width, 80.0, 3)
        self.assertAlmostEqual(fw * fh, 3200.0, 2)
        self.assertTrue(np.allclose(center, [0, 0, 5], atol=1e-6))

    def test_tall_image_fits_height_of_face(self):
        box = cq.Workplane('XY').box(80, 40, 10)
        width, _c, _fw, _fh, _uv = self.fit(box, '>Z', 200, 400)           # obraz 1:2: wysokość ściany 40 → szerokość 20
        self.assertAlmostEqual(width, 20.0, 3)

    def test_side_face_and_off_center_face(self):
        box = cq.Workplane('XY').box(60, 20, 30).translate((100, 50, 10))
        width, center, fw, fh, uv = self.fit(box, '>X', 300, 300)
        self.assertAlmostEqual(width, 20.0, 3)                        # ściana 20 × 30, obraz kwadratowy
        self.assertAlmostEqual(center[0], 130.0, 3)
        self.assertAlmostEqual(center[1], 50.0, 3)

    def test_contours_use_plane_coordinates_of_face_center(self):
        from rccad import imagebg
        box = cq.Workplane('XY').box(60, 20, 30).translate((100, 50, 10))
        face = box.faces('>X').val()
        frame = kernel.face_frame(face.Center().toTuple(), face.normalAt().toTuple())
        _w, _c, _fw, _fh, uv = ImageTools._image_fit_to_face(dict(info=dict(w=10, h=10)), frame, face)
        loops = [[(0, 0), (10, 0), (10, 10), (0, 10)]]
        wires = imagebg.contour_wires(frame, loops, (10, 10), 20.0, uv)             # współrzędne (U, V), nie punkt 3D
        self.assertEqual(len(wires), 1)

    def test_nested_contours_become_one_sketch_with_hole(self):
        from rccad import imagebg
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        outer = [(0, 0), (40, 0), (40, 40), (0, 40)]
        inner = [(10, 10), (30, 10), (30, 30), (10, 30)]
        island = [(15, 15), (25, 15), (25, 25), (15, 25)]
        wires = imagebg.contour_wires(frame, [outer, inner, island], (40, 40), 40.0)
        self.assertEqual(len(wires), 2)                                   # pierścień (obrys + otwór) i wyspa w otworze
        faces = [kernel.profile_faces(w) if isinstance(w, cq.Compound) else [cq.Face.makeFromWires(w)] for w in wires]
        self.assertAlmostEqual(sum(f.Area() for fs in faces for f in fs), 1600 - 400 + 100, 3)

    def test_no_face_means_no_fit(self):
        self.assertIsNone(ImageTools._image_fit_to_face(dict(info=dict(w=1, h=1)), kernel.face_frame((0, 0, 0), (0, 0, 1)), None))


if __name__ == '__main__':
    unittest.main()


class CutDirectionTests(unittest.TestCase):
    def test_cut_goes_towards_the_solid_when_first_direction_misses(self):
        from rccad import history as hist
        from rccad.history import Body
        box = Body('b', cq.Workplane('XY').box(80, 60, 10).translate((0, 0, 5)).val(), 'solid')
        frame = kernel.face_frame((0, 0, -20), (0, 0, 1))                       # szkic pod bryłą, wycięcie „w dół" mija bryłę
        wire = kernel.polyline(frame, [(-10, -10), (10, -10), (10, 10), (-10, 10)], closed=True)
        sketch = Body('s', wire, 'sketch', frame)
        bodies = hist.prepared_many([box, sketch])
        out = hist.run_extrude(bodies, dict(mode='cut', dir='one', d1=-500, d2=0, profiles=[dict(k='sketch', id='s')] if False else [dict(k='sketch', id=sketch.id)]))
        solid = [b for b in out if b.kind == 'solid']
        self.assertAlmostEqual(sum(b.shape.Volume() for b in solid), 48000 - 400 * 10, 2)


class ClockwiseProfileTests(unittest.TestCase):
    def test_clockwise_profile_extrudes_to_positive_solid(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        for pts in ([(0, 0), (10, 0), (10, 10), (0, 10)], [(0, 0), (0, 10), (10, 10), (10, 0)]):      # przeciwnie / zgodnie z ruchem wskazówek
            wire = kernel.polyline(frame, pts, closed=True)
            solid = kernel.extrude(wire, frame, 5.0)
            self.assertAlmostEqual(solid.Volume(), 500.0, 3)


class JoinedSketchOffsetTests(unittest.TestCase):
    """Połączony szkic (Połącz szkice) ma jeden wspólny ofset: otwory maleją, zachodzące kształty łączą się w jeden obrys."""

    def setUp(self):
        self.frame = kernel.face_frame((0, 0, 0), (0, 0, 1))

    def _area(self, wires):
        return sum(abs(f.Area()) for f in kernel.profile_faces(kernel.compound(wires)))

    def test_square_with_hole_grows_outside_and_shrinks_hole(self):
        sq = kernel.polyline(self.frame, [(0, 0), (40, 0), (40, 40), (0, 40)], closed=True)
        ci = kernel.polyline(self.frame, [(20 + 8 * math.cos(t), 20 + 8 * math.sin(t)) for t in [i * math.pi / 24 for i in range(48)]], closed=True)
        joined = kernel.compound([sq, ci])
        out = kernel.sketch_offset(joined, self.frame, 2)
        self.assertEqual(len(out), 2)
        box = kernel.compound(out).BoundingBox()
        self.assertAlmostEqual(box.xmin, -2.0, 2)
        self.assertAlmostEqual(box.xmax, 42.0, 2)
        self.assertAlmostEqual(self._area(out), 44 * 44 - math.pi * 6 * 6, delta=3.0)
        inner = kernel.sketch_offset(joined, self.frame, -2)
        self.assertAlmostEqual(self._area(inner), 36 * 36 - math.pi * 10 * 10, delta=3.0)

    def test_overlapping_shapes_get_one_outline(self):
        c1 = cq.Wire.assembleEdges([cq.Edge.makeCircle(10, cq.Vector(0, 0, 0))])
        c2 = cq.Wire.assembleEdges([cq.Edge.makeCircle(10, cq.Vector(12, 0, 0))])
        out = kernel.sketch_offset(kernel.compound([c1, c2]), self.frame, 2)
        self.assertEqual(len(out), 1)
        box = out[0].BoundingBox()
        self.assertAlmostEqual(box.xmin, -12.0, 2)
        self.assertAlmostEqual(box.xmax, 24.0, 2)

    def test_moved_shapes_offset_stays_on_the_shapes(self):
        c1 = cq.Wire.assembleEdges([cq.Edge.makeCircle(10, cq.Vector(0, 0, 0))]).moved(cq.Location(cq.Vector(30, 5, 0)))
        c2 = cq.Wire.assembleEdges([cq.Edge.makeCircle(10, cq.Vector(12, 0, 0))]).moved(cq.Location(cq.Vector(30, 5, 0)))
        out = kernel.sketch_offset(kernel.compound([c1, c2]), self.frame, 2)
        box = kernel.compound(out).BoundingBox()
        self.assertAlmostEqual(box.xmin, 18.0, 2)
        self.assertAlmostEqual(box.xmax, 54.0, 2)
        self.assertAlmostEqual(box.ymin, -7.0, 2)

    def test_joined_text_offsets_letters_with_counters(self):
        wires = cq.Workplane('XY').text('Ab', 20, 0.1).faces('>Z').wires().vals()
        out = kernel.sketch_offset(kernel.compound(wires), self.frame, .5)
        self.assertEqual(len(out), len(wires))
        a, b = kernel.compound(wires).BoundingBox(), kernel.compound(out).BoundingBox()
        self.assertTrue(.45 < a.xmin - b.xmin < 1.2)          # ostre narożniki liter (A) wychodzą nieco dalej niż 0,5
        self.assertTrue(.45 < b.xmax - a.xmax < 1.2)


class HeavyContourToolTests(unittest.TestCase):
    def test_traced_spline_is_sampled_for_boolean_tools(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        pts = [(10 * math.cos(t) + .05 * math.cos(37 * t), 10 * math.sin(t)) for t in [-i * 2 * math.pi / 361 for i in range(361)]]
        wire = kernel.spline_loop(frame, pts)
        face = kernel.sample_face(cq.Face.makeFromWires(wire))
        self.assertTrue(all(e.geomType() == 'LINE' for e in face.outerWire().Edges()))
        tool = kernel.extrude_face(face, (0, 0, 1), 3.0)
        self.assertAlmostEqual(tool.Volume(), math.pi * 100 * 3, delta=3.0)         # całkowanie dokładne (splajn dawał kilka % błędu)


class LocatedCircleOffsetTests(unittest.TestCase):
    def test_joined_circles_on_moved_plane_offset_surrounds_them(self):
        for frame in (kernel.face_frame((70, 0, 2), (0, 0, 1)), kernel.face_frame((10, 20, 30), (1, 2, 3)), 'XZ'):
            c1 = kernel.sketch('circle', frame, 12, x=3, y=4)
            c2 = kernel.sketch('circle', frame, 12, x=9, y=4)                    # średnica 12 przy rozstawie 6 - okręgi zachodzą na siebie
            joined = kernel.sketch_join([c1, c2])
            out = kernel.sketch_offset(joined, frame, 2)
            self.assertEqual(len(out), 1)                                         # jeden ofset całości
            a, b = joined.BoundingBox(), out[0].BoundingBox()
            for lo, hi, lo2, hi2 in ((a.xmin, a.xmax, b.xmin, b.xmax), (a.ymin, a.ymax, b.ymin, b.ymax), (a.zmin, a.zmax, b.zmin, b.zmax)):
                if hi - lo > 1e-6:
                    self.assertGreater(lo - lo2, 1.0)
                    self.assertGreater(hi2 - hi, 1.0)                              # ofset otacza kształt, nie leży obok


class JoinedTextEnvelopeTests(unittest.TestCase):
    def test_letters_offset_far_enough_give_one_outline(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        shapes = []
        for i in range(3):          # trzy „litery O”: prostokąt z otworem, odstęp 2 mm
            x = i * 12.0
            shapes.append(kernel.polyline(frame, [(x, 0), (x + 10, 0), (x + 10, 15), (x, 15)], closed=True))
            shapes.append(kernel.polyline(frame, [(x + 3, 4), (x + 7, 4), (x + 7, 11), (x + 3, 11)], closed=True))
        joined = kernel.compound(shapes)
        out = kernel.sketch_offset(joined, frame, 3)
        width = joined.BoundingBox().xlen
        self.assertEqual(len([w for w in out if w.IsClosed() and w.BoundingBox().xlen > .8 * width]), 1)       # jeden wspólny obrys całego napisu
        self.assertEqual(len(out), 1)                                                                         # otwory 4 mm zarastają po ofsecie 3 mm z każdej strony
        a, b = joined.BoundingBox(), kernel.compound(out).BoundingBox()
        self.assertAlmostEqual(a.xmin - b.xmin, 3.0, 2)

    def test_fallback_to_wire_offset_still_merges_overlapping_results(self):
        from unittest.mock import patch
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        c1 = cq.Wire.assembleEdges([cq.Edge.makeCircle(10, cq.Vector(0, 0, 0))])
        c2 = cq.Wire.assembleEdges([cq.Edge.makeCircle(10, cq.Vector(12, 0, 0))])
        with patch.object(kernel, '_region_offset', side_effect=kernel.CadError('x')):
            out = kernel.sketch_offset(kernel.compound([c1, c2]), frame, 2)
        self.assertEqual(len(out), 1)


class SimplifiedToolTests(unittest.TestCase):
    def test_dense_polyline_is_simplified_for_cutting(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        pts = [(10 * math.cos(t), 10 * math.sin(t)) for t in [i * 2 * math.pi / 800 for i in range(800)]]
        wire = kernel.polyline(frame, pts, closed=True)
        small = kernel.sample_wire(wire)
        self.assertLess(len(small.Edges()), 200)                               # 800 odcinków -> kilkadziesiąt
        face = kernel.extrude_face(cq.Face.makeFromWires(small), (0, 0, 1), 2.0)
        self.assertAlmostEqual(face.Volume(), math.pi * 100 * 2, delta=1.5)    # kształt zachowany w tolerancji 0,02 mm


class DanglingEdgeRegionTests(unittest.TestCase):
    def test_edge_ending_inside_a_region_does_not_break_the_face(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        square = kernel.polyline(frame, [(0, 0), (30, 0), (30, 30), (0, 30)], closed=True)
        stub = kernel.polyline(frame, [(10, 10), (20, 15)], closed=False)          # resztka po przycięciu: koniec w środku obszaru
        faces = kernel.regions(frame, list(square.Edges()) + list(stub.Edges()), [square])
        self.assertEqual(len(faces), 1)
        self.assertTrue(all(w.IsClosed() for f in faces for w in f.innerWires()))
        self.assertAlmostEqual(faces[0].Area(), 900.0, 3)
        solid = kernel.extrude_face(faces[0], (0, 0, 1), 2.0)
        self.assertAlmostEqual(solid.Volume(), 1800.0, 2)


def _spline_letter(frame, x, hole=True):
    """„Litera” o krzywych B-spline (jak kontur z czcionki): owal z owalnym otworem."""
    def ring(cx, cy, rx, ry, n=14):
        pts = [cq.Vector(cx + rx * math.cos(2 * math.pi * i / n) * (1 + .08 * math.sin(3 * i)), cy + ry * math.sin(2 * math.pi * i / n), 0) for i in range(n)]
        return cq.Wire.assembleEdges([cq.Edge.makeSpline(pts, periodic=True)])
    out = [ring(x, 0, 5, 8)]
    if hole:
        out.append(ring(x, 0, 2, 4, 10))
    return out


class SplineLetterOffsetTests(unittest.TestCase):
    """Ofset napisu z krzywych (litery): OCCT zwracał dla nich puste wyniki albo nieważne obrysy, a litery po ofsecie nie łączyły się w jeden obrys."""

    def _check(self, out, source, d):
        self.assertTrue(out)
        self.assertTrue(all(w.IsClosed() for w in out))
        src = np.vstack([kernel._wire_points(w) for w in source])
        for w in out:
            pts = kernel._wire_points(w)
            near = min(float(np.linalg.norm(pts[i:i + 200, None, :] - src[None, :, :], axis=2).min()) for i in range(0, len(pts), 200))
            self.assertGreater(near, abs(d) * .95 - .05)          # żaden punkt obrysu nie wchodzi w kształt

    def test_letters_offset_small_and_large(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        wires = [w for x in (0, 13, 26, 39) for w in _spline_letter(frame, x)]
        joined = kernel.sketch_join([cq.Compound.makeCompound([w]) for w in wires])
        for d in (.5, 2.0, 6.0):
            out = kernel.sketch_offset(joined, frame, d)
            self._check(out, wires, d)
            if d >= 2.0:          # litery z odstępem 3 mm zlewają się w jeden obrys
                width = joined.BoundingBox().xlen
                self.assertEqual(len([w for w in out if w.BoundingBox().xlen > .9 * width]), 1)
            if d >= 6.0:          # otwory 4 mm szerokości zanikają
                self.assertEqual(len(out), 1)

    def test_negative_offset_shrinks_letters_and_grows_holes(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        wires = [w for x in (0, 13) for w in _spline_letter(frame, x)]
        joined = kernel.sketch_join([cq.Compound.makeCompound([w]) for w in wires])
        out = kernel.sketch_offset(joined, frame, -.5)
        self._check(out, wires, -.5)
        self.assertEqual(len(out), 4)

    def test_narrow_slit_closing_gives_valid_outline(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        # szczelina 1,2 mm w kształcie litery: po ofsecie 2 mm zamyka się (OCCT daje z niej nieważny obrys)
        pts = [(0, 0), (10, 0), (10, 8), (6.6, 8), (6.6, 3), (5.4, 3), (5.4, 8), (0, 8)]
        shape = kernel.polyline(frame, pts, closed=True)
        out = kernel.sketch_offset(shape, frame, 2.0)
        self.assertEqual(len(out), 1)
        face = cq.Face.makeFromWires(out[0])
        self.assertTrue(face.isValid())
        self.assertAlmostEqual(face.Area(), 14 * 12, 1)          # szczelina znika: prostokąt 10x8 odsunięty o 2 mm

    def test_real_text_in_several_fonts(self):
        frame = kernel.face_frame((0, 0, 0), (0, 0, 1))
        for font in ('Arial', 'DejaVu Sans', 'Times New Roman', 'Courier New'):
            try:
                wires = kernel.text_shape(frame, 'Radek', 0, 0, size=20, font=font)
            except Exception:
                continue
            joined = kernel.sketch_join([cq.Compound.makeCompound([w]) for w in wires])
            for d in (.5, 2.0, 5.0):
                out = kernel.sketch_offset(joined, frame, d)
                self.assertTrue(out and all(w.IsClosed() for w in out), f'{font} {d}')
                if d >= 2.0:
                    width = joined.BoundingBox().xlen
                    self.assertEqual(len([w for w in out if w.BoundingBox().xlen > .9 * width]), 1, f'{font} {d}')
