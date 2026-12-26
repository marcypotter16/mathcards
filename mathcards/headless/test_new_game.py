import unittest
from copy import deepcopy

from mathcards.headless.actions import EndTurnAction, PlayInsightCardAction, PlayRecursionAction
from mathcards.headless.card import InsightCard, RingElementCard
from mathcards.headless.card_catalog import make_card
from mathcards.headless.new_game import DEFAULT_DECK, make_new_game
from mathematics.ring import ZZn


class NewGameTests(unittest.TestCase):
    def test_recursion_recovers_only_matching_copies_from_the_chosen_pile(self):
        gs = make_new_game([("operators", "addition")] * 5)
        recursion = gs.add_card(make_card("insights", "recursion"))
        gs.hands["p1"].append(recursion)
        older, other, newer, own = (
            gs.add_card(make_card("operators", name))
            for name in ("addition", "multiplication", "addition", "addition")
        )
        gs.discard_piles["p1"] = [own]
        gs.discard_piles["p2"] = [older, other, newer]
        legal = {action for action in gs.get_legal_moves("p1") if isinstance(action, PlayRecursionAction)}
        self.assertEqual(legal, {
            PlayRecursionAction("p1", recursion, "p1", "addition", 1),
            PlayRecursionAction("p1", recursion, "p2", "addition", 1),
            PlayRecursionAction("p1", recursion, "p2", "addition", 2),
            PlayRecursionAction("p1", recursion, "p2", "multiplication", 1),
        })
        before = deepcopy(gs)
        for owner, name, amount in (("p3", "addition", 1), ("p1", "multiplication", 1),
                                    ("p2", "addition", 0), ("p2", "addition", 3), ("p2", "addition", True)):
            with self.assertRaises(ValueError):
                PlayRecursionAction("p1", recursion, owner, name, amount).apply(gs)
            self.assertEqual(gs, before)

        action = PlayRecursionAction("p1", recursion, "p2", "addition", 1)
        self.assertTrue(gs.can_play_card(recursion, "p1", discard_owner="p2", operator_name="addition", amount=1))
        action.apply(gs)
        self.assertEqual(gs.hands["p1"], before.hands["p1"][:-1] + [newer])
        self.assertEqual(gs.discard_piles, {"p1": [own, recursion], "p2": [older, other]})
        self.assertEqual(gs.players["p1"].n_actions_left, gs.ACTIONS_PER_TURN - 1)
        self.assertEqual(gs.decks, before.decks)
        self.assertEqual(gs.actions_this_turn, (action,))

        second = gs.add_card(make_card("insights", "recursion"))
        gs.hands["p1"].append(second)
        PlayRecursionAction("p1", second, "p1", "addition", 1).apply(gs)
        self.assertEqual(gs.hands["p1"][-1], own)
        self.assertEqual(gs.discard_piles["p1"], [recursion, second])

    def test_three_cycle_exchanges_other_hand_cards_for_active_ring_elements(self):
        gs = make_new_game([("operators", "addition")] * 5)
        gs.active_ring = ZZn(7)
        hand = gs.hands["p1"]
        selected = tuple(hand[:3])
        retained = hand[3:]
        insight = gs.add_card(make_card("insights", "3-cycle"))
        hand.append(insight)
        deck = gs.decks["p1"].copy()
        before = deepcopy(gs)
        with self.assertRaises(ValueError):
            PlayInsightCardAction("p1", insight, (*selected[:2], insight)).apply(gs)
        self.assertEqual(gs, before)
        action = PlayInsightCardAction("p1", insight, selected)
        self.assertIn(action, gs.get_legal_moves("p1"))
        action.apply(gs)
        self.assertEqual(hand[:len(retained)], retained)
        self.assertEqual(len(hand), len(retained) + 3)
        for cid in hand[-3:]:
            card = gs.all_cards[cid]
            assert isinstance(card, RingElementCard)
            self.assertEqual(card.ring, ZZn(7))
            self.assertNotIn(cid, before.all_cards)
        self.assertEqual(gs.decks["p1"], deck)
        self.assertEqual(gs.discard_piles["p1"], [*selected, insight])
        self.assertEqual(gs.players["p1"].n_actions_left, gs.ACTIONS_PER_TURN - 1)

    def test_axiom_of_choice_draws_only_the_selected_top_five_card(self):
        gs = make_new_game([("operators", "addition")] * 10)
        spell = gs.add_card(make_card("insights", "axiom of choice"))
        gs.hands["p1"].append(spell)
        card = gs.all_cards[spell]
        assert isinstance(card, InsightCard)
        deck = gs.decks["p1"].copy()
        top = deck[-5:][::-1]
        self.assertEqual(card.choices(gs, "p1"), tuple(top))
        before = deepcopy(gs)
        with self.assertRaises(ValueError):
            PlayInsightCardAction("p1", spell, (deck[0],)).apply(gs)
        self.assertEqual(gs, before)
        pick = top[2]
        action = PlayInsightCardAction("p1", spell, (pick,))
        self.assertIn(action, gs.get_legal_moves("p1"))
        action.apply(gs)
        self.assertEqual(gs.decks["p1"], [cid for cid in deck if cid != pick])
        self.assertEqual(gs.hands["p1"], before.hands["p1"][:-1] + [pick])
        self.assertEqual(gs.discard_piles["p1"], [spell])
        self.assertEqual(gs.players["p1"].n_actions_left, gs.ACTIONS_PER_TURN - 1)

    def test_opening_deal_and_next_turn(self):
        gs = make_new_game()
        zones = []
        for pid in gs.player_ids:
            self.assertEqual(len(gs.hands[pid]), 5)
            self.assertEqual(len(gs.decks[pid]), len(DEFAULT_DECK) - 3)
            self.assertFalse(any(isinstance(gs.all_cards[cid], RingElementCard) for cid in gs.decks[pid]))
            self.assertTrue(all(slot.content is None for slot in gs.boards[pid]))
            self.assertEqual(gs.discard_piles[pid], [])
            self.assertEqual(gs.players[pid].cash_in, [])
            self.assertEqual(gs.players[pid].coins, 0)
            self.assertEqual(gs.players[pid].n_actions_left, gs.ACTIONS_PER_TURN)
            zones.extend(gs.hands[pid] + gs.decks[pid])
        self.assertEqual(len(zones), len(set(zones)))
        self.assertEqual(set(zones), set(gs.all_cards))
        self.assertIsNone(gs.winner)
        self.assertEqual(gs.turn, "p1")
        gs.active_ring = ZZn(3)
        EndTurnAction("p1").apply(gs)
        self.assertEqual(gs.turn, "p2")
        self.assertEqual(len(gs.hands["p2"]), 7)
        fresh = [gs.all_cards[cid] for cid in gs.hands["p2"][-2:]]
        card = fresh[0]
        assert isinstance(card, RingElementCard)
        self.assertEqual(card.ring, ZZn(3))
        self.assertIn(card.current_value, range(3))
        self.assertNotIsInstance(fresh[1], RingElementCard)

    def test_custom_deck_and_empty_deck_turn(self):
        gs = make_new_game([("spells", "tensor product")] * 3)
        self.assertEqual(gs.decks["p1"], [])
        self.assertEqual([gs.all_cards[cid].name for cid in gs.hands["p1"][:3]], ["Tensor Product"] * 3)
        gs.start_turn("p1")
        self.assertIsInstance(gs.all_cards[gs.hands["p1"][-1]], RingElementCard)

    def test_matches_have_independent_cards_and_zones(self):
        first, second = make_new_game(), make_new_game()
        self.assertIsNot(first.players["p1"], second.players["p1"])
        for cid in first.all_cards:
            self.assertIsNot(first.all_cards[cid], second.all_cards[cid])
        first.hands["p1"].clear()
        self.assertEqual(len(second.hands["p1"]), 5)


if __name__ == "__main__":
    unittest.main()
