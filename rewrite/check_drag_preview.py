"""Render and check scripted pointer frames through the real renderer and rules."""

from copy import deepcopy
from pathlib import Path
from time import monotonic

import pyray as rl

from rewrite.card_manager import screen_to_canvas
from rewrite.headless.actions import EndTurnAction
from rewrite.headless.db import make_card
from rewrite.new_renderer import NewRenderer
from rewrite.preview import make_preview_state, save_frame
from rewrite.settings import CACHE_DIR, FONT_PATH
from rewrite.formula_renderer import TypstFormulaRenderer


def main():
    rl.set_trace_log_level(rl.TraceLogLevel.LOG_WARNING)
    rl.init_window(1200, 800, "Mathcards - drag verification")
    rl.set_target_fps(120)
    font = rl.load_font_ex(FONT_PATH, 48, None, 0)
    rl.set_texture_filter(font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    target = rl.load_render_texture(NewRenderer.WIDTH, NewRenderer.HEIGHT)
    rl.set_texture_filter(target.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    tfr = TypstFormulaRenderer(cache_directory=CACHE_DIR)
    renderer = NewRenderer(tfr, font)
    gs = make_preview_state()
    renderer.sync(gs)

    def frame(position=None, **buttons):
        drop = renderer.update(1 / 60, position, **buttons)
        rl.begin_texture_mode(target)
        renderer.render()
        rl.end_texture_mode()
        rl.begin_drawing()
        rl.clear_background(rl.BLACK)
        rl.draw_texture_pro(target.texture, rl.Rectangle(0, 0, 1600, -1000),
                            rl.Rectangle(0, 25, 1200, 750), rl.Vector2(0, 0), 0, rl.WHITE)
        rl.end_drawing()
        return drop

    def rest():
        for _ in range(90):
            frame()
        assert renderer.card_manager.at_rest

    def start_drag(cid):
        pose = renderer.card_pool[cid].pose
        # Map a real-sized, letterboxed window coordinate into the logical canvas.
        screen = ((pose.x + 10) * 0.75, (pose.y - 20) * 0.75 + 25)
        position = screen_to_canvas(screen, (1200, 800), (1600, 1000))
        frame(position, pressed=True, down=True)
        assert renderer.card_manager.dragged == cid

    def click(cid):
        pose = renderer.card_pool[cid].pose
        point = (pose.x, pose.y)
        assert frame(point, pressed=True, down=True) is None
        assert frame(point, released=True) is None

    def play_selection():
        action = renderer.selection_action()
        assert action is not None, "no selected action"
        ok, reason = action.can_apply(gs)
        assert ok, reason
        action.apply(gs)
        renderer.sync(gs)
        rest()
        assert renderer.selected_card is None
        return action

    try:
        deadline = monotonic() + 60
        while not renderer.ready:
            frame()
            if monotonic() > deadline:
                raise TimeoutError("Formula generation timed out")
        for card in renderer.card_pool.values():
            assert not card.formula.error
            assert card.ring_formula is None or not card.ring_formula.error
        cid = gs.hands["p1"][0]
        visual = renderer.card_pool[cid]
        hover_point = (visual.home.x + 40, visual.home.y - 55)
        for _ in range(40):
            frame(hover_point)
        effect = renderer.card_effects.states[cid]
        assert effect.glow > 0.5 and abs(effect.yaw) > 1
        assert visual.face.texture.width == visual.texture_width * visual.TEXTURE_SCALE
        save_frame(target, Path("rewrite/artifacts/shader_hover.png"))
        rest()
        assert cid not in renderer.card_effects.states
        start_drag(cid)
        destination = (renderer.slot_x(0, 6), 600)
        for _ in range(10):
            frame(destination, down=True)
        save_frame(target, Path("rewrite/artifacts/dragging.png"))
        drop = frame(destination, released=True)
        action = renderer.action_for_drop(drop)
        assert action is not None and action.can_apply(gs)[0]
        action.apply(gs)
        renderer.sync(gs)
        rest()
        assert gs.boards["p1"][0].content == cid
        assert cid not in gs.hands["p1"]
        assert renderer.card_pool[cid] is visual
        assert visual.pose == visual.home
        save_frame(target, Path("rewrite/artifacts/drag_accepted.png"))

        # Integer card belongs to ZZ, so dropping it into the active Z/6 is illegal.
        invalid_id = gs.hands["p1"][0]
        before = deepcopy(gs)
        start_drag(invalid_id)
        destination = (renderer.slot_x(3, 6), 600)
        frame(destination, down=True)
        save_frame(target, Path("rewrite/artifacts/drag_rejected_target.png"))
        drop = frame(destination, released=True)
        action = renderer.action_for_drop(drop)
        assert action is not None and not action.can_apply(gs)[0]
        rest()
        assert gs == before
        assert renderer.card_pool[invalid_id].pose == renderer.card_pool[invalid_id].home

        # A turn change cancels an outstanding drag without a delayed release action.
        start_drag(invalid_id)
        EndTurnAction("p1").apply(gs)
        renderer.sync(gs)
        assert frame(destination, released=True) is None
        assert renderer.card_manager.dragged is None
        print("Verified legal drop, unchanged rejected state, snap-back, turn-change cancellation, and visual reuse.")

        gs = make_preview_state()
        renderer.sync(gs)
        rest()
        op = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "multiplication")
        targets = [gs.boards["p1"][i].content for i in (1, 2)]
        opponent_target = gs.boards["p2"][2].content
        before = deepcopy(gs)
        click(op)
        assert renderer.selected_card == op and not renderer.card_manager.draggable
        assert not renderer.selection_action().can_apply(gs)[0]  # no targets yet
        click(targets[0])
        click(opponent_target)
        assert not renderer.selection_action().can_apply(gs)[0]  # mixed boards
        assert gs == before
        click(opponent_target)  # deselect
        click(targets[1])
        assert renderer.selected_targets == targets
        rest()
        frame()
        save_frame(target, Path("rewrite/artifacts/operator_targets.png"))
        assert renderer.confirmation_at((1160, 55))
        play_selection()
        result_id = gs.boards["p1"][1].content
        assert result_id not in targets and gs.all_cards[result_id].current_value == 0
        assert all(cid in gs.discard_piles["p1"] for cid in targets + [op])
        assert gs.players["p1"].n_actions_left == 2
        save_frame(target, Path("rewrite/artifacts/operator_result.png"))

        # A targeted spell keeps its target and changes the ring.
        spell = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "localize")
        click(spell)
        click(opponent_target)
        selected_target = gs.all_cards[opponent_target]
        play_selection()
        assert gs.all_cards[opponent_target] is selected_target
        assert spell in gs.discard_piles["p1"]
        assert gs.active_ring != before.active_ring

        # Targetless spells, target order, and switching/cancelling selections.
        gs = make_preview_state()
        subtraction = gs.add_card(make_card("operators", "subtraction"))
        targetless = gs.add_card(make_card("spells", "category cring"))
        gs.hands["p1"].extend([subtraction, targetless])
        renderer.sync(gs)
        rest()
        click(subtraction)
        left, right = gs.boards["p1"][1].content, gs.boards["p1"][2].content
        click(right)
        click(left)
        assert renderer.selection_action().targets == [right, left]
        play_selection()
        result = gs.all_cards[gs.boards["p1"][2].content]
        assert result.current_value == 1
        click(targetless)
        assert renderer.selected_targets == []
        assert renderer.selection_action().can_apply(gs)[0]
        frame(cancel=True)
        assert renderer.selected_card is None and targetless in gs.hands["p1"]
        click(targetless)
        play_selection()
        assert targetless in gs.discard_piles["p1"]
        spell = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "localize")
        click(spell)
        EndTurnAction("p1").apply(gs)
        renderer.sync(gs)
        assert renderer.selection_action() is None
        click(spell)
        assert renderer.selection_action() is None
        print("Verified operator and spell clicks, ordered targets, invalid selection, deselection, confirmation, and cancellation.")
    finally:
        renderer.unload()
        tfr.shutdown()
        rl.unload_render_texture(target)
        rl.unload_font(font)
        rl.close_window()


if __name__ == "__main__":
    main()
