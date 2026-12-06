"""Obraz-podkład: kliknięcie ściany bryły dopasowuje rozmiar obrazu do ściany i ustawia go na jej środku."""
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
