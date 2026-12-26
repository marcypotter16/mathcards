import unittest
from copy import deepcopy

from mathematics.base import PrincipalIdeal
from mathematics.products import ProductQuotient, ProductRing, ZeroRing
from mathematics.ring import IntegerIdeal, LocalizationElement, RingQuot, ZZ, ZZn
from mathematics.simplification import RingIsomorphismRegistry
from mathcards.headless.actions import ApplyIsomorphismAction, PlayProductAction, PlayQuotientAction, PlayMathCardAction
from mathcards.headless.card import RingElementCard
from mathcards.headless.test_headless import element, give, new_state


def recognized(source, rule):
    return next(option for option in RingIsomorphismRegistry.recognize(source)
                if option.choice.rule == rule)


class ProductTests(unittest.TestCase):
    def test_product_quotient_drops_a_relation_already_zero_in_one_factor(self):
        for residue in (ZZn(3), RingQuot(ZZ(), IntegerIdeal({3}, ZZ()))):
            base = ProductRing(ZZ(), residue)
            self.assertEqual(base.typst_str, "ZZ times frac(ZZ, (3))")
            gs = new_state(base)
            card_id = element(gs, (47, 2), slot=0)
            spell = give(gs, "quotient by", "spells")
            PlayQuotientAction("p1", spell, (30,)).apply(gs)
            option = recognized(gs.active_ring, "product-quotient")
            self.assertEqual(option.choice.target.typst_str, "frac(ZZ, (30)) times frac(ZZ, (3))")
            split, vanish = option.proof.steps
            nested = "frac(lr((frac(ZZ, (3)))), (30))"
            self.assertIn(nested, split.statement)
            self.assertEqual(vanish.statement, f"{nested} tilde.eq frac(ZZ, (3))")
            self.assertIn("30 is zero modulo 3", vanish.reason)
            self.assertEqual(option.proof.element_map, "[(a,b)] |-> ([a], b)")
            ApplyIsomorphismAction("p1", option.choice).apply(gs)
            card = gs.all_cards[card_id]
            assert isinstance(card, RingElementCard)
            self.assertEqual(card.current_value, (17, 2))
            self.assertEqual(option.backward(card.current_value), (17, 2))

    def test_product_parentheses_preserve_binary_association(self):
        z = ZZ()
        left = ProductRing(ProductRing(z, z), z)
        right = ProductRing(z, ProductRing(z, z))
        self.assertNotEqual(left, right)
        self.assertEqual(left.typst_str, "lr((ZZ times ZZ)) times ZZ")
        self.assertEqual(right.typst_str, "ZZ times lr((ZZ times ZZ))")

    def test_existing_product_can_remove_a_zero_ideal_in_its_factor(self):
        base = LocalizationElement(ZZn(12), 2)
        factor = RingQuot(base, PrincipalIdeal(base.element(30), base))
        pair = ProductRing(factor, ZZn(5))
        option = recognized(pair, "product-zero-ideal")
        self.assertEqual(option.choice.target, ProductRing(base, ZZn(5)))
        self.assertEqual(option.forward((2, 4)), (base.element(2), 4))
        self.assertEqual(option.backward(option.forward((2, 4))), (2, 4))

    def assert_maps(self, source, rule, values):
        option = recognized(source, rule)
        target = option.choice.target
        self.assertEqual(option.forward(source.one), target.one)
        for a in values:
            self.assertEqual(option.backward(option.forward(a)), a)
            for b in values:
                fa, fb = option.forward(a), option.forward(b)
                self.assertEqual(option.forward(source.add(a, b)), target.add(fa, fb))
                self.assertEqual(option.forward(source.multiply(a, b)), target.multiply(fa, fb))
        return option

    def test_symmetry_associativity_and_zero_factor(self):
        pair = ProductRing(ZZn(2), ZZn(3))
        self.assert_maps(pair, "product-symmetry", pair.iter_elements())
        triple = ProductRing(pair, ZZn(2))
        option = self.assert_maps(triple, "product-associativity", triple.iter_elements())
        self.assertEqual(option.forward(((1, 2), 0)), (1, (2, 0)))
        for ring in (ProductRing(ZeroRing(), ZZn(3)), ProductRing(ZZn(3), ZeroRing())):
            self.assert_maps(ring, "product-zero-factor", ring.iter_elements())

    def test_crt_combines_coprime_moduli_only(self):
        source = ProductRing(ZZn(3), ZZn(4))
        option = self.assert_maps(source, "product-crt", source.iter_elements())
        self.assertEqual(option.choice.target, ZZn(12))
        self.assertEqual(option.forward((2, 1)), 5)
        split = recognized(ZZn(12), "crt-residues")
        self.assertEqual(split.proof.element_map, "[x]_(12) |-> (x mod 3, x mod 4)")
        for value in range(12):
            self.assertEqual(option.forward(option.backward(value)), value)
            self.assertEqual(split.forward(value), (value % 3, value % 4))
            self.assertEqual(split.backward(split.forward(value)), value)
        noncoprime = ProductRing(ZZn(4), ZZn(6))
        self.assertTrue(all(result.choice.rule != "product-crt"
                            for result in RingIsomorphismRegistry.recognize(noncoprime)))

    def test_component_quotient_spell(self):
        source = ProductRing(ZZn(12), ZZn(18))
        gs = new_state(source)
        spell = give(gs, "quotient by", "spells")
        card = element(gs, (11, 17), slot=0)
        before = deepcopy(gs)
        with self.assertRaisesRegex(ValueError, "zero ring"):
            PlayQuotientAction("p1", spell, (1,), (1,)).apply(gs)
        self.assertEqual(gs, before)
        PlayQuotientAction("p1", spell, (8,), (12,)).apply(gs)
        quotient = gs.active_ring
        assert isinstance(quotient, ProductQuotient)
        value = gs.all_cards[card]
        assert isinstance(value, RingElementCard)
        self.assertEqual(value.current_value, (3, 5))
        self.assert_maps(quotient, "product-quotient", [(a,b) for a in range(4) for b in range(6)])
        option = recognized(quotient, "product-quotient")
        ApplyIsomorphismAction("p1", option.choice).apply(gs)
        self.assertEqual(gs.boards["p1"][0].content, card)
        self.assertEqual(gs.players["p1"].n_actions_left, 2)

    def test_idempotent_decomposition(self):
        source = ZZn(12)
        option = self.assert_maps(source, "idempotent-decomposition", range(12))
        target = option.choice.target
        assert isinstance(target, ProductRing)
        for value in target.iter_elements():
            self.assertEqual(option.forward(option.backward(value)), value)
        self.assertEqual(len(target.iter_elements()), 12)

    def test_localization_distributes_and_can_kill_one_factor(self):
        source = ProductRing(ZZn(4), ZZn(6))
        localized = LocalizationElement(source, (2, 3))
        option = self.assert_maps(localized, "product-localization", [
            localized.element((a, b), (2, 3)) for a in range(4) for b in range(6)
        ])
        self.assertEqual(localized.element((1, 2)), localized.zero)
        self.assertNotEqual(localized.zero, localized.one)
        self.assertIsNotNone(localized.mult_inv(localized.element((1, 3))))
        dropped = recognized(option.choice.target, "product-zero-factor")
        self.assertEqual(dropped.forward(option.forward(localized.one)), dropped.choice.target.one)
        gs = new_state(source)
        spell = give(gs, "localize", "spells")
        card = element(gs, (2, 3), slot=0)
        PlayMathCardAction("p1", spell, [card]).apply(gs)
        self.assertEqual(gs.active_ring, localized)

    def test_product_spell_uses_available_map_or_left_inclusion(self):
        for base, expected in ((ZZ(), (4, 1)), (ZZn(5), (4, 0))):
            gs = new_state(base)
            card = element(gs, 4)
            spell = give(gs, "direct product", "spells")
            action = PlayProductAction("p1", spell, ZZn(3))
            self.assertIn(action, gs.get_legal_moves("p1"))
            action.apply(gs)
            self.assertEqual(gs.active_ring, ProductRing(base, ZZn(3)))
            self.assertEqual(gs.discard_piles["p1"], [spell])
            self.assertEqual(gs.players["p1"].n_actions_left, 2)
            result = gs.all_cards[card]
            assert isinstance(result, RingElementCard)
            self.assertEqual(result.current_value, expected)
