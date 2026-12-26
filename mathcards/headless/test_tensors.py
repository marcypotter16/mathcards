import unittest

from mathematics.ring import QQ, ZZ, Frac, LocalizationElement, ZZn
from mathematics.products import ProductQuotient, ProductRing
from mathematics.simplification import RingIsomorphismRegistry
from mathematics.tensors import TensorRing
from mathcards.headless.actions import ApplyIsomorphismAction, PlayTensorAction
from mathcards.headless.card import RingElementCard
from mathcards.headless.test_headless import element, give, new_state


class TensorTests(unittest.TestCase):
    def option(self, source, rule):
        return next(x for x in RingIsomorphismRegistry.recognize(source) if x.choice.rule == rule)

    def test_unit_proof_composes_the_product_quotient_and_projection(self):
        for modulus in (3, 5):
            quotient = ProductQuotient(ProductRing(ZZ(), QQ()), (modulus,), (modulus,))
            ring = TensorRing(quotient, ZZ())
            option = self.option(ring, "tensor-model")
            steps = option.proof.steps
            self.assertEqual(len(steps), 4)
            self.assertEqual(steps[0].statement, f"{ring.typst_str} tilde.eq {quotient.typst_str}")
            self.assertEqual(steps[1:3], self.option(quotient, "product-quotient").proof.steps)
            self.assertIn(f"frac(QQ, ({modulus})) tilde.eq 0", steps[2].statement)
            self.assertEqual(steps[3].statement.split(" tilde.eq ")[1], ZZn(modulus).typst_str)
            self.assertEqual(option.proof.element_map, f"[(a_1, a_2)] times.circle k |-> [a_1 k]_({modulus})")
            for a, b, k in ((4, Frac(1, 3), 2), (-2, Frac(5, 2), 3)):
                value = ring.pure(quotient.reduce_mod((a, b)), k)
                self.assertEqual(option.forward(value), a * k % modulus)
                self.assertEqual(option.backward(option.forward(value)), value)

    def test_unit_proof_projects_the_surviving_coordinate_in_either_position(self):
        quotient = ProductQuotient(ProductRing(QQ(), ZZ()), (2,), (7,))
        ring = TensorRing(ZZ(), quotient)
        option = self.option(ring, "tensor-model")
        self.assertEqual(len(option.proof.steps), 4)
        self.assertEqual(option.proof.element_map, "k times.circle [(b_1, b_2)] |-> [k b_2]_(7)")
        self.assertEqual(option.forward(ring.pure(3, quotient.reduce_mod((Frac(8, 3), 4)))), 5)

    def test_unit_relations_and_localization(self):
        for a, b, target in (
            (ZZ(), ZZn(8), ZZn(8)),
            (ZZn(12), ZZn(18), ZZn(6)),
            (LocalizationElement(ZZ(), 2), ZZn(12), ZZn(3)),
        ):
            ring = TensorRing(a, b)
            self.assertEqual(self.option(ring, "tensor-model").choice.target, target)
            self.assertEqual(ring.pure(a.one, b.one), ring.one)
        localized = TensorRing(LocalizationElement(ZZ(), 2), ZZn(12))
        for rule in ("tensor-localization-base-change", "tensor-quotient-base-change"):
            option = self.option(localized, rule)
            for value in (0, 1, 2):
                self.assertEqual(option.backward(option.forward(value)), value)
        ring = TensorRing(ZZn(12), ZZn(18))
        self.assertEqual(ring.pure(7, 5), 5)

    def test_rationalization_kills_torsion(self):
        source = ProductRing(ZZn(7), ProductRing(ZZ(), ZZ()))
        ring = TensorRing(source, QQ())
        self.assertEqual(ring.model, ProductRing(QQ(), QQ()))
        self.assertEqual(ring.pure((2, (3, 5)), Frac(1, 2)), (Frac(3, 2), Frac(5, 2)))
        for left, right in ((ZZn(3), ZZn(5)), (ZZn(7), QQ())):
            with self.assertRaisesRegex(ValueError, "zero ring"):
                TensorRing(left, right)

    def test_symmetry_and_associativity_with_products(self):
        a = ProductRing(ZZn(2), ZZn(3))
        b = ProductRing(ZZn(6), ZZn(3))
        inner = TensorRing(a, b)
        source = TensorRing(inner, ZZn(3))
        for rule in ("tensor-symmetry", "tensor-associativity"):
            option = self.option(source, rule)
            x = source.pure(inner.pure((1, 2), (5, 2)), 2)
            self.assertEqual(option.backward(option.forward(x)), x)
            self.assertEqual(option.forward(source.multiply(x, x)), option.choice.target.multiply(option.forward(x), option.forward(x)))

    def test_tensor_spell_and_model_application(self):
        gs = new_state(ZZn(12))
        card = element(gs, 11)
        spell = give(gs, "tensor product", "spells")
        self.assertFalse(PlayTensorAction("p1", spell, ZZn(5)).can_apply(gs)[0])
        PlayTensorAction("p1", spell, ZZn(18)).apply(gs)
        tensor_card = gs.all_cards[card]
        assert isinstance(tensor_card, RingElementCard)
        self.assertEqual(tensor_card.current_value, 5)
        self.assertEqual(tensor_card.displayed_expression, "11 times.circle 1")
        opt = self.option(gs.active_ring, "tensor-model")
        ApplyIsomorphismAction("p1", opt.choice).apply(gs)
        result = gs.all_cards[card]
        assert isinstance(result, RingElementCard)
        self.assertEqual((result.ring, result.current_value), (ZZn(6), 5))
        self.assertIsNone(result.displayed_expression)
