"""Render and check scripted pointer frames through the real renderer and rules."""

from copy import deepcopy
from pathlib import Path
from time import monotonic

import pyray as rl

from mathematics.base import Category
from mathematics.products import ProductRing
from mathematics.ring import LocalizationElement, ZZn
from mathcards.card_manager import screen_to_canvas
from mathcards.formula_renderer import TypstFormulaRenderer
from mathcards.headless.actions import CardRingConverted, CashInZeroAction, EndTurnAction, PlayOpCardAction
from mathcards.headless.card import RingElementCard
from mathcards.headless.db import make_card
from mathcards.isomorphism_panel import IsomorphismPanel
from mathcards.new_renderer import NewRenderer
from mathcards.preview import make_preview_state, save_frame
from mathcards.quotient_builder import ProductBuilderState
from mathcards.rendering import FONT_SIZE, SCENE_SCALE, create_scene_target, render_scene
from mathcards.settings import CACHE_DIR, FONT_PATH


def main():
    rl.set_config_flags(rl.ConfigFlags.FLAG_MSAA_4X_HINT)
    rl.set_trace_log_level(rl.TraceLogLevel.LOG_WARNING)
    rl.init_window(1200, 800, "Mathcards - drag verification")
    rl.set_target_fps(120)
    font = rl.load_font_ex(FONT_PATH, FONT_SIZE, None, 0)
    rl.set_texture_filter(font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    target = create_scene_target(NewRenderer.WIDTH, NewRenderer.HEIGHT)
    tfr = TypstFormulaRenderer(cache_directory=CACHE_DIR)
    renderer = NewRenderer(tfr, font)
    gs = make_preview_state(ZZn(6))
    renderer.sync(gs)

    def frame(position=None, **buttons):
        drop = renderer.update(1 / 60, position, **buttons)
        render_scene(target, renderer)
        rl.begin_drawing()
        rl.clear_background(rl.BLACK)
        rl.draw_texture_pro(target.texture, rl.Rectangle(0, 0, target.texture.width, -target.texture.height),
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
        screen = (pose.x * 0.75, pose.y * 0.75 + 25)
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

    def selected_action():
        action = renderer.selection_action()
        assert action is not None
        return action

    try:
        deadline = monotonic() + 60
        while not renderer.ready:
            frame()
            if monotonic() > deadline:
                raise TimeoutError("Formula generation timed out")
        for card in renderer.card_pool.values():
            assert card.formula is not None
            assert not card.formula.error
            assert card.ring_formula is None or not card.ring_formula.error
        cid = gs.hands["p1"][0]
        visual = renderer.card_pool[cid]
        hover_point = (visual.home.x - 35, visual.home.y - 55)
        for _ in range(40):
            frame(hover_point)
        effect = renderer.card_effects.states[cid]
        assert effect.glow > 0.5 and abs(effect.yaw) > 1
        assert visual.face.texture.width == visual.texture_width * visual.TEXTURE_SCALE
        save_frame(target, Path("mathcards/artifacts/shader_hover.png"))
        rest()
        assert cid not in renderer.card_effects.states
        start_drag(cid)
        destination = (renderer.slot_x(0, 6), 600)
        for _ in range(10):
            frame(destination, down=True)
        save_frame(target, Path("mathcards/artifacts/dragging.png"))
        drop = frame(destination, released=True)
        assert drop is not None
        action = renderer.action_for_drop(drop)
        assert action is not None and action.can_apply(gs)[0]
        action.apply(gs)
        renderer.sync(gs)
        rest()
        assert gs.boards["p1"][0].content == cid
        assert cid not in gs.hands["p1"]
        assert renderer.card_pool[cid] is visual
        assert visual.pose == visual.home
        save_frame(target, Path("mathcards/artifacts/drag_accepted.png"))

        # Integer card belongs to ZZ, so dropping it into the active Z/6 is illegal.
        invalid_id = gs.hands["p1"][0]
        before = deepcopy(gs)
        start_drag(invalid_id)
        destination = (renderer.slot_x(3, 6), 600)
        frame(destination, down=True)
        save_frame(target, Path("mathcards/artifacts/drag_rejected_target.png"))
        drop = frame(destination, released=True)
        assert drop is not None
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

        gs = make_preview_state(ZZn(6))
        renderer.sync(gs)
        rest()
        op = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "multiplication")
        targets = [gs.boards["p1"][i].content for i in (1, 2)]
        opponent_target = gs.boards["p2"][2].content
        assert opponent_target is not None
        before = deepcopy(gs)
        click(op)
        assert renderer.selected_card == op and not renderer.card_manager.draggable
        assert not selected_action().can_apply(gs)[0]  # no targets yet
        click(targets[0])
        click(opponent_target)
        assert not selected_action().can_apply(gs)[0]  # mixed boards
        assert gs == before
        click(opponent_target)  # deselect
        click(targets[1])
        assert renderer.selected_targets == targets
        rest()
        frame()
        save_frame(target, Path("mathcards/artifacts/operator_targets.png"))
        assert renderer.confirmation_at((1160, 55))
        play_selection()
        result_id = gs.boards["p1"][1].content
        assert result_id is not None and result_id not in targets
        result = gs.all_cards[result_id]
        assert isinstance(result, RingElementCard) and result.current_value == 0
        assert all(cid in gs.discard_piles["p1"] for cid in targets + [op])
        assert gs.players["p1"].n_actions_left == 2
        save_frame(target, Path("mathcards/artifacts/operator_result.png"))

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
        gs = make_preview_state(ZZn(6))
        subtraction = gs.add_card(make_card("operators", "subtraction"))
        targetless = gs.add_card(make_card("spells", "category cring"))
        gs.hands["p1"].extend([subtraction, targetless])
        renderer.sync(gs)
        rest()
        click(subtraction)
        left, right = gs.boards["p1"][1].content, gs.boards["p1"][2].content
        click(right)
        click(left)
        selection = selected_action()
        assert isinstance(selection, PlayOpCardAction) and selection.targets == [right, left]
        play_selection()
        result_id = gs.boards["p1"][2].content
        assert result_id is not None
        result = gs.all_cards[result_id]
        assert isinstance(result, RingElementCard)
        assert result.current_value == 1
        click(targetless)
        assert renderer.selected_targets == []
        assert selected_action().can_apply(gs)[0]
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

        gs = make_preview_state(ZZn(6))
        renderer.sync(gs)
        rest()
        cid = gs.hands["p1"][1]
        visual = renderer.card_pool[cid]
        before = deepcopy(gs)
        destination = (800, 455)
        start_drag(cid)
        frame(destination, down=True)
        conversion = renderer.ring_drop_action(cid, destination)
        assert conversion is not None and conversion.can_apply(gs)[0]
        assert gs == before
        save_frame(target, Path("mathcards/artifacts/ring_drop_valid.png"))
        drop = frame(destination, released=True)
        assert drop is not None
        conversion = renderer.action_for_drop(drop)
        assert isinstance(conversion, CardRingConverted) and conversion.card_id == cid
        budget = gs.players["p1"].n_actions_left
        conversion.apply(gs)
        renderer.sync(gs)
        rest()
        card = gs.all_cards[cid]
        assert isinstance(card, RingElementCard) and card.current_value == 0
        assert card.ring == gs.active_ring and gs.players["p1"].n_actions_left == budget
        assert renderer.card_pool[cid] is visual and visual.pose == visual.home
        assert gs.hands == before.hands and gs.boards == before.boards

        # Already converted elements and fractions without a map both reject.
        for invalid_id in (cid, gs.hands["p1"][2]):
            before = deepcopy(gs)
            start_drag(invalid_id)
            frame(destination, down=True)
            conversion = renderer.ring_drop_action(invalid_id, destination)
            assert conversion is not None and not conversion.can_apply(gs)[0]
            save_frame(target, Path("mathcards/artifacts/ring_drop_invalid.png"))
            assert renderer.ring_drop_action(invalid_id, (649, 455)) is None
            drop = frame(destination, released=True)
            assert drop is not None
            action = renderer.action_for_drop(drop)
            assert isinstance(action, CardRingConverted) and not action.can_apply(gs)[0]
            rest()
            assert gs == before
            assert renderer.card_pool[invalid_id].pose == renderer.card_pool[invalid_id].home

        # A board element can be converted in place too.
        gs = make_preview_state(ZZn(6))
        cid = gs.hands["p1"].pop(1)
        gs.boards["p1"][0].content = cid
        renderer.sync(gs)
        rest()
        before = deepcopy(gs)
        start_drag(cid)
        frame(destination, down=True)
        frame(destination, cancel=True)
        assert frame(destination, released=True) is None
        rest()
        assert gs == before
        start_drag(cid)
        frame(destination, down=True)
        drop = frame(destination, released=True)
        assert drop is not None
        action = renderer.action_for_drop(drop)
        assert isinstance(action, CardRingConverted) and action.can_apply(gs)[0]
        action.apply(gs)
        renderer.sync(gs)
        rest()
        card = gs.all_cards[cid]
        assert isinstance(card, RingElementCard) and card.current_value == 0
        assert gs.boards == before.boards and gs.hands == before.hands
        assert gs.players == before.players
        print("Verified ring-drop feedback, free hand/board conversion, rejected drops, and cancellation.")

        gs = make_preview_state(ZZn(6))
        gs.active_ring = ZZn(3)
        integer = gs.hands["p1"][1]
        inversion = gs.add_card(make_card("operators", "inversion"))
        targetless = gs.add_card(make_card("spells", "category cring"))
        gs.hands["p1"].extend([inversion, targetless])
        for board in gs.boards.values():
            for slot in board:
                slot.content = None
        renderer.sync(gs)
        spell = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "localize")
        multiplication = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "multiplication")
        assert not renderer.card_pool[integer].playable
        assert not renderer.card_pool[spell].playable
        assert not renderer.card_pool[multiplication].playable
        assert not renderer.card_pool[inversion].playable
        assert renderer.card_pool[targetless].playable
        assert integer in renderer.card_manager.draggable
        CardRingConverted("p1", integer, gs.active_ring).apply(gs)
        renderer.sync(gs)
        assert renderer.card_pool[integer].playable
        board_card = gs.add_card(RingElementCard("1", gs.active_ring, 1, 1))
        gs.boards["p1"][0].content = board_card
        renderer.sync(gs)
        assert all(renderer.card_pool[cid].playable for cid in (spell, multiplication, inversion))
        gs.active_cat = Category.AbGp
        renderer.sync(gs)
        assert not any(renderer.card_pool[cid].playable for cid in (spell, multiplication, inversion))
        assert renderer.card_pool[integer].playable
        assert renderer.card_pool[targetless].playable
        rest()
        assert renderer.category_formula is not None and not renderer.category_formula.error
        save_frame(target, Path("mathcards/artifacts/unplayable_cards.png"))
        gs.active_cat = Category.CRing
        renderer.sync(gs)
        assert all(renderer.card_pool[cid].playable for cid in (spell, multiplication, inversion))
        gs.players["p1"].n_actions_left = 0
        renderer.sync(gs)
        assert all(not renderer.card_pool[cid].playable for cid in gs.hands["p1"])
        print("Verified hand shading for targets, category, conversion, and action budget.")

        gs = make_preview_state(ZZn(6))
        renderer.sync(gs)
        zero = gs.boards["p2"][4].content
        other = gs.boards["p2"][2].content
        assert zero is not None and other is not None
        visual = renderer.card_pool[zero]
        EndTurnAction("p1").apply(gs)
        CashInZeroAction("p2", zero).apply(gs)
        EndTurnAction("p2").apply(gs)
        renderer.sync(gs)
        rest()
        assert zero in renderer.pending_cards and renderer.card_pool[zero] is visual
        x, y, w, h = renderer.cash_bounds("p2")
        assert x < visual.pose.x < x+w and y < visual.pose.y < y+h
        save_frame(target, Path("mathcards/artifacts/pending_cash_in.png"))
        addition = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "addition")
        click(addition)
        click(zero)
        click(other)
        assert renderer.selected_targets == [zero, other]
        play_selection()
        EndTurnAction("p1").apply(gs)
        assert gs.players["p2"].coins == 0 and not gs.players["p2"].cash_in
        print("Verified foil card placement, pointer targeting and interrupted settlement.")

        gs = make_preview_state(ZZn(6))
        gs.active_ring = LocalizationElement(ZZn(12), 2)
        renderer.sync(gs)
        rest()
        assert renderer.isomorphism_at((980, 455))
        assert renderer.ring_formula is not None and not renderer.ring_formula.error
        before = deepcopy(gs)
        panel = IsomorphismPanel(renderer)
        try:
            assert panel.update((330, 750), pressed=True) is None and panel.closed
            assert gs == before
        finally:
            panel.unload()

        panel = IsomorphismPanel(renderer)
        try:
            deadline = monotonic() + 30
            while any(formula.future is not None for formula in panel.formulas):
                panel.update(None)
                frame()
                if monotonic() > deadline:
                    raise TimeoutError("Isomorphism panel formulas did not finish")
            assert all(formula.texture is not None and not formula.error for formula in panel.formulas)
            rl.begin_texture_mode(target)
            rl.begin_mode_2d(rl.Camera2D(rl.Vector2(0, 0), rl.Vector2(0, 0), 0, SCENE_SCALE))
            panel.draw()
            rl.end_mode_2d()
            rl.end_texture_mode()
            save_frame(target, Path("mathcards/artifacts/isomorphism_panel.png"))
            action = panel.update((1200, 750), pressed=True)
            assert action is not None and panel.closed
            assert gs == before
            action.apply(gs)
        finally:
            panel.unload()
        renderer.sync(gs)
        rest()
        assert gs.active_ring == ZZn(3)
        assert not renderer.isomorphism_at((980, 455))
        assert renderer.morphism_formula is not None and not renderer.morphism_formula.error
        print("Verified isomorphism indicator, panel formulas, cancel, and confirm.")

        gs = make_preview_state(ZZn(6))
        renderer.sync(gs)
        rest()
        spell = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "R x S")
        click(spell)
        assert renderer.selected_card == spell
        builder = ProductBuilderState(renderer, spell)
        try:
            builder.confirm()
            assert builder.confirmed and builder.closed
            builder.action().apply(gs)
        finally:
            builder.unload()
        renderer.sync(gs)
        rest()
        assert gs.active_ring == ProductRing(ZZn(6), ZZn(3))
        assert renderer.isomorphism_at((980, 455))
        assert renderer.ring_formula is not None and not renderer.ring_formula.error
        assert all(card.formula is None or card.formula.error is None for card in renderer.card_pool.values())
        save_frame(target, Path("mathcards/artifacts/direct_product.png"))
        print("Verified the product card, builder confirmation, tuple rendering, and recognition indicator.")
    finally:
        renderer.unload()
        tfr.shutdown()
        rl.unload_render_texture(target)
        rl.unload_font(font)
        rl.close_window()


if __name__ == "__main__":
    main()
