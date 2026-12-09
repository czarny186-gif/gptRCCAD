"""Obrys konturów z obrazu: mało punktów kontrolnych (jak ręcznie rysowana krzywa), ale wierny kształt i bez samoprzecięć."""
import io
import unittest

import numpy as np
from PIL import Image, ImageDraw

from rccad import imagebg, kernel


def _image(size=600):
    img = Image.new('L', (size, size), 255)
    d = ImageDraw.Draw(img)
    d.ellipse([80, 80, 400, 340], fill=0)
    d.ellipse([200, 160, 300, 260], fill=255)                 # otwór
    d.rectangle([420, 100, 540, 500], fill=0)
    d.polygon([(60, 420), (300, 560), (120, 580)], fill=0)
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    return imagebg.put(buf.getvalue())


class SimpleTraceTests(unittest.TestCase):
    def test_few_anchor_points_and_valid_closed_curves(self):
        sha = _image()
        soft = imagebg.trace(sha, None, True, 1.2, 12.0, .7)
        old = [imagebg.resample_loop(l, 3.0) for l in soft]
        self.assertTrue(sum(len(l) for l in soft) <= sum(len(l) for l in old))
        for loop in soft:
            self.assertLessEqual(len(loop), 700)
        wires = imagebg.contour_wires('XY', soft, (600, 600), 60.0, None, spline=True)
        self.assertEqual(len(wires), 3)
        for w in wires:
            for face in [f for g in kernel.profile_faces(w) for f in g.Faces()]:
                self.assertTrue(kernel.is_valid(kernel.extrude_face(face, (0, 0, 1), 1.0)))

    def test_shape_area_is_kept(self):
        sha = _image()
        loops = imagebg.trace(sha, None, True, 1.2, 12.0, .7)
        total = 0.0
        for l in loops:
            pts = imagebg._sample_curve(l)
            x, y = pts[:, 0], pts[:, 1]
            total += .5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))        # pole z znakiem: otwór odejmuje się sam
        expected = 3.14159 * 160 * 130 - 3.14159 * 50 * 50 + 120 * 400 + .5 * abs((300 - 60) * (580 - 420) - (120 - 60) * (560 - 420))
        self.assertLess(abs(abs(total) - expected) / expected, .06)


if __name__ == '__main__':
    unittest.main()
