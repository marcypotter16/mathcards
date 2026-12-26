import unittest
from copy import deepcopy
from dataclasses import replace
from typing import Any

from mathematics.base import PrincipalIdeal
from mathematics.ring import IntegerIdeal, LocalizationElement, RingQuot, ZZ, ZZn
from mathematics.ring_maps import suggested_map
from mathematics.simplification import RingIsomorphismRegistry as Registry
from mathcards.headless.actions import (
    ApplyIsomorphismAction, CardRingConverted, CashInZeroAction, PlayOpCardAction,
    PlayQuotientAction, PlayMathCardAction,
)
from mathcards.headless.card import RingElementCard
from mathcards.headless.db import is_nonunit
from mathcards.headless.test_headless import element, give, new_state


def quotient(base, *generators):
    return RingQuot(base, IntegerIdeal(set(generators), base))


def ring_card(gs, cid) -> RingElementCard:
    card = gs.all_cards[cid]
    assert isinstance(card, RingElementCard)
    return card


class IsomorphismTests(unittest.TestCase):
    def test_plain_modulus_has_no_alternative_representation(self):
        for ring in (ZZn(5), quotient(ZZ(), 5), RingQuot(ZZ(), PrincipalIdeal(5, ZZ()))):
            with self.subTest(ring=ring):
                self.assertEqual(Registry.recognize(ring), ())

    def assert_isomorphism(self, source, target, representatives):
        match = next(option for option in Registry.recognize(source) if option.choice.target == target)
        forward, backward = match.forward, match.backward
        self.assertNotEqual(source, target)
        self.assertEqual(forward(source.zero), target.zero)
        self.assertEqual(forward(source.one), target.one)
        for residue in range(target.n):
            self.assertEqual(forward(backward(residue)), residue)
        for a in representatives:
            self.assertEqual(backward(forward(a)), a)
            self.assertEqual(source.is_invertible(a), target.is_invertible(forward(a)))
            for b in representatives:
                self.assertEqual(forward(source.add(a, b)), target.add(forward(a), forward(b)))
                self.assertEqual(forward(source.multiply(a, b)), target.multiply(forward(a), forward(b)))

    def test_integer_and_nested_quotient_models(self):
        for source, modulus in (
            (RingQuot(ZZ(), PrincipalIdeal(-6, ZZ())), 6),
            (quotient(ZZ(), 12, 18, 30), 6),
            (quotient(ZZn(12), 8), 4),
            (quotient(ZZn(30), 12, 18), 6),
            (quotient(quotient(ZZ(), 24), 6), 6),
            (quotient(LocalizationElement(ZZ(), 2), 6), 3),
            (quotient(LocalizationElement(ZZ(), 6), 30), 5),
            (quotient(LocalizationElement(ZZ(), 2), 15), 15),
        ):
            with self.subTest(source=source):
                self.assert_isomorphism(source, ZZn(modulus), list(range(modulus)))

    def test_zero_ideal_uses_the_generator_in_the_base_ring(self):
        for base in (ZZn(3), quotient(ZZ(), 6, 9), LocalizationElement(ZZn(12), 2)):
            ring = quotient(base, -30, 60)
            option = Registry.recognize(ring)[0]
            self.assertEqual(option.choice.target, base)
            self.assertEqual(option.proof.element_map, "[a] |-> a")
            self.assertIn("30 is zero modulo 3", option.proof.steps[0].reason)
            for value in (0, 1, 2):
                self.assertEqual(option.backward(option.forward(value)), value)
        proper = Registry.recognize(quotient(ZZn(12), 30))[0]
        self.assertEqual(proper.choice.target, ZZn(6))
        self.assertNotIn("zero modulo", proper.proof.steps[0].reason)

    def test_modular_localizations_and_higher_power_annihilation(self):
        for n, inverted, modulus in ((6, 3, 2), (12, 2, 3), (60, 6, 5), (30, 7, 30)):
            source = LocalizationElement(ZZn(n), inverted)
            reps = [source.element(a, d) for a in range(n) for d in (1, inverted)]
            self.assert_isomorphism(source, ZZn(modulus), reps)
        source = LocalizationElement(ZZn(12), 2)
        self.assertNotEqual(source.ring.multiply(3, 2), 0)
        self.assertEqual(source.element(3), source.zero)
        self.assertEqual(Registry.recognize(source)[0].forward(source.element(1, 2)), 2)

    def test_one_construction_can_offer_multiple_models(self):
        base = quotient(ZZ(), 12)
        source = LocalizationElement(base, 5)
        choices = Registry.recognize(source)
        self.assertEqual([option.choice.target for option in choices], [ZZn(12), base])
        for option in choices:
            value = source.element(7, 5)
            self.assertEqual(option.backward(option.forward(value)), value)

    def test_repeated_localization_powers_and_units(self):
        inner = LocalizationElement(ZZ(), 2)
        nested = LocalizationElement(inner, inner.element(3, 2))
        integer_quotient = RingQuot(inner, PrincipalIdeal(inner.element(6, 2), inner))
        self.assert_isomorphism(integer_quotient, ZZn(3), [0, 1, 2])
        cases: tuple[tuple[Any, Any, Any], ...] = (
            (nested, LocalizationElement(ZZ(), 6), nested.element(inner.one, inner.element(3))),
            (local := LocalizationElement(ZZ(), 16), LocalizationElement(ZZ(), 2), local.element(3, 8)),
            (mixed := LocalizationElement(ZZ(), 12), LocalizationElement(ZZ(), 6), mixed.element(1, 12)),
            (unit := LocalizationElement(ZZ(), -1), ZZ(), unit.element(3, -1)),
        )
        for source, target, probe in cases:
            self.assert_infinite_round_trip(source, target, probe)
            self.assertEqual([x.choice for x in Registry.recognize(source)],
                             [x.choice for x in Registry.recognize(source)])
        self.assertEqual(Registry.recognize(LocalizationElement(ZZ(), 6)), ())

    def assert_infinite_round_trip(self, source: Any, target: Any, probe: Any):
        match = next(option for option in Registry.recognize(source) if option.choice.target == target)
        mapped = match.forward(probe)
        self.assertEqual(match.backward(mapped), probe)
        self.assertEqual(match.forward(source.add(probe, source.one)), target.add(mapped, target.one))
        self.assertEqual(match.forward(source.multiply(probe, probe)), target.multiply(mapped, mapped))

    def test_zero_ring_rejected_by_game_and_quotient_constructor(self):
        for base, generator in ((ZZ(), 1), (ZZn(12), 5), (LocalizationElement(ZZ(), 2), 8)):
            with self.assertRaisesRegex(ValueError, "zero ring"):
                quotient(base, generator)
        gs = new_state(ZZn(4))
        card = element(gs, 2, slot=0)
        localize = give(gs, "localize", "spells")
        before = deepcopy(gs)
        with self.assertRaisesRegex(ValueError, "zero ring"):
            PlayMathCardAction("p1", localize, [card]).apply(gs)
        self.assertEqual(gs, before)
        self.assertEqual(Registry.recognize(LocalizationElement(ZZn(4), 2)), ())

    def test_free_application_preserves_zones_and_pending_cash(self):
        source = LocalizationElement(ZZn(12), 2)
        gs = new_state(source)
        pending = element(gs, source.element(3), slot=0)
        board_zero = element(gs, source.element(6), slot=3)
        hand_unit = element(gs, source.element(1, 2), pid="p2")
        deck = element(gs, source.element(4), pid="p2")
        discarded = element(gs, source.element(2))
        unrelated = element(gs, 17, ring=ZZ())
        gs.hands["p2"].remove(deck)
        gs.decks["p2"].append(deck)
        gs.hands["p1"].remove(discarded)
        gs.discard_piles["p1"].append(discarded)
        CashInZeroAction("p1", pending).apply(gs)
        gs.players["p1"].n_actions_left = 0
        before = deepcopy(gs)
        match = Registry.recognize(source)[0]
        self.assertEqual(gs, before)
        self.assertTrue(ring_card(gs, pending).is_zero)
        self.assertFalse(is_nonunit(ring_card(gs, hand_unit)))
        valid = ApplyIsomorphismAction("p1", match.choice)
        for invalid in (
            replace(valid, player_id="p2"),
            replace(valid, choice=replace(match.choice, target=ZZn(2))),
            replace(valid, choice=replace(match.choice, source=ZZn(12))),
        ):
            with self.assertRaises(ValueError):
                invalid.apply(gs)
            self.assertEqual(gs, before)
        self.assertNotIn(valid, gs.get_legal_moves("p1"))
        valid.apply(gs)
        self.assertEqual(gs.active_ring, ZZn(3))
        for field in ("boards", "hands", "decks", "discard_piles", "players", "turn"):
            self.assertEqual(getattr(gs, field), getattr(before, field))
        self.assertEqual(gs.all_cards.keys(), before.all_cards.keys())
        self.assertEqual(gs.all_cards[unrelated], before.all_cards[unrelated])
        for cid in (pending, board_zero, hand_unit, deck, discarded):
            card = ring_card(gs, cid)
            original = ring_card(before, cid)
            self.assertEqual(card.ring, gs.active_ring)
            self.assertEqual(card.is_zero, original.is_zero)
            self.assertEqual(is_nonunit(card), is_nonunit(original))
        conversion = gs.conversion_map(source, gs.active_ring)
        assert conversion is not None
        self.assertEqual(conversion(source.element(1, 2)), 2)
        self.assertEqual(len(gs.conversion_history), 1)
        self.assertFalse(valid.can_apply(gs)[0])
        gs.start_turn("p1")
        self.assertEqual(gs.players["p1"].coins, 5)
        self.assertIn(pending, gs.discard_piles["p1"])

    def test_valid_homomorphism_cannot_authorize_representation_change(self):
        source = LocalizationElement(ZZn(12), 5)
        gs = new_state(source)
        suggested_map(source, ZZn(3)).build()
        choice = replace(Registry.recognize(source)[0].choice, target=ZZn(3))
        before = deepcopy(gs)
        with self.assertRaises(ValueError):
            ApplyIsomorphismAction("p1", choice).apply(gs)
        self.assertEqual(gs, before)

    def test_play_quotient_localization_and_isomorphism_in_sequence(self):
        gs = new_state(ZZ())
        two = element(gs, 2, slot=0)
        three = element(gs, 3, slot=1)
        quotient_card = give(gs, "quotient by", "spells")
        spell = give(gs, "localize", "spells")
        PlayQuotientAction("p1", quotient_card, (12,)).apply(gs)
        quotient_ring = gs.active_ring
        self.assertIsInstance(quotient_ring, RingQuot)
        PlayMathCardAction("p1", spell, [two]).apply(gs)
        constructed = gs.active_ring
        self.assertIsInstance(constructed, LocalizationElement)
        CardRingConverted("p1", three, constructed).apply(gs)
        self.assertTrue(ring_card(gs, three).is_zero)
        choice = Registry.recognize(constructed)[0].choice
        ApplyIsomorphismAction("p1", choice).apply(gs)
        self.assertEqual(ring_card(gs, three).ring, ZZn(3))
        self.assertEqual(ring_card(gs, two).ring, quotient_ring)
        CardRingConverted("p1", two, gs.active_ring).apply(gs)
        self.assertEqual(ring_card(gs, two).current_value, 2)

    def test_explosion_uses_localization_before_representation_change(self):
        source = LocalizationElement(ZZn(12), 2)
        gs = new_state(source)
        zero = element(gs, source.element(3), slot=0)
        unit = element(gs, source.element(2), slot=1)
        spell = give(gs, "inversion")
        PlayOpCardAction("p1", spell, [zero]).apply(gs)
        self.assertIn(zero, gs.discard_piles["p1"])
        self.assertEqual(gs.boards["p1"][1].content, unit)
        self.assertIs(gs.active_ring, source)


if __name__ == "__main__":
    unittest.main()
