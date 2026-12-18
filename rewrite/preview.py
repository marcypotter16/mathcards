"""Drag an element to the ring to convert. D draws, E ends the turn, R resets."""

import argparse
from pathlib import Path
from time import monotonic

import pyray as rl

from mathematics.base import Category, CommUnitRing
from mathematics.ring import QQ, ZZ, Frac
from rewrite.card_manager import canvas_viewport, screen_to_canvas
from rewrite.card_visual import CardVisual, ZenCardVisual
from rewrite.formula_renderer import TypstFormulaRenderer
from rewrite.headless.actions import (
    DiscardAndDrawAction,
    DrawCardAction,
    EndTurnAction,
    PlayChangeRingAction,
    PlayOpCardAction,
)
from rewrite.headless.bot import RandomBot
from rewrite.headless.card import ChangeRingCard, ProductCard, QuotientCard, RingElementCard, TensorCard
from rewrite.headless.db import make_card
from rewrite.headless.new_game import make_new_game
from rewrite.headless.state import GameState, Player, Slot
from rewrite.isomorphism_panel import IsomorphismPanel
from rewrite.menu import DeckBuilderState, MainMenuState, load_deck, save_deck
from rewrite.morphism import MorphismConstructorState
from rewrite.new_renderer import NewRenderer
from rewrite.quotient_builder import ProductBuilderState, QuotientBuilderState, TensorBuilderState
from rewrite.rendering import FONT_SIZE, create_scene_target, render_scene
from rewrite.settings import CACHE_DIR, FONT_PATH, WINDOW_SIZE
from rewrite.table_overlay import TableOverlay


def make_preview_state(ring: CommUnitRing | None = None):
    pids = ["p1", "p2"]
    ring = ZZ() if ring is None else ring
    gs = GameState(
        all_cards={}, player_ids=pids, players={pid: Player() for pid in pids},
        hands={pid: [] for pid in pids}, decks={pid: [] for pid in pids},
        discard_piles={pid: [] for pid in pids},
        boards={pid: [Slot() for _ in range(GameState.BOARD_SIZE)] for pid in pids},
        turn="p1", active_ring=ring, active_cat=Category.CRing, generate_elements=False,
    )

    def element(value, source_ring: CommUnitRing = ring):
        return gs.add_card(RingElementCard(str(value), source_ring, value, value))

    gs.hands["p1"] = [
        element(4), element(12, ZZ()), element(Frac(3, 8), QQ()),
        element(6),
        gs.add_card(make_card("operators", "addition")),
        gs.add_card(make_card("operators", "multiplication")),
        gs.add_card(make_card("spells", "localize")),
        gs.add_card(make_card("spells", "change ring")),
        gs.add_card(make_card("spells", "quotient by")),
        gs.add_card(make_card("spells", "view as integers")),
        gs.add_card(make_card("operators", "inversion")),
        gs.add_card(make_card("spells", "direct product")),
    ]
    gs.hands["p2"] = [element(v) for v in (1, 3, 4, 5, 2)]
    gs.hands["p2"].extend([element(12, ZZ()), gs.add_card(make_card("operators", "addition"))])
    for pid in pids:
        gs.decks[pid] = [element(v % 6) for v in range(12)]
        for index, name in ((2, "subtraction"), (5, "multiplication"), (8, "addition")):
            gs.decks[pid].insert(index, gs.add_card(make_card("operators", name)))
        gs.decks[pid].insert(3, gs.add_card(make_card("spells", "change ring")))
        for name in ("quotient by", "view as integers"):
            gs.decks[pid].insert(4, gs.add_card(make_card("spells", name)))
        gs.decks[pid].insert(5, gs.add_card(make_card("operators", "inversion")))
        gs.hands[pid].extend(gs.add_card(make_card("spells", name))
                             for name in ("quotient by", "view as integers") if pid != "p1")
    gs.boards["p1"][1].content = element(2)
    gs.boards["p1"][2].content = element(3)
    gs.boards["p2"][2].content = element(5)
    gs.boards["p2"][4].content = element(0)
    gs.discard_piles["p2"].append(gs.add_card(make_card("operators", "inversion")))
    gs.start_turn("p1")
    return gs


def save_frame(target, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = rl.load_image_from_texture(target.texture)
    try:
        rl.image_flip_vertical(image)
        if not rl.export_image(image, str(path.resolve())):
            raise RuntimeError(f"Could not export {path}")
    finally:
        rl.unload_image(image)
    print(f"Saved {path.resolve()}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--card-style", choices=("zen", "classic"), default="zen")
    parser.add_argument("--capture", type=Path, help="save a completed frame and exit")
    parser.add_argument("--preview", action="store_true", help="open the sample table directly")
    parser.add_argument("--exercise", action="store_true", help="with --capture, also check draw/operator synchronization")
    args = parser.parse_args()
    if args.exercise and not args.capture:
        parser.error("--exercise requires --capture")

    rl.set_config_flags(rl.ConfigFlags.FLAG_WINDOW_RESIZABLE | rl.ConfigFlags.FLAG_MSAA_4X_HINT)
    rl.set_trace_log_level(rl.TraceLogLevel.LOG_WARNING)
    rl.init_window(*WINDOW_SIZE, "Mathcards")
    rl.set_exit_key(0)
    rl.set_target_fps(60)
    font = rl.load_font_ex(FONT_PATH, FONT_SIZE, None, 0) if Path(FONT_PATH).exists() else rl.get_font_default()
    own_font = Path(FONT_PATH).exists()
    rl.set_texture_filter(font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    target = create_scene_target(NewRenderer.WIDTH, NewRenderer.HEIGHT)
    tfr = TypstFormulaRenderer(cache_directory=CACHE_DIR)
    renderer = NewRenderer(tfr, font, card_visual=ZenCardVisual if args.card_style == "zen" else CardVisual)
    start = monotonic()
    stage = 0
    menu = MainMenuState(font)
    deck_list = load_deck()
    deck_builder = None
    in_menu = not (args.capture or args.preview)
    gs = None
    if not in_menu:
        gs = make_preview_state()
        renderer.sync(gs)
    bot = RandomBot("p2")
    next_bot_move = 0.0
    overlay = None
    change_card = None
    # pyray requires a C null pointer to use Raylib's default vertex shader.
    fragment_shader = str(Path(__file__).with_name("shaders") / "table_blur.fs")
    blur = rl.load_shader(rl.ffi.NULL, fragment_shader)  # pyright: ignore[reportArgumentType]
    try:
        while not rl.window_should_close():
            if in_menu:
                if deck_builder is not None:
                    deck_choice = deck_builder.update()
                    if deck_choice == "save":
                        try:
                            save_deck(deck_builder.deck())
                        except OSError:
                            deck_builder.message = "Could not save your deck."
                            deck_choice = None
                        else:
                            deck_list = deck_builder.deck()
                    if deck_choice is not None:
                        deck_builder = None
                    else:
                        rl.begin_drawing()
                        deck_builder.render()
                        rl.end_drawing()
                    continue
                choice = menu.update()
                if choice == "quit":
                    break
                if choice == "play":
                    gs = make_new_game(deck_list)
                    renderer.sync(gs)
                    renderer.message = ""
                    next_bot_move = 0.0
                    in_menu = False
                elif choice == "deck":
                    deck_builder = DeckBuilderState(font, deck_list)
                    continue
                else:
                    rl.begin_drawing()
                    menu.render()
                    rl.end_drawing()
                    continue
            assert gs is not None
            action = None
            mouse = rl.get_mouse_position()
            window_size = (rl.get_screen_width(), rl.get_screen_height())
            canvas_size = (renderer.WIDTH, renderer.HEIGHT)
            position = screen_to_canvas((mouse.x, mouse.y), window_size, canvas_size)
            escape = rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE)
            log_key = rl.is_key_pressed(rl.KeyboardKey.KEY_L)
            right_click = rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_RIGHT)
            modal_frame = overlay is not None
            if overlay is not None:
                if escape or right_click or (log_key and isinstance(overlay, TableOverlay) and overlay.entries is not None):
                    overlay.unload()
                    overlay = None
                elif isinstance(overlay, IsomorphismPanel):
                    action = overlay.update(
                        position, pressed=rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT),
                        enter=rl.is_key_pressed(rl.KeyboardKey.KEY_ENTER),
                    )
                    if overlay.closed:
                        overlay.unload()
                        overlay = None
                else:
                    if isinstance(overlay, (MorphismConstructorState, QuotientBuilderState)):
                        vx, vy, zoom = canvas_viewport(window_size, canvas_size)
                        rl.set_mouse_offset(-int(vx), -int(vy))
                        rl.set_mouse_scale(1/zoom, 1/zoom)
                        try:
                            overlay.update()
                        finally:
                            rl.set_mouse_offset(0, 0)
                            rl.set_mouse_scale(1, 1)
                        if overlay.closed:
                            if overlay.is_valid and getattr(overlay, "confirmed", False):
                                if isinstance(overlay, QuotientBuilderState):
                                    action = overlay.action()
                                elif change_card is not None:
                                    action = PlayChangeRingAction(renderer.viewer, change_card, overlay.choice)
                            overlay.unload()
                            overlay = None
                    else:
                        overlay.update()
            elif not args.capture:
                owner = renderer.discard_at(position) if right_click else None
                if escape or log_key or owner is not None:
                    renderer.card_manager.cancel()
                    if log_key:
                        entries = [f"{'You' if pid == renderer.viewer else 'Opponent'} converted {description}"
                                   for pid, description in gs.conversion_history]
                        overlay = TableOverlay("Conversion history", renderer, entries=entries)
                    elif owner is not None:
                        title = "Your discard pile" if owner == renderer.viewer else "Opponent discard pile"
                        overlay = TableOverlay(title, renderer, gs.discard_piles[owner])
                    else:
                        overlay = TableOverlay("Paused", renderer)
                    overlay.update()
                    modal_frame = True
                elif (rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT)
                      and renderer.card_manager.dragged is None and renderer.isomorphism_at(position)):
                    renderer.cancel_selection()
                    overlay = IsomorphismPanel(renderer)
                    modal_frame = True
            human_input = not (modal_frame or args.capture or gs.winner or gs.turn != renderer.viewer)
            if not human_input:
                renderer.update(rl.get_frame_time())
                drop = None
            else:
                drop = renderer.update(
                    rl.get_frame_time(), position,
                    pressed=rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT),
                    down=rl.is_mouse_button_down(rl.MouseButton.MOUSE_BUTTON_LEFT),
                    released=rl.is_mouse_button_released(rl.MouseButton.MOUSE_BUTTON_LEFT),
                    cancel=not rl.is_window_focused() or rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_RIGHT),
                )
            if drop is not None:
                action = renderer.action_for_drop(drop)
                if action is None:
                    renderer.message = "Drop onto your board or the ring."
            elif human_input and rl.is_key_pressed(rl.KeyboardKey.KEY_C):
                action = renderer.conversion_action()
                if action is None:
                    renderer.message = "Hover over an element in your hand or on your board."
            if human_input and (rl.is_key_pressed(rl.KeyboardKey.KEY_ENTER)
                    or (rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT)
                        and renderer.confirmation_at(position))):
                action = renderer.selection_action()
            if (human_input and drop is None and renderer.card_manager.dragged is None
                    and rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT)):
                table_action = renderer.table_action_at(position)
                if table_action is not None:
                    action = table_action
            if human_input and rl.is_key_pressed(rl.KeyboardKey.KEY_D):
                action = DrawCardAction(renderer.viewer)
            if human_input and rl.is_key_pressed(rl.KeyboardKey.KEY_F):
                if any(isinstance(move, DiscardAndDrawAction)
                       for move in gs.get_legal_moves(renderer.viewer)):
                    renderer.begin_discard_selection()
                else:
                    renderer.message = "Need three cards in hand and two cards in deck."
            if human_input and rl.is_key_pressed(rl.KeyboardKey.KEY_E):
                action = EndTurnAction(renderer.viewer)
            selected = renderer.selected_card
            if human_input and selected is not None and isinstance(gs.all_cards[selected], (QuotientCard, ProductCard)):
                card = gs.all_cards[selected]
                builder = (TensorBuilderState if isinstance(card, TensorCard) else
                           ProductBuilderState if isinstance(card, ProductCard) else QuotientBuilderState)
                overlay = builder(renderer, selected)
                change_card = selected
                renderer.cancel_selection()
                modal_frame = True
                action = None
            if human_input and selected is not None and isinstance(gs.all_cards[selected], ChangeRingCard):
                legal = [move for move in gs.get_legal_moves(renderer.viewer)
                         if isinstance(move, PlayChangeRingAction) and move.card_id == selected]
                if legal:
                    overlay = MorphismConstructorState(tfr, gs.active_ring, legal[0].morphism.target,
                                                       font=font, choose_ring=True)
                    change_card = selected
                    renderer.cancel_selection()
                    modal_frame = True
                    action = None
                else:
                    renderer.message = "No available ring morphism in this category."
                    renderer.cancel_selection()
            if not modal_frame and not args.capture and rl.is_key_pressed(rl.KeyboardKey.KEY_R):
                action = None
                gs = make_preview_state() if args.preview else make_new_game(deck_list)
                renderer.sync(gs)
                renderer.message = ""
            elif not modal_frame and not args.capture and gs.turn == bot.player_id and gs.winner is None:
                if monotonic() >= next_bot_move:
                    action = bot.choose(gs)
            if action is not None:
                ok, reason = action.can_apply(gs)
                if ok:
                    action.apply(gs)
                    next_bot_move = monotonic() + 1.1
                    renderer.sync(gs)
                    renderer.message = ""
                else:
                    renderer.message = reason or "Cannot play that card."
            render_scene(target, renderer)
            rl.begin_drawing()
            rl.clear_background(rl.Color(13, 30, 25, 255))
            viewport_x, viewport_y, scale = canvas_viewport(window_size, canvas_size)
            w, h = renderer.WIDTH * scale, renderer.HEIGHT * scale
            if overlay is not None:
                rl.begin_shader_mode(blur)
            rl.draw_texture_pro(
                target.texture, rl.Rectangle(0, 0, target.texture.width, -target.texture.height),
                rl.Rectangle(viewport_x, viewport_y, w, h),
                rl.Vector2(0, 0), 0, rl.WHITE,
            )
            if overlay is not None:
                rl.end_shader_mode()
                rl.begin_mode_2d(rl.Camera2D(rl.Vector2(viewport_x, viewport_y), rl.Vector2(0, 0), 0, scale))
                if isinstance(overlay, (MorphismConstructorState, QuotientBuilderState)):
                    rl.set_mouse_offset(-int(viewport_x), -int(viewport_y))
                    rl.set_mouse_scale(1/scale, 1/scale)
                overlay.draw()
                rl.set_mouse_offset(0, 0)
                rl.set_mouse_scale(1, 1)
                rl.end_mode_2d()
            rl.end_drawing()
            if args.capture and renderer.ready and renderer.card_manager.at_rest:
                errors = [f.error for c in renderer.card_pool.values()
                          for f in (c.formula, c.ring_formula) if f is not None and f.error]
                assert renderer.ring_formula is not None and renderer.category_formula is not None
                if errors or renderer.ring_formula.error or renderer.category_formula.error:
                    raise RuntimeError("Formula generation failed; see diagnostics above")
                path = args.capture if stage == 0 else args.capture.with_stem(args.capture.stem + "_after")
                save_frame(target, path)
                if not args.exercise or stage == 1:
                    break
                # Exercise a state change without any graphical manager or event bus.
                old_visuals = dict(renderer.card_pool)
                hand_size = len(gs.hands["p1"])
                drawn = gs.decks["p1"][-1]
                DrawCardAction("p1").apply(gs)
                renderer.sync(gs)
                assert len(gs.hands["p1"]) == hand_size + 1 and drawn in renderer.card_pool
                assert all(renderer.card_pool[cid] is visual for cid, visual in old_visuals.items())
                op = next(cid for cid in gs.hands["p1"] if gs.all_cards[cid].name == "multiplication")
                targets = []
                for i in (1, 2):
                    target_id = gs.boards["p1"][i].content
                    assert target_id is not None
                    targets.append(target_id)
                PlayOpCardAction("p1", op, targets).apply(gs)
                renderer.sync(gs)
                result_id = gs.boards["p1"][1].content
                assert result_id is not None
                result = gs.all_cards[result_id]
                assert isinstance(result, RingElementCard) and result.current_value == 6
                assert result_id in renderer.card_pool and result_id not in old_visuals
                assert gs.players["p1"].n_actions_left == 1
                renderer.message = "Verified draw + multiplication    2 x 3 = 6 in ZZ    One action remaining"
                print("Verified draw, fresh operator result, and reuse of existing visuals.", flush=True)
                stage = 1
            if args.capture and monotonic() - start > 60:
                raise TimeoutError("Preview did not finish loading within 60 seconds")
    finally:
        if overlay is not None:
            overlay.unload()
        rl.unload_shader(blur)
        renderer.unload()
        tfr.shutdown()
        rl.unload_render_texture(target)
        if own_font:
            rl.unload_font(font)
        rl.close_window()


if __name__ == "__main__":
    main()
