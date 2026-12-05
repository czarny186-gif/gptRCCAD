"""Układy przekładni (rccad.gears.systems): składanie, brak przenikania części, przełożenia."""
import math
import unittest

from rccad.gears import GearError, systems as S


def overlap(a, b):
    try:
        return a.intersect(b).Volume()
    except Exception:          # puste przecięcie: Bnd_Box is void
        return 0.0


class ParamTests(unittest.TestCase):
    def test_assembly_condition_reports_possible_counts(self):
        errors = S.check_params(S.SystemParams(kind='planetary', z_sun=20, z_planet=16, planets=5))
        self.assertTrue(errors and 'Warunek składania' in errors[0])
        self.assertIn('3', errors[0].split('możliwe:')[1])

    def test_roundtrip_dict(self):
        p = S.SystemParams(kind='worm', starts=2, wheel_teeth=31)
        self.assertEqual(S.SystemParams.from_dict(p.to_dict()), p)

    def test_bad_values(self):
        self.assertTrue(S.check_params(S.SystemParams(kind='worm', wheel_teeth=10)))
        self.assertTrue(S.check_params(S.SystemParams(kind='bevel', teeth1=5)))
        with self.assertRaises(GearError):
            S.build(S.SystemParams(kind='planetary', planets=5))


class BuildTests(unittest.TestCase):
    def test_planetary_no_overlap_and_ratios(self):
        r = S.build(S.SystemParams(kind='planetary'))
        names = [p.name for p in r.parts]
        self.assertEqual(names[:2], ['Słońce', 'Koło koronowe'])
        self.assertEqual(sum(n.startswith('Satelita') for n in names), 3)
        self.assertAlmostEqual(r.info['ratio_ring_fixed'], 1 + 52 / 20)
        gears = [p for p in r.parts if p.name in ('Słońce', 'Koło koronowe') or p.name.startswith('Satelita')]
        for i, a in enumerate(gears):
            for b in gears[i + 1:]:
                self.assertLess(overlap(a.shape, b.shape), 1e-3, (a.name, b.name))
        self.assertTrue(all(p.shape.isValid() for p in r.parts))

    def test_rack_pinion(self):
        for helix in (0.0, 15.0):
            r = S.build(S.SystemParams(kind='rack', helix=helix))
            rack, pinion = [p.shape for p in r.parts]
            self.assertLess(overlap(rack, pinion), 1e-3)
            self.assertLess(rack.distance(pinion), 0.5)             # koło dotyka zębatki, nie wisi w powietrzu

    def test_herringbone_and_bevel(self):
        r = S.build(S.SystemParams(kind='herringbone', teeth1=16, teeth2=24, width=16))
        self.assertLess(overlap(r.parts[0].shape, r.parts[1].shape), 1e-3)
        r = S.build(S.SystemParams(kind='bevel'))
        a, b = r.parts[0].shape, r.parts[1].shape
        self.assertLess(overlap(a, b), 1e-3)
        self.assertLess(a.distance(b), 0.5)
        self.assertAlmostEqual(r.info['delta1'] + r.info['delta2'], 90.0, places=6)

    def test_worm_hobbed_wheel(self):
        r = S.build(S.SystemParams(kind='worm', wheel_teeth=24))
        worm, wheel = r.parts[0].shape, r.parts[1].shape
        self.assertLess(overlap(worm, wheel), 1e-3)
        self.assertLess(worm.distance(wheel), 0.5)
        self.assertAlmostEqual(r.info['ratio'], 24)
        self.assertLess(r.info['hob_removed'], 30)                  # faza trafiona: przycięcie to tylko resztki


if __name__ == '__main__':
    unittest.main()
