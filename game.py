import random

SUITS = ['H', 'D', 'C', 'S']  # 0-3
RANK_NAMES = {
    1: 'A',
    2: '2',
    3: '3',
    4: '4',
    5: '5',
    6: '6',
    7: '7',
    8: '8',
    9: '9',
    10: '10',
    11: 'J',
    12: 'Q',
    13: 'K',
}


def card_value(rank: int) -> int:
    """Return blackjack value for a given rank (1-13). Ace is always 11 here."""
    if rank == 1:
        return 11
    if 2 <= rank <= 10:
        return rank
    return 10  # J, Q, K


def card_str(rank: int, suit: int) -> str:
    """Return a human-readable representation like 'AH', '10D', 'KC'."""
    if rank == 0 and suit == 0:
        return "NoCard"
    rank_name = RANK_NAMES.get(rank, str(rank))
    suit_name = SUITS[suit] if 0 <= suit < len(SUITS) else '?'
    return f"{rank_name}{suit_name}"


def hand_value(cards):
    """Compute the total value of a hand (list of (rank, suit))."""
    total = 0
    for rank, _ in cards:
        total += card_value(rank)
    return total


def create_shuffled_deck():
    """Create a fresh shuffled 52-card deck as list of (rank, suit)."""
    deck = [(rank, suit) for rank in range(1, 14) for suit in range(4)]
    random.shuffle(deck)
    return deck