from agents.rng import resolve_rng


def random_move(game, *, rng=None, seed=None) -> int | None:
    """Choose a random legal move for the current player.

    Args:
        game: Current Game instance.
        rng: Optional isolated random.Random instance.
        seed: Optional integer seed for reproducible selection.

    Returns:
        int | None: Randomly selected hole index, or None if no legal moves.
    """
    search_rng = resolve_rng(rng=rng, seed=seed)
    valid_moves = game.get_valid_moves()
    return search_rng.choice(valid_moves) if valid_moves else None
