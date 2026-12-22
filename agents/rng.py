"""Deterministic, isolated random number helpers for Awalé agents and sessions."""

import hashlib
import random
import secrets

MAX_SEED = 2**31 - 1


def validate_seed(seed: int) -> int:
    """Validate that seed is an integer in [0, MAX_SEED] (booleans rejected)."""
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise ValueError(f"La graine doit être un entier entre 0 et {MAX_SEED}.")
    return seed


def generate_seed() -> int:
    """Generate a cryptographically random seed in [0, MAX_SEED]."""
    return secrets.randbelow(MAX_SEED + 1)


def resolve_rng(rng=None, seed=None):
    """Return an isolated RNG when rng or seed is given, or the random module."""
    if rng is not None and seed is not None:
        raise ValueError("Précisez rng ou seed, pas les deux.")
    if rng is not None:
        return rng
    if seed is not None:
        return random.Random(validate_seed(seed))
    return random


def turn_rng(seed: int, plies: int) -> random.Random:
    """Derive a deterministic per-turn RNG from a game seed and ply count."""
    validate_seed(seed)
    if type(plies) is not int or plies < 0:
        raise ValueError("plies doit être un entier positif ou nul.")
    digest = hashlib.sha256(f"{seed}:{plies}".encode("ascii")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))
