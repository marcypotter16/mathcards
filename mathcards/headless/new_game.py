"""Fresh matches with player-built operation and spell decks."""

from random import shuffle

from mathematics.base import Category
from mathematics.ring import ZZ
from mathcards.headless.card_catalog import ALL_BASE_CARDS, make_card
from mathcards.headless.state import GameState, Player, Slot

CATALOG = tuple((group, name) for group, cards in ALL_BASE_CARDS.items() for name in cards)
DEFAULT_DECK = CATALOG * 2


def make_new_game(deck_list=DEFAULT_DECK) -> GameState:
    deck_list = tuple(deck_list)
    if len(deck_list) < 3 or any(card not in CATALOG for card in deck_list):
        raise ValueError("Choose at least three operation or spell cards")
    pids = ["p1", "p2"]
    gs = GameState(
        all_cards={}, player_ids=pids, players={pid: Player() for pid in pids},
        hands={pid: [] for pid in pids}, decks={pid: [] for pid in pids},
        discard_piles={pid: [] for pid in pids},
        boards={pid: [Slot() for _ in range(GameState.BOARD_SIZE)] for pid in pids},
        turn="p1", active_ring=ZZ(), active_cat=Category.CRing,
    )
    for pid, cards in zip(pids, (deck_list, DEFAULT_DECK)):
        deck = gs.decks[pid]
        deck.extend(gs.add_card(make_card(*card)) for card in cards)
        shuffle(deck)
        gs.hands[pid] = [deck.pop() for _ in range(3)]
        for _ in range(2):
            gs.draw_element(pid)
    return gs
