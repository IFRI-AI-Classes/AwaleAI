import random
from engine.rules import Rules


def random_move(game) -> int | None:
    """Choose a random legal move for the current player.

    Args:
        game: Current Game instance.

    Returns:
        int | None: Randomly selected hole index, or None if no legal moves exist.
    """
    valid_moves = Rules.get_valid_moves(game.board, game.current_player)
    return random.choice(valid_moves) if valid_moves else None
