"""Drag an element to the ring to convert. D draws, E ends the turn, R resets."""

import argparse
from pathlib import Path
from time import monotonic

import pyray as rl

from mathematics.base import Category, CommUnitRing
from mathematics.ring import QQ, ZZ, Frac
from mathcards.card_manager import canvas_viewport, screen_to_canvas
from mathcards.card_visual import CARD_STYLES
from mathcards.formula_renderer import TypstFormulaRenderer
from mathcards.headless.actions import (
    DiscardAndDrawAction,
    DrawCardAction,
    EndTurnAction,
    GameAction,
    PlayChangeRingAction,
    PlayInsightCardAction,
    PlayOpCardAction,
)
from mathcards.headless.bot import RandomBot
from mathcards.headless.card import (
    ChangeRingCard,
    InsightCard,
    ProductCard,
    QuotientCard,
    RecursionCard,
    RingElementCard,
    TensorCard,
)
from mathcards.headless.db import make_card
from mathcards.headless.new_game import make_new_game
from mathcards.headless.state import GameState, Player, Slot
from mathcards.isomorphism_panel import IsomorphismPanel
from mathcards.menu import DeckBuilderState, MainMenuState, load_deck, save_deck
from mathcards.morphism import MorphismConstructorState
from mathcards.new_renderer import NewRenderer
from mathcards.quotient_builder import (
    ProductBuilderState,
    QuotientBuilderState,
    TensorBuilderState,
)
from mathcards.recursion_selector import RecursionSelector
from mathcards.rendering import FONT_SIZE, create_scene_target, present_overlay, render_scene
from mathcards.rules_overlay import RulesOverlay
from mathcards.settings import CACHE_DIR, FONT_PATH, ITALIC_FONT_PATH, SHADER_DIR, WINDOW_SIZE
from mathcards.showcase import ShowcaseState
from mathcards.table_overlay import CardDetail, CardSelector, TableOverlay

LOCAL_BOT_DELAY_SECONDS = 1.0
CARD_STYLE_PATH = CACHE_DIR / "card-style.txt"


def load_card_style():
    try:
        style = CARD_STYLE_PATH.read_text(encoding="utf-8").strip()
        if style in CARD_STYLES:
            return style
    except (OSError, UnicodeError):
        pass
    return "dark"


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
        gs.add_card(make_card("spells", "localize element")),
        gs.add_card(make_card("spells", "change ring")),
        gs.add_card(make_card("spells", "quotient by")),
        gs.add_card(make_card("spells", "view as integers")),
        gs.add_card(make_card("operators", "inversion")),
        gs.add_card(make_card("spells", "direct product")),
        gs.add_card(make_card("insights", "axiom of choice")),
        gs.add_card(make_card("insights", "recursion")),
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
    gs.discard_piles["p1"].append(gs.add_card(make_card("operators", "addition")))
    gs.discard_piles["p2"].extend(gs.add_card(make_card("operators", "inversion")) for _ in range(2))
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


def commit_action(gs: GameState, renderer: NewRenderer, action: GameAction):
    previous_hands = {pid: tuple(hand) for pid, hand in gs.hands.items()}
    previous_decks = {pid: set(deck) for pid, deck in gs.decks.items()}
    action.apply(gs)
    renderer.sync_action(gs, action, previous_hands, previous_decks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--card-style", choices=CARD_STYLES, default=None)
    parser.add_argument("--capture", type=Path, help="save a completed frame and exit")
    parser.add_argument("--preview", action="store_true", help="open the sample table directly")
    parser.add_argument("--exercise", action="store_true", help="with --capture, also check draw/operator synchronization")
    args = parser.parse_args()
    if args.exercise and not args.capture:
        parser.error("--exercise requires --capture")

    rl.set_config_flags(rl.ConfigFlags.FLAG_WINDOW_RESIZABLE | rl.ConfigFlags.FLAG_MSAA_4X_HINT)
    rl.set_trace_log_level(rl.TraceLogLevel.LOG_WARNING)
    rl.init_window(*WINDOW_SIZE, "𝕄∀Tℋ ∼ ℂ∀ℝᵈ(Σ)")
    rl.set_exit_key(0)
    rl.set_target_fps(120)
    font = rl.load_font_ex(FONT_PATH, FONT_SIZE, None, 0) if Path(FONT_PATH).exists() else rl.get_font_default()
    own_font = Path(FONT_PATH).exists()
    rl.set_texture_filter(font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    italic_font = rl.load_font_ex(ITALIC_FONT_PATH, FONT_SIZE, None, 0) if Path(ITALIC_FONT_PATH).is_file() else None
    if italic_font is not None:
        if not rl.is_font_valid(italic_font) or italic_font.texture.id == rl.get_font_default().texture.id:
            italic_font = None
        else:
            rl.set_texture_filter(italic_font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
    target = create_scene_target(NewRenderer.WIDTH, NewRenderer.HEIGHT)
    tfr = TypstFormulaRenderer(cache_directory=CACHE_DIR)
    card_style = args.card_style or load_card_style()
    style_names = tuple(CARD_STYLES)
    renderer = NewRenderer(tfr, font, card_visual=CARD_STYLES[card_style])
    start = monotonic()
    stage = 0
    menu = MainMenuState(font, card_style.replace("-", " "), tfr)
    deck_list = load_deck()
    deck_builder = None
    showcase = None
    in_menu = not (args.capture or args.preview)
    gs = None
    if not in_menu:
        gs = make_preview_state()
        renderer.sync(gs)
    bot = RandomBot("p2")
    next_bot_move: float | None = None
    overlay = None
    detail = None
    rules = None
    menu_rules_target = None
    change_card = None
    # pyray requires a C null pointer to use Raylib's default vertex shader.
    fragment_shader = str(SHADER_DIR / "table_blur.fs")
    blur = rl.load_shader(rl.ffi.NULL, fragment_shader)  # pyright: ignore[reportArgumentType]
    try:
        while not rl.window_should_close():
            mouse = rl.get_mouse_position()
            window_size = (rl.get_screen_width(), rl.get_screen_height())
            canvas_size = (renderer.WIDTH, renderer.HEIGHT)
            position = screen_to_canvas((mouse.x, mouse.y), window_size, canvas_size)
            right_click = rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_RIGHT)
            if rules is not None:
                if rules.update(position):
                    rules.unload()
                    rules = None
                    if menu_rules_target is not None:
                        rl.unload_render_texture(menu_rules_target)
                        menu_rules_target = None
                else:
                    background = target if menu_rules_target is None else menu_rules_target
                    present_overlay(background, blur, window_size, canvas_size, rules.draw,
                                    fullscreen_background=menu_rules_target is not None)
                continue
            if detail is not None:
                if detail.update(position):
                    detail.unload()
                    detail = None
                else:
                    detail.present(target, blur, window_size, canvas_size)
                continue
            if in_menu:
                if showcase is not None:
                    card = showcase.card_at(position) if right_click else None
                    if card is not None:
                        detail = CardDetail(card, tfr, font, showcase.card_visual, comment_font=italic_font)
                        render_scene(target, showcase)
                        detail.present(target, blur, window_size, canvas_size)
                    elif showcase.update():
                        showcase.unload()
                        showcase = None
                    else:
                        render_scene(target, showcase)
                        x, y, scale = canvas_viewport(window_size, canvas_size)
                        rl.begin_drawing()
                        rl.clear_background(showcase.BACKGROUND)
                        rl.draw_texture_pro(
                            target.texture, rl.Rectangle(0, 0, target.texture.width, -target.texture.height),
                            rl.Rectangle(x, y, showcase.WIDTH * scale, showcase.HEIGHT * scale),
                            rl.Vector2(0, 0), 0, rl.WHITE,
                        )
                        rl.end_drawing()
                    continue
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
                    renderer.card_visual = CARD_STYLES[card_style]
                    gs = make_new_game(deck_list)
                    renderer.sync_opening_deal(gs)
                    renderer.message = ""
                    next_bot_move = None
                    in_menu = False
                elif choice == "deck":
                    deck_builder = DeckBuilderState(font, deck_list)
                    continue
                elif choice == "showcase":
                    showcase = ShowcaseState(tfr, font, CARD_STYLES[card_style])
                    continue
                elif choice == "rules":
                    rules = RulesOverlay(tfr, font)
                    menu_rules_target = rl.load_render_texture(*window_size)
                    rl.set_texture_filter(menu_rules_target.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
                    rl.begin_texture_mode(menu_rules_target)
                    menu.render()
                    rl.end_texture_mode()
                    continue
                else:
                    if choice == "style":
                        card_style = style_names[(style_names.index(card_style) + 1) % len(style_names)]
                        menu.card_style = card_style.replace("-", " ").title()
                        try:
                            CARD_STYLE_PATH.parent.mkdir(parents=True, exist_ok=True)
                            CARD_STYLE_PATH.write_text(card_style, encoding="utf-8")
                        except OSError as error:
                            print(f"Could not save card style: {error}", flush=True)
                    rl.begin_drawing()
                    menu.render()
                    rl.end_drawing()
                    continue
            assert gs is not None
            action = None
            if (overlay is None and not args.capture and renderer.rules_at(position)
                    and rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT)):
                renderer.card_manager.cancel()
                rules = RulesOverlay(tfr, font)
                render_scene(target, renderer)
                continue
            if right_click and not args.capture:
                cid = None
                if isinstance(overlay, TableOverlay):
                    cid = overlay.card_at(position)
                elif overlay is None and renderer.card_manager.dragged is None:
                    cid = renderer.face_up_card_at(position)
                if cid is not None:
                    renderer.card_manager.cancel()
                    detail = CardDetail(gs.all_cards[cid], tfr, font, renderer.card_visual, comment_font=italic_font)
                    foreground = overlay.draw if isinstance(overlay, TableOverlay) else None
                    render_scene(target, renderer, foreground=foreground)
                    detail.present(target, blur, window_size, canvas_size)
                    continue
            escape = rl.is_key_pressed(rl.KeyboardKey.KEY_ESCAPE)
            log_key = rl.is_key_pressed(rl.KeyboardKey.KEY_L)
            modal_frame = overlay is not None
            if overlay is not None:
                if escape or right_click or (log_key and isinstance(overlay, TableOverlay) and overlay.entries is not None):
                    overlay.unload()
                    overlay = None
                elif isinstance(overlay, CardSelector):
                    selection = overlay.pick(
                        position, pressed=rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT),
                        enter=rl.is_key_pressed(rl.KeyboardKey.KEY_ENTER),
                    )
                    if overlay.closed:
                        overlay.unload()
                        overlay = None
                    elif selection is not None and change_card is not None:
                        action = PlayInsightCardAction(renderer.viewer, change_card, selection)
                        overlay.unload()
                        overlay = None
                elif isinstance(overlay, RecursionSelector):
                    action = overlay.pick(
                        position, pressed=rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT),
                        enter=rl.is_key_pressed(rl.KeyboardKey.KEY_ENTER),
                    )
                    if overlay.closed:
                        overlay.unload()
                        overlay = None
                elif isinstance(overlay, IsomorphismPanel):
                    action = IsomorphismPanel.update(
                        overlay, position,
                        pressed=rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT),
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
            elif not args.capture and not renderer.animating:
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
            human_input = not (modal_frame or args.capture or renderer.animating
                               or gs.winner or gs.turn != renderer.viewer)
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
            if (human_input and rl.is_mouse_button_pressed(rl.MouseButton.MOUSE_BUTTON_LEFT)
                    and renderer.cancellation_at(position)):
                renderer.cancel_selection()
            elif human_input and (rl.is_key_pressed(rl.KeyboardKey.KEY_ENTER)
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
            if human_input and selected is not None:
                card = gs.all_cards[selected]
                if isinstance(card, RecursionCard):
                    if any(gs.discarded_operators(owner) for owner in gs.player_ids):
                        overlay = RecursionSelector(renderer, selected)
                        modal_frame = True
                        action = None
                    else:
                        renderer.message = "Neither discard pile contains an operator."
                    renderer.cancel_selection()
                elif isinstance(card, InsightCard):
                    choices = card.selection_choices(gs, renderer.viewer, selected)
                    if len(choices) >= card.count:
                        overlay = CardSelector(f"{card.name} · Choose {card.count}", renderer, choices, card.count)
                        change_card = selected
                        modal_frame = True
                        action = None
                    else:
                        renderer.message = "There are too few cards to choose from."
                    renderer.cancel_selection()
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
                if args.preview:
                    renderer.sync(gs)
                else:
                    renderer.sync_opening_deal(gs)
                renderer.message = ""
                next_bot_move = None
            elif renderer.opponent_play_ready:
                play = renderer.opponent_play
                assert play is not None
                commit_action(gs, renderer, play.action)
            elif not modal_frame and not args.capture and gs.turn == bot.player_id and gs.winner is None:
                if renderer.animating:
                    next_bot_move = None
                elif next_bot_move is None:
                    next_bot_move = monotonic() + LOCAL_BOT_DELAY_SECONDS
                elif monotonic() >= next_bot_move:
                    next_bot_move = None
                    action = bot.choose(gs)
            if action is not None:
                ok, reason = action.can_apply(gs)
                if ok:
                    if not renderer.stage_opponent_play(action):
                        commit_action(gs, renderer, action)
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
            if args.capture and renderer.ready and renderer.card_manager.at_rest and not renderer.animating:
                errors = [f.error for c in renderer.card_pool.values()
                          for f in (c.formula, c.ring_formula) if f is not None and f.error]
                assert renderer.ring_formula is not None and renderer.category_formula is not None
                if errors or renderer.ring_formula.error or renderer.category_formula.error:
                    raise RuntimeError("Formula generation failed; see diagnostics above")
                if stage != 1:
                    path = args.capture if stage == 0 else args.capture.with_stem(args.capture.stem + "_after")
                    save_frame(target, path)
                    if not args.exercise or stage == 2:
                        break
                if stage == 0:
                    old_visuals = dict(renderer.card_pool)
                    hand_size = len(gs.hands["p1"])
                    drawn = gs.decks["p1"][-1]
                    commit_action(gs, renderer, DrawCardAction("p1"))
                    assert len(gs.hands["p1"]) == hand_size + 1 and drawn in renderer.card_pool
                    assert all(renderer.card_pool[cid] is visual for cid, visual in old_visuals.items())
                    stage = 1
                    continue
                old_visuals = dict(renderer.card_pool)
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
                stage = 2
            if args.capture and monotonic() - start > 60:
                raise TimeoutError("Preview did not finish loading within 60 seconds")
    finally:
        menu.unload()
        if rules is not None:
            rules.unload()
        if menu_rules_target is not None:
            rl.unload_render_texture(menu_rules_target)
        if detail is not None:
            detail.unload()
        if showcase is not None:
            showcase.unload()
        if overlay is not None:
            overlay.unload()
        rl.unload_shader(blur)
        renderer.unload()
        tfr.shutdown()
        rl.unload_render_texture(target)
        if italic_font is not None:
            rl.unload_font(italic_font)
        if own_font:
            rl.unload_font(font)
        rl.close_window()


if __name__ == "__main__":
    main()
