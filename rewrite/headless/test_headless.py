"""Run from the repository root with python -m unittest rewrite.headless.test_headless."""

import random
import subprocess
import sys
import unittest
from copy import deepcopy

from mathematics.base import Category
from mathematics.ring import ZZ, LocalizationElement, ZZn
from rewrite.headless.actions import (
    CardRingConverted,
    ChangeRingAction,
    DrawCardAction,
    EndTurnAction,
    PlayCardToSlotAction,
    PlayOpCardAction,
    PlaySpellCardAction,
)
from rewrite.headless.card import RingElementCard, SpellCard
from rewrite.headless.db import make_card
from rewrite.headless.state import GameState, Player, Slot


def new_state(ring=None):
    pids = ["p1", "p2"]
    return GameState(
        all_cards={}, player_ids=pids,
        players={pid: Player() for pid in pids},
        hands={pid: [] for pid in pids},
        decks={pid: [] for pid in pids},
        discard_piles={pid: [] for pid in pids},
        boards={pid: [Slot() for _ in range(GameState.BOARD_SIZE)] for pid in pids},
        turn="p1", active_ring=ring if ring is not None else ZZn(6),
        active_cat=Category.CRing,
    )


def element(gs, value, pid="p1", slot=None, ring=None):
    card = RingElementCard(str(value), ring if ring is not None else gs.active_ring, value, value)
    cid = gs.add_card(card)
    if slot is None:
        gs.hands[pid].append(cid)
    else:
        gs.boards[pid][slot].content = cid
    return cid


def give(gs, name, group="operators", pid="p1"):
    cid = gs.add_card(make_card(group, name))
    gs.hands[pid].append(cid)
    return cid


class HeadlessTests(unittest.TestCase):
    def assert_rejected_unchanged(self, gs, action):
        before = deepcopy(gs)
        self.assertFalse(action.can_apply(gs)[0])
        with self.assertRaises(ValueError):
            action.apply(gs)
        self.assertEqual(gs, before)

    def assert_zones_consistent(self, gs):
        zones = []
        for pid in gs.player_ids:
            zones.extend(gs.hands[pid])
            zones.extend(gs.decks[pid])
            zones.extend(gs.discard_piles[pid])
            zones.extend(slot.content for slot in gs.boards[pid] if slot.content is not None)
            self.assertGreaterEqual(gs.players[pid].n_actions_left, 0)
        self.assertEqual(len(zones), len(set(zones)))
        self.assertEqual(set(zones), set(gs.all_cards))

    def test_imports_do_not_load_graphics_or_old_gameplay(self):
        script = (
            "import sys; import rewrite.headless.actions, rewrite.headless.db, rewrite.headless.state; "
            "assert not any(n == 'pyray' or n == 'raylib' or n.startswith('entities.') "
            "for n in sys.modules)"
        )
        subprocess.run([sys.executable, "-B", "-c", script], check=True)

    def test_consecutive_turns(self):
        gs = new_state()
        cid = element(gs, 2)
        gs.hands["p1"].remove(cid)
        gs.decks["p1"].append(cid)
        DrawCardAction("p1").apply(gs)
        PlayCardToSlotAction("p1", cid, 0).apply(gs)
        self.assertEqual(gs.players["p1"].n_actions_left, 1)
        gs.players["p2"].n_actions_left = 0
        EndTurnAction("p1").apply(gs)
        self.assertEqual(gs.turn, "p2")
        self.assertEqual(gs.players["p2"].n_actions_left, 3)
        other = element(gs, 3, "p2")
        PlayCardToSlotAction("p2", other, 0).apply(gs)
        EndTurnAction("p2").apply(gs)
        self.assertEqual(gs.turn, "p1")
        self.assertEqual(gs.players["p1"].n_actions_left, 3)
        self.assert_zones_consistent(gs)

    def test_invalid_placements_leave_state_unchanged(self):
        gs = new_state()
        cid = element(gs, 2)
        other = element(gs, 3, "p2")
        element(gs, 4, slot=0)
        wrong_ring = element(gs, 7, ring=ZZ())
        for action in [
            PlayCardToSlotAction("p2", other, 1),
            PlayCardToSlotAction("p1", other, 1),
            PlayCardToSlotAction("p1", cid, 0),
            PlayCardToSlotAction("p1", cid, -1),
            PlayCardToSlotAction("p1", cid, 6),
            PlayCardToSlotAction("p1", wrong_ring, 1),
            PlayCardToSlotAction("p1", 999, 1),
        ]:
            with self.subTest(action=action):
                self.assert_rejected_unchanged(gs, action)

    def test_draw_amount_and_empty_deck(self):
        gs = new_state()
        ids = [element(gs, value) for value in (1, 2, 3)]
        gs.decks["p1"] = gs.hands["p1"][:]
        gs.hands["p1"].clear()
        DrawCardAction("p1", 2).apply(gs)
        self.assertEqual(gs.hands["p1"], [ids[2], ids[1]])
        self.assertEqual(gs.players["p1"].n_actions_left, 2)
        for amount in (0, -1, 2):
            self.assert_rejected_unchanged(gs, DrawCardAction("p1", amount))
        DrawCardAction("p1").apply(gs)
        self.assertFalse(any(isinstance(a, DrawCardAction) for a in gs.get_legal_moves("p1")))
        self.assert_zones_consistent(gs)

    def test_operator_discards_targets_and_creates_fresh_result(self):
        for owner in ("p1", "p2"):
            with self.subTest(owner=owner):
                gs = new_state()
                left = element(gs, 2, owner, 1)
                right = element(gs, 3, owner, 4)
                op = give(gs, "multiplication")
                old_ids = set(gs.all_cards)
                before_targets = deepcopy([gs.all_cards[left], gs.all_cards[right]])
                PlayOpCardAction("p1", op, [left, right]).apply(gs)
                result_id = gs.boards[owner][1].content
                self.assertNotIn(result_id, old_ids)
                result = gs.all_cards[result_id]
                self.assertEqual((result.current_value, result.base_value), (0, 0))
                self.assertIsNone(gs.boards[owner][4].content)
                self.assertIn(left, gs.discard_piles[owner])
                self.assertIn(right, gs.discard_piles[owner])
                self.assertIn(op, gs.discard_piles["p1"])
                self.assertEqual([gs.all_cards[left], gs.all_cards[right]], before_targets)
                self.assertEqual(gs.players["p1"].n_actions_left, 2)
                self.assert_zones_consistent(gs)

    def test_subtraction_order_and_result_slot(self):
        gs = new_state()
        left, right = element(gs, 2, slot=1), element(gs, 3, slot=4)
        op = give(gs, "subtraction")
        orders = {tuple(a.targets) for a in gs.get_legal_moves("p1") if isinstance(a, PlayOpCardAction)}
        self.assertEqual(orders, {(left, right), (right, left)})
        PlayOpCardAction("p1", op, [right, left]).apply(gs)
        result = gs.all_cards[gs.boards["p1"][4].content]
        self.assertEqual(result.current_value, 1)
        self.assertIsNone(gs.boards["p1"][1].content)

    def test_commutative_operations_offer_both_result_slots(self):
        gs = new_state()
        left, right = element(gs, 2, slot=0), element(gs, 3, slot=1)
        give(gs, "addition")
        orders = {tuple(a.targets) for a in gs.get_legal_moves("p1") if isinstance(a, PlayOpCardAction)}
        self.assertIn((left, right), orders)
        self.assertIn((right, left), orders)

    def test_invalid_operator_targets(self):
        gs = new_state()
        left = element(gs, 2, slot=0)
        right = element(gs, 3, "p2", slot=0)
        in_hand = element(gs, 4)
        op = give(gs, "addition")
        for targets in ([], [left, left], [left, in_hand], [left, right], [999]):
            self.assert_rejected_unchanged(gs, PlayOpCardAction("p1", op, targets))

    def test_category_and_nonunit_rejection(self):
        gs = new_state()
        target = element(gs, 2, slot=0)
        mul, inv = give(gs, "multiplication"), give(gs, "inversion")
        gs.active_cat = Category.AbGp
        self.assert_rejected_unchanged(gs, PlayOpCardAction("p1", mul, [target]))
        gs.active_cat = Category.CRing
        self.assert_rejected_unchanged(gs, PlayOpCardAction("p1", inv, [target]))

    def test_operator_values(self):
        for name, values, expected in [
            ("addition", [2, 3, 4], 3),
            ("subtraction", [2, 3], 5),
            ("multiplication", [2, 3], 0),
            ("inversion", [5], 5),
        ]:
            with self.subTest(name=name):
                ring = ZZn(6)
                cards = [RingElementCard(str(v), ring, v, v) for v in values]
                self.assertEqual(make_card("operators", name).evaluate(cards), expected)

    def test_spell_resolution_and_rejection(self):
        gs = new_state()
        target = element(gs, 2, slot=0)
        spell = give(gs, "localize", "spells")
        gs.active_cat = Category.AbGp
        self.assert_rejected_unchanged(gs, PlaySpellCardAction("p1", spell, [target]))
        category = give(gs, "category cring", "spells")
        PlaySpellCardAction("p1", category, []).apply(gs)
        PlaySpellCardAction("p1", spell, [target]).apply(gs)
        self.assertIsInstance(gs.active_ring, LocalizationElement)
        self.assertEqual(gs.boards["p1"][0].content, target)
        self.assertEqual(gs.players["p1"].n_actions_left, 1)
        self.assert_zones_consistent(gs)

    def test_custom_spell_validator_prevents_effect(self):
        gs = new_state()
        def must_not_run(state, targets):
            self.fail("rejected spell effect ran")
        spell = SpellCard("blocked", 0, must_not_run, lambda s, t: (False, "blocked"))
        cid = gs.add_card(spell)
        gs.hands["p1"].append(cid)
        self.assert_rejected_unchanged(gs, PlaySpellCardAction("p1", cid, []))

    def test_conversion_and_ring_change(self):
        gs = new_state(ZZ())
        cid = element(gs, 8)
        ChangeRingAction("p1", ZZn(6)).apply(gs)
        self.assertTrue(any(isinstance(a, CardRingConverted) for a in gs.get_legal_moves("p1")))
        CardRingConverted("p1", cid, gs.active_ring).apply(gs)
        self.assertEqual(gs.all_cards[cid].current_value, 2)
        self.assertEqual(gs.all_cards[cid].base_value, 2)
        self.assertEqual(gs.players["p1"].n_actions_left, 3)
        self.assert_rejected_unchanged(gs, CardRingConverted("p1", cid, gs.active_ring))
        other = element(gs, 8, "p2", ring=ZZ())
        self.assert_rejected_unchanged(gs, CardRingConverted("p1", other, gs.active_ring))

    def test_exhausted_player_can_only_end_turn(self):
        gs = new_state()
        element(gs, 2)
        gs.players["p1"].n_actions_left = 0
        self.assertEqual(gs.get_legal_moves("p1"), [EndTurnAction("p1")])
        self.assertEqual(gs.get_legal_moves("p2"), [])
        self.assertEqual(gs.get_legal_moves("missing"), [])
        EndTurnAction("p1").apply(gs)
        self.assertEqual(gs.turn, "p2")
        self.assert_rejected_unchanged(gs, EndTurnAction("p1"))

    def test_templates_are_independent(self):
        card = make_card("operators", "addition")
        card.name = "changed"
        self.assertEqual(make_card("operators", "addition").name, "addition")

    def test_seeded_match_preserves_card_zones(self):
        gs = new_state()
        rng = random.Random(19)
        for pid in gs.player_ids:
            for value in range(6):
                element(gs, value, pid)
            for name in ("addition", "subtraction", "multiplication", "inversion"):
                give(gs, name, pid=pid)
            gs.decks[pid] = gs.hands[pid][3:]
            del gs.hands[pid][3:]
        for _ in range(200):
            before = deepcopy(gs)
            legal = gs.get_legal_moves(gs.turn)
            self.assertEqual(gs, before, "enumerating moves mutated state")
            self.assertTrue(legal)
            self.assertTrue(all(action.can_apply(gs)[0] for action in legal))
            rng.choice(legal).apply(gs)
            self.assert_zones_consistent(gs)


if __name__ == "__main__":
    unittest.main()
