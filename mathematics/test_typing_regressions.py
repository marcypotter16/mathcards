"""Behavioral regressions exposed by the type-checking fixes."""

import unittest

from mathematics.poly import Polynomial
from mathematics.canonical_maps import Conversion
from mathematics.ring import QQ, ZZ, Frac, LocalizationElement, PolyRing, PolyRingQuot, PrincipalPolyIdeal, ZZn


class MathematicsRegressionTests(unittest.TestCase):
    def test_composed_maps_into_nested_ring_constructions(self):
        base = ZZn(6)
        localized = LocalizationElement(base, 5)
        polynomial_ring = PolyRing(localized)
        mapping = Conversion.try_get(ZZ(), polynomial_ring)
        assert mapping is not None
        for value in (12, 13, -1):
            converted = mapping(value)
            self.assertEqual(converted, Polynomial({0: localized.element(value % 6)}, localized))
        self.assertEqual(mapping.source, ZZ())
        self.assertEqual(mapping.target, polynomial_ring)

    def test_composition_preserves_partial_conversion_rejection(self):
        localized = LocalizationElement(ZZ(), 2)
        target = PolyRing(localized)
        mapping = Conversion.try_get(QQ(), target)
        assert mapping is not None
        self.assertEqual(mapping(Frac(3, 8)), Polynomial({0: localized.element(3, 8)}, localized))
        with self.assertRaises(ValueError):
            mapping(Frac(1, 3))
        self.assertIsNone(Conversion.try_get(QQ(), LocalizationElement(ZZn(6), 5)))

    def test_rationals_reuse_singleton(self):
        self.assertIs(QQ(), QQ())

    def test_gcd_includes_every_polynomial(self):
        ring = ZZ()
        common = Polynomial({1: 1, 0: -1}, ring)
        factors = [Polynomial({1: 1, 0: value}, ring) for value in (1, 2, 3)]
        self.assertEqual(Polynomial.gcd(*(common * factor for factor in factors)), common)

    def test_quotient_inverse_returns_game_polynomial(self):
        ring = ZZn(5)
        modulus = Polynomial({2: 1, 0: 2}, ring)
        quotient = PolyRingQuot(ring, PrincipalPolyIdeal(modulus, ring))
        value = Polynomial({1: 1}, ring)
        inverse = quotient.mult_inv(value)
        assert inverse is not None
        self.assertIsInstance(inverse, Polynomial)
        self.assertEqual((value * inverse).reduce_mod(modulus), quotient.one)

    def test_rational_quotient_inverse_preserves_fractional_coefficients(self):
        ring = QQ()
        modulus = Polynomial({2: 1, 0: 1}, ring)
        quotient = PolyRingQuot(ring, PrincipalPolyIdeal(modulus, ring))
        inverse = quotient.mult_inv(Polynomial({0: 2}, ring))
        assert inverse is not None
        self.assertEqual(inverse.coefficients, {0: Frac(1, 2)})


if __name__ == "__main__":
    unittest.main()
