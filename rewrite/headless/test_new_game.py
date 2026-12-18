import unittest

from rewrite.headless.actions import EndTurnAction
from rewrite.headless.card import RingElementCard
from rewrite.headless.new_game import DEFAULT_DECK, make_new_game
from mathematics.ring import ZZn


class NewGameTests(unittest.TestCase):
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
