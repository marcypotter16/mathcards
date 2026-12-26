import unittest
from dataclasses import dataclass

from mathcards.card_manager import CardClick, CardDrop, CardManager, CardPose, screen_to_canvas


@dataclass
class StubCard:
    pose: CardPose
    home: CardPose


class CardManagerTests(unittest.TestCase):
    def setUp(self):
        self.cards = {
            1: StubCard(pose=CardPose(100, 150), home=CardPose(100, 150)),
            2: StubCard(pose=CardPose(130, 150), home=CardPose(130, 150)),
        }
        self.manager = CardManager(self.cards)
        self.manager.sync([1, 2], {1, 2}, {1, 2})

    def test_letterbox_mapping(self):
        self.assertEqual(screen_to_canvas((1000, 500), (2000, 1000), (1600, 1000)), (800, 500))
        self.assertEqual(screen_to_canvas((640, 500), (1280, 1000), (1600, 1000)), (800, 500))
        self.assertIsNone(screen_to_canvas((40, 500), (2000, 1000), (1600, 1000)))
        self.assertIsNone(screen_to_canvas((500, 20), (1280, 1000), (1600, 1000)))
        self.assertIsNone(screen_to_canvas((0, 0), (0, 0), (1600, 1000)))

    def test_hit_test_respects_rotation_and_scale(self):
        pose = CardPose(0, 0, scale=0.5, angle=90)
        self.assertTrue(pose.contains((50, 0)))
        self.assertFalse(pose.contains((0, 50)))
        self.assertFalse(pose.contains(None))

    def test_topmost_card_is_only_dragged_card(self):
        self.manager.update(0, (110, 150), pressed=True, down=True)
        self.assertEqual(self.manager.dragged, 2)
        self.assertEqual(self.manager.draw_order, [1, 2])

    def test_drag_keeps_grab_offset_and_emits_one_release(self):
        self.manager.update(0, (140, 160), pressed=True, down=True)
        self.manager.update(0, (400, 450), down=True)
        self.assertEqual((self.cards[2].pose.x, self.cards[2].pose.y), (390, 440))
        drop = self.manager.update(0, (500, 550), released=True)
        assert isinstance(drop, CardDrop)
        self.assertEqual((drop.card_id, drop.position), (2, (500, 550)))
        self.assertIsNone(self.manager.dragged)
        self.assertIsNone(self.manager.update(0, (500, 550)))

    def test_entering_with_button_held_does_not_grab(self):
        self.manager.update(0, (700, 500), pressed=True, down=True)
        self.manager.update(0, (130, 150), down=True)
        self.assertIsNone(self.manager.dragged)

    def test_cancel_and_release_outside_canvas_snap_home(self):
        for cancel in (True, False):
            with self.subTest(cancel=cancel):
                self.manager.update(0, (130, 150), pressed=True, down=True)
                self.manager.update(0, (700, 500), down=True)
                result = self.manager.update(0, None, released=not cancel, cancel=cancel)
                self.assertIsNone(result)
                for _ in range(90):
                    self.manager.update(1 / 60, None)
                self.assertTrue(self.manager.at_rest)
                self.assertEqual(self.cards[2].pose, self.cards[2].home)

    def test_rejected_drop_returns_to_existing_home(self):
        self.manager.update(0, (130, 150), pressed=True, down=True)
        self.manager.update(0, (700, 500), released=True)
        for _ in range(90):
            self.manager.update(1 / 60, None)
        self.assertEqual(self.cards[2].pose, self.cards[2].home)

    def test_accepted_drop_moves_to_new_layout(self):
        self.manager.update(0, (130, 150), pressed=True, down=True)
        self.manager.update(0, (700, 500), released=True)
        self.cards[2].home = CardPose(700, 500, 0.8)
        self.manager.sync([2, 1], {1}, {1})
        for _ in range(90):
            self.manager.update(1 / 60, None)
        self.assertEqual(self.cards[2].pose, self.cards[2].home)
        self.assertEqual(self.manager.draw_order, [2, 1])

    def test_sync_cancels_stale_drag(self):
        self.manager.update(0, (130, 150), pressed=True, down=True)
        del self.cards[2]
        self.manager.sync([1], {1}, set())
        self.assertIsNone(self.manager.dragged)
        self.assertIsNone(self.manager.update(0, (500, 500), released=True))

    def test_hoverable_card_can_be_nondraggable(self):
        self.manager.sync([1, 2], {1, 2}, set())
        self.manager.update(0, (130, 150), pressed=True, down=True)
        self.assertEqual(self.manager.hovered, 2)
        self.assertIsNone(self.manager.dragged)

    def test_hover_lift_retains_original_hit_area(self):
        self.manager.update(1, (130, 260))
        self.assertEqual(self.manager.hovered, 2)
        for _ in range(30):
            self.manager.update(1 / 60, (130, 260))
        self.assertEqual(self.manager.hovered, 2)

    def test_nondraggable_card_emits_click_on_release(self):
        self.manager.sync([1, 2], {1, 2}, set())
        self.assertIsNone(self.manager.update(0, (130, 150), pressed=True, down=True))
        self.assertEqual(self.manager.update(0, (130, 150), released=True), CardClick(2))
        self.assertIsNone(self.manager.update(0, (130, 150)))

    def test_release_over_different_card_does_not_click(self):
        self.manager.sync([1, 2], {1, 2}, set())
        self.manager.update(0, (190, 150), pressed=True, down=True)
        self.assertIsNone(self.manager.update(0, (30, 150), released=True))

    def test_cancel_discards_pending_click(self):
        self.manager.sync([1, 2], {1, 2}, set())
        self.manager.update(0, (130, 150), pressed=True, down=True)
        self.manager.update(0, (130, 150), down=True, cancel=True)
        self.assertIsNone(self.manager.update(0, (130, 150), released=True))


if __name__ == "__main__":
    unittest.main()
