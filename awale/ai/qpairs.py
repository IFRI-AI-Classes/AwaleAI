"""Q-learning that generalizes: it values pairs of pits, not exact positions.

Q(state, move) = captured seeds - V(position left to the opponent), where V is a
sum of learned weights, one per pair of pits and seed counts. V estimates the
seeds the player to move will still win, minus the opponent's. Training is
self-play only and can be resumed at any time with train_qpairs.py.
"""

from __future__ import annotations

from array import array
import hashlib
import json
import math
import os
import random
import sys
import tempfile
import time

from awale.ai.qlearning import PATH_BEST as _TABLE_PATH
from engine.game import Game

MODEL_DIR = os.path.dirname(_TABLE_PATH)
PATH_BEST = os.path.join(MODEL_DIR, "q_pairs_best.bin")

COUNTS = 14  # seed counts 0 to 12, then "13 or more"
_PAIRS = [(i, j) for i in range(12) for j in range(i + 1, 12)]
_FEATURES = [(i, j, k * COUNTS * COUNTS) for k, (i, j) in enumerate(_PAIRS)]
WEIGHTS = len(_PAIRS) * COUNTS * COUNTS
_MAGIC = b"AWPAIR1\n"
MAX_TRAINING_PLIES = 300


def play(pits, move):
    """Play a move seen by its player; return the board seen by the opponent and captures.

    Pits 0-5 belong to the player to move and 6-11 to the opponent.
    """
    pits = pits[:]
    seeds, pits[move], last = pits[move], 0, move
    while seeds:
        last = (last + 1) % 12
        if last != move:
            pits[last] += 1
            seeds -= 1
    captured = 0
    while last > 5 and pits[last] in (2, 3):
        captured += pits[last]
        pits[last] = 0
        last -= 1
    return pits[6:] + pits[:6], captured


def transitions(pits):
    """Return legal (move, next pits, captures), with the engine's feeding rule."""
    legal, feeding = [], []
    for move in range(6):
        if pits[move]:
            transition = (move, *play(pits, move))
            legal.append(transition)
            if any(transition[1][:6]):
                feeding.append(transition)
    return feeding or legal


def _relative(game):
    holes = game.board.holes
    return holes[:] if game.current_player == 1 else holes[6:] + holes[:6]


class QPairsAgent:
    def __init__(self, weights=None, games=0):
        self.weights = array("d", bytes(8 * WEIGHTS)) if weights is None else weights
        if len(self.weights) != WEIGHTS or not all(map(math.isfinite, self.weights)):
            raise ValueError("Poids du modèle invalides.")
        self.games = games

    @staticmethod
    def _indices(pits):
        capped = [min(count, COUNTS - 1) for count in pits]
        return [offset + capped[i] * COUNTS + capped[j] for i, j, offset in _FEATURES]

    def value(self, pits):
        """Expected seed margin for the player to move, from now on."""
        if not any(pits[:6]):
            return -sum(pits)  # blocked: the opponent takes what remains
        weights = self.weights
        return sum([weights[index] for index in self._indices(pits)])

    def best(self, options):
        """Return (Q-value, transition) of the best option; the first one wins ties."""
        best_value, best_option = -math.inf, None
        for option in options:
            value = option[2] - self.value(option[1])
            if value > best_value:
                best_value, best_option = value, option
        return best_value, best_option

    def choose_move(self, game):
        if game.is_game_over():
            return None
        options = transitions(_relative(game))
        score = game.score_p1 if game.current_player == 1 else game.score_p2
        winning = [option for option in options if score + option[2] >= 25]
        move = self.best(winning or options)[1][0]
        return move if game.current_player == 1 else move + 6

    def train_game(self, rng, alpha, epsilon):
        """Play one self-play game, then learn from its end back to its start."""
        pits, scores, player = [4] * 12, [0, 0], 0
        visited, seen = [], {}
        for ply in range(MAX_TRAINING_PLIES):
            options = transitions(pits)
            if not options or max(scores) >= 25:
                break
            visited.append((pits, options))
            if ply < 4 or rng.random() < epsilon:
                option = rng.choice(options)
            else:
                option = self.best(options)[1]
            pits = option[1]
            scores[player] += option[2]
            player = 1 - player
            key = tuple(pits)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] >= 3:
                break
        rate, weights = alpha / len(_PAIRS), self.weights
        for pits, options in reversed(visited):
            target = self.best(options)[0]
            indices = self._indices(pits)
            change = rate * (target - sum([weights[index] for index in indices]))
            for index in indices:
                weights[index] += change
        self.games += 1

    def train(self, *, games=None, seconds=None, seed=None, alpha=0.5, alpha_end=0.02, epsilon=0.15):
        """Train for a number of games or a duration; alpha decreases linearly."""
        if (games is None) == (seconds is None) or (seconds if games is None else games) <= 0:
            raise ValueError("Précisez un nombre de parties ou une durée, strictement positif.")
        if not 0 < alpha_end <= alpha <= 1 or not 0 <= epsilon <= 1:
            raise ValueError("Paramètres d'apprentissage hors limites.")
        rng, start, done = random.Random(seed), time.monotonic(), 0
        while True:
            progress = done / games if seconds is None else (time.monotonic() - start) / seconds
            if progress >= 1:
                return done
            self.train_game(rng, alpha + (alpha_end - alpha) * progress, epsilon)
            done += 1

    def save(self, path):
        weights = self.weights[:]
        if sys.byteorder == "big":
            weights.byteswap()
        payload = json.dumps({"games": self.games}).encode("ascii") + b"\n" + weights.tobytes()
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=parent, prefix=".q-table-", suffix=".tmp", delete=False) as stream:
            temporary = stream.name
            stream.write(_MAGIC + hashlib.sha256(payload).digest() + payload)
        try:
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    @classmethod
    def load(cls, path=PATH_BEST):
        with open(path, "rb") as stream:
            raw = stream.read()
        start = len(_MAGIC) + 32
        payload = raw[start:]
        if raw[:len(_MAGIC)] != _MAGIC or hashlib.sha256(payload).digest() != raw[len(_MAGIC):start]:
            raise ValueError("Modèle Q-Learning évolutif invalide.")
        header, _, body = payload.partition(b"\n")
        weights = array("d")
        weights.frombytes(body)
        if sys.byteorder == "big":
            weights.byteswap()
        return cls(weights, json.loads(header)["games"])


def match(first, second, openings, seed=0):
    """Play each random opening from both sides; return first's (wins, draws, losses).

    Players are functions taking a game and returning a move.
    """
    results = [0, 0, 0]
    for index in range(openings):
        rng = random.Random(f"{seed}:{index}")
        opening = Game()
        for _ in range(6):
            opening.play_move(rng.choice(opening.get_valid_moves()))
        for side in (1, 2):
            game = opening.copy()
            while not game.is_game_over():
                player = first if game.current_player == side else second
                if not game.play_move(player(game)):
                    raise ValueError("Un agent a renvoyé un coup invalide.")
            winner = game.get_winner()
            results[1 if winner is None else 0 if winner == side else 2] += 1
    return tuple(results)
