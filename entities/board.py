

from entities.card.base import CardId


class Board:

    class SlotOccupiedError(IndexError):
        pass

    N_SLOTS = 6

    def __init__(self) -> None:
        self.grid: dict[int, CardId | None] = {slot_n: None for slot_n in range(self.N_SLOTS)}

    def insert_card(self, cid: CardId, slot_n: int):
        if self.grid[slot_n] is not None:
            raise self.SlotOccupiedError(f"Trying to insert a card in an occupied slot {slot_n}")
        self.grid[slot_n] = cid

    def get_set_of_present_cards(self) -> set[CardId]:
        return {slot for slot in self.grid.values() if slot is not None}

    @property
    def is_full(self) -> bool:
        return all(c is not None for c in self.grid.values())

    def serialize(self) -> dict[int, CardId | None]:
        return self.grid

    @staticmethod
    def slot_n_from_key(key: int | str) -> int:
        if isinstance(key, int):
            return key
        if "," not in key:
            return int(key)
        row, col = map(int, key.split(",", maxsplit=1))
        if row != 0:
            raise ValueError(f"Only one-row board keys are supported, got {key!r}")
        return col

    @classmethod
    def deserialize(cls, d: dict[int | str, CardId | None]):
        b = cls()
        b.grid = {cls.slot_n_from_key(slot_n): cid for slot_n, cid in d.items()}
        return b

    def __iter__(self):
        return iter(self.grid)

    def __getitem__(self, slot_n: int) -> CardId | None:
        return self.grid[slot_n]
