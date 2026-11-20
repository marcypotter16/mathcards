from entities.card.base import CardId


class Hand:
    def __init__(self) -> None:
        super().__init__()
        self.cards: list[CardId] = []

    def insert_card(self, card_id: CardId, index: int = -1):
        # print(f"Inserting card {card_id} in position {index}")
        # print(f"Emitting action {act}")
        # EVENT_BUS.emit(act)
        self.cards.insert(index, card_id)
    
    def serialize(self) -> list[CardId]:
        return self.cards

    @staticmethod
    def deserialize(data: list[CardId]) -> Hand:
        h = Hand()
        h.cards = data
        return h

    def __contains__(self, item: CardId):
        return item in self.cards

    def __iter__(self):
        return iter(self.cards)

    def __len__(self):
        return len(self.cards)

    def __getitem__(self, key):
        return self.cards[key]
