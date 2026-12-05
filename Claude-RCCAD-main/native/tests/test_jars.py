"""Pojemniki z gwintem (rccad.jars): wszystkie rodzaje gwintu, obie role nakrętki, kierunki, gwint wielokrotny, tekstura."""
import unittest

from rccad import jars


class JarTests(unittest.TestCase):
    def closed(self, **kw):
        parts = jars.build_parts(dict(layout='assembled', **kw))
        a, b = parts[0]['shape'], parts[1]['shape']
        self.assertTrue(a.isValid() and b.isValid())
        return a, b

    def test_every_profile_and_nut_side_closes_without_overlap(self):
        for nut in ('lid', 'base'):
            for prof, _label in ((k, v) for v, k in jars.PROFILES):
                with self.subTest(nut=nut, profile=prof):
                    a, b = self.closed(nut_on=nut, profile=prof)
                    self.assertAlmostEqual(a.intersect(b).Volume(), 0.0, 3)

    def test_left_hand_multi_start_and_small_diameter(self):
        for kw in (dict(hand='left'), dict(starts=3, pitch=6, thread_h=16, diameter=70, profile='Tr', nut_on='base', hand='left'),
                   dict(diameter=25, wall_lid=2, wall_base=3, pitch=2, thread_h=8)):
            with self.subTest(**kw):
                a, b = self.closed(**kw)
                self.assertAlmostEqual(a.intersect(b).Volume(), 0.0, 3)

    def test_clearance_and_wall_floor_changes_volume(self):
        thin = self.closed(wall_base=2.4, floor_base=1.0)
        thick = self.closed(wall_base=4.0, floor_base=3.0)
        self.assertLess(thin[0].Volume(), thick[0].Volume())

    def test_layout_apart_puts_lid_beside_base_and_exploded_above(self):
        base, lid = [p['shape'] for p in jars.build_parts(dict(layout='apart'))]
        self.assertGreater(lid.BoundingBox().xmin, base.BoundingBox().xmax)
        base, lid = [p['shape'] for p in jars.build_parts(dict(layout='exploded', gap=12))]
        closed_base, closed_lid = [p['shape'] for p in jars.build_parts(dict(layout='assembled'))]
        self.assertAlmostEqual(lid.BoundingBox().zmin - closed_lid.BoundingBox().zmin, 12.0, 3)

    def test_errors_for_impossible_dimensions(self):
        self.assertTrue(jars.check(jars.merged(dict(diameter=10, wall_lid=4))))
        self.assertTrue(jars.check(jars.merged(dict(thread_h=2, pitch=3))))
        self.assertTrue(jars.check(jars.merged(dict(lid_h=8))))
        self.assertFalse(jars.check(jars.merged({})))

    def test_texture_cuts_outer_surface(self):
        plain = jars.build_parts(dict(layout='apart', diameter=40, base_h=25, lid_h=16, thread_h=8))
        rough = jars.build_parts(dict(layout='apart', diameter=40, base_h=25, lid_h=16, thread_h=8, texture='knurl_straight', tex_size=4, tex_on='lid'))
        self.assertAlmostEqual(plain[0]['shape'].Volume(), rough[0]['shape'].Volume(), 3)   # tylko wieczko dostaje teksturę
        self.assertLess(rough[1]['shape'].Volume(), plain[1]['shape'].Volume() - 1.0)
        self.assertTrue(rough[1]['shape'].isValid())


if __name__ == '__main__':
    unittest.main()
