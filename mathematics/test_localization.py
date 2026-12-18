"""Localization equality must account for annihilation by inverted powers."""

import unittest
from math import gcd

from mathematics.canonical_maps import Conversion
from mathematics.ring import Frac, LocalizationElement, ZZ, ZZn
from mathematics.ring_maps import inverse


class LocalizationTests(unittest.TestCase):
    def test_user_example_and_parent_context(self):
        lo = LocalizationElement(ZZn(6), 3)
        el = Frac[int](2, 1, lo)
        self.assertEqual(el, lo.zero)
        self.assertEqual(lo.zero, el)
        self.assertEqual(hash(el), hash(lo.zero))
        self.assertEqual(len({el, lo.zero}), 1)
        self.assertEqual(str(el), "0")
        self.assertEqual(el.typst_str, "0")
        self.assertNotEqual(el, Frac(2, 1, ZZn(6)))
        self.assertNotEqual(el, LocalizationElement(ZZn(6), 1).element(2))
        self.assertNotEqual(lo.one, lo.zero)

    def test_finite_localizations_against_reduced_modulus(self):
        # Z/n[1/s] is Z/m where m is the largest divisor of n coprime to s.
        for n in range(2, 13):
            for s in range(n):
                lo = LocalizationElement(ZZn(n), s)
                modulus = n
                while (factor := gcd(modulus, s)) != 1:
                    modulus //= factor
                for a in range(n):
                    for b in range(n):
                        self.assertEqual(lo.element(a) == lo.element(b),
                                         (a-b) % modulus == 0, (n, s, a, b))

    def test_arithmetic_and_conversions_keep_localization(self):
        lo = LocalizationElement(ZZn(6), 3)
        mapping = Conversion.try_get(lo.ring, lo)
        assert mapping is not None
        self.assertEqual(mapping(2), lo.zero)
        one = lo.element(1, 3)
        self.assertEqual(one, lo.one)
        for result in (one + one, one * lo.element(2), -lo.element(2),
                       one + 1, one - one):
            self.assertEqual(result, lo.zero)
            self.assertIs(result.localization, lo)
        self.assertEqual(one.inv, lo.one)
        self.assertEqual(inverse(one, lo), lo.one)
        with self.assertRaises(ValueError):
            inverse(lo.element(2), lo)
        with self.assertRaises(ValueError):
            lo.element(1, 2)

    def test_nilpotent_localization_is_zero_ring(self):
        lo = LocalizationElement(ZZn(4), 2)
        self.assertEqual(lo.zero, lo.one)
        self.assertEqual(lo.element(3, 0), lo.zero)
        self.assertEqual(lo.element(1, 2) * lo.element(1, 2), lo.zero)
        self.assertEqual(lo.zero.inv, lo.one)

    def test_integer_localization_and_denominator_validation(self):
        lo = LocalizationElement(ZZ(), 6)
        self.assertEqual(lo.element(1, 2), lo.element(3, 6))
        self.assertEqual(lo.element(1, -2), -lo.element(1, 2))
        self.assertTrue(lo.is_invertible(lo.element(2)))
        self.assertFalse(lo.is_invertible(lo.zero))
        self.assertNotEqual(lo.element(2), lo.zero)
        for num, den in ((0, 5), (1, 5), (1, 0)):
            with self.assertRaises(ValueError):
                lo.element(num, den)
        with self.assertRaises(ZeroDivisionError):
            _ = lo.zero.inv


if __name__ == "__main__":
    unittest.main()
