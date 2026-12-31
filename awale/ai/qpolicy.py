"""Compact, read-only Q-learning policy used to play.

Playing only needs the best action of each known state, not every Q-value.
Each state is ranked exactly (no hash, no collision) as a 64-bit integer, so the
policy fits in two sorted arrays instead of a dictionary of dictionaries.

Rebuild it after training with: python -m awale.ai.qpolicy
"""

from __future__ import annotations

from array import array
from bisect import bisect_left
import hashlib
import json
from math import comb
import os
import struct
import sys
import tempfile

from awale.ai.qlearning import PATH_BEST, QLearningAgent
from engine.board import Board
from engine.rules import Rules

PATH_POLICY = os.path.join(os.path.dirname(PATH_BEST), "q_policy_best.bin")
_MAGIC = b"AWQPOL1\n"
_HEADER = struct.Struct("<8s32s32sQ")  # magic, source SHA-256, payload SHA-256, count
_SEEDS = 48
_COMB = [[comb(n, k) for k in range(14)] for n in range(_SEEDS + 13)]


def state_key(my_holes, opp_holes, my_score) -> int:
    """Rank a state; the other score follows from the 48-seed total."""
    key = 0
    position = -1
    for index, count in enumerate((*my_holes, *opp_holes, my_score), 1):
        position += count + 1
        key += _COMB[position][index]
    return key


def file_digest(path) -> bytes:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.digest()


def _best_action(my_holes, opp_holes, values):
    """Return (greedy action, first legal action), as QLearningAgent would."""
    board = Board()
    board.holes = [*my_holes, *opp_holes]
    moves = Rules.get_valid_moves(board, 1)
    if not moves:
        return None, None
    return max(moves, key=lambda move: values.get(str(move), 0.0)), moves[0]


def build_policy(source=PATH_BEST, destination=PATH_POLICY) -> int:
    """Write the compact policy of a checkpoint and return its state count."""
    source_digest = file_digest(source)
    with open(source, encoding="utf-8") as stream:
        data = json.load(stream)
    table = QLearningAgent(load_models=False)._validated_checkpoint(data)[0]
    entries = []
    for state, values in table.items():
        mine, other, my_score, opp_score = state.split("|")
        my_holes = [int(n) for n in mine.split(",")]
        opp_holes = [int(n) for n in other.split(",")]
        numbers = (*my_holes, *opp_holes, int(my_score), int(opp_score))
        if len(my_holes) != 6 or len(opp_holes) != 6 or min(numbers) < 0 or sum(numbers) != _SEEDS:
            raise ValueError(f"État impossible dans la Q-table : {state}")
        best, first = _best_action(my_holes, opp_holes, values)
        # An unknown state already plays its first legal move: no need to store it.
        if best != first:
            entries.append((state_key(my_holes, opp_holes, int(my_score)), best))
    entries.sort()
    keys = array("Q", (key for key, _ in entries))
    if sys.byteorder == "big":
        keys.byteswap()
    payload = keys.tobytes() + bytes(action for _, action in entries)
    header = _HEADER.pack(_MAGIC, source_digest, hashlib.sha256(payload).digest(), len(entries))
    parent = os.path.dirname(os.path.abspath(destination))
    with tempfile.NamedTemporaryFile(dir=parent, prefix=".q-table-", suffix=".tmp", delete=False) as stream:
        temporary = stream.name
        stream.write(header + payload)
    try:
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return len(entries)


class QPolicyAgent:
    """Play exactly like a greedy QLearningAgent, in a few megabytes."""

    def __init__(self, path=PATH_POLICY, source=PATH_BEST):
        with open(path, "rb") as stream:
            raw = stream.read()
        if len(raw) < _HEADER.size:
            raise ValueError("Politique Q-Learning incomplète.")
        magic, source_digest, payload_digest, count = _HEADER.unpack_from(raw)
        payload = raw[_HEADER.size:]
        if magic != _MAGIC or len(payload) != 9 * count or hashlib.sha256(payload).digest() != payload_digest:
            raise ValueError("Politique Q-Learning invalide.")
        if os.path.isfile(source) and file_digest(source) != source_digest:
            raise ValueError("Politique Q-Learning plus ancienne que la Q-table.")
        self._keys = array("Q")
        self._keys.frombytes(payload[:8 * count])
        if sys.byteorder == "big":
            self._keys.byteswap()
        self._actions = payload[8 * count:]

    def choose_move(self, game, greedy=True):
        if not greedy:
            raise ValueError("Cette politique ne sert qu'à jouer, pas à apprendre.")
        moves = game.get_valid_moves()
        if not moves:
            return None
        holes = game.board.holes
        if game.current_player == 1:
            offset, key = 0, state_key(holes[:6], holes[6:], game.score_p1)
        else:
            offset, key = 6, state_key(holes[6:], holes[:6], game.score_p2)
        index = bisect_left(self._keys, key)
        if index < len(self._keys) and self._keys[index] == key:
            return self._actions[index] + offset
        return moves[0]


def load_player():
    """Prefer the compact policy; fall back to the full table if it is unusable."""
    try:
        return QPolicyAgent()
    except (OSError, ValueError) as exc:
        print(f"[QLearning] Politique compacte ignoree, chargement de la table complete : {ascii(str(exc))}")
        return QLearningAgent()


if __name__ == "__main__":
    print(f"{build_policy()} positions dans {PATH_POLICY}")
