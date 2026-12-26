from random import Random

from mathcards.headless.state import GameState


class RandomBot:
    def __init__(self, player_id: str, seed: int | None = None):
        self.player_id = player_id
        self.random = Random(seed)

    def choose(self, gs: GameState):
        moves = gs.get_legal_moves(self.player_id)
        return self.random.choice(moves) if moves else None
