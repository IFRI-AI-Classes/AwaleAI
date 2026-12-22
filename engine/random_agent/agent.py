from agents.rng import resolve_rng


class RandomAgent:
    """
    Agent qui choisit un coup aléatoire parmi les coups valides.
    """
    def __init__(self, player, rng=None, seed=None):
        """
        Args:
            player (int): Le numéro du joueur (1 ou 2) que cet agent représente.
            rng: Générateur aléatoire isolé optionnel.
            seed: Graine entière optionnelle.
        """
        if type(player) is not int or player not in (1, 2):
            raise ValueError("player doit être 1 ou 2.")
        self.player = player
        self._rng = resolve_rng(rng=rng, seed=seed)

    def choose_move(self, game, *, rng=None, seed=None):
        search_rng = resolve_rng(rng=rng, seed=seed) if (rng is not None or seed is not None) else self._rng
        if game.is_game_over():
            return None
        if self.player != game.current_player:
            raise ValueError("Ce n'est pas le tour de cet agent.")
        valid_moves = game.get_valid_moves()
        return search_rng.choice(valid_moves) if valid_moves else None
