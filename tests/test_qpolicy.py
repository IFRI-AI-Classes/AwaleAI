import io
import json
import random
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from agents import difficulty
from awale.ai import qpolicy
from awale.ai.qlearning import QLearningAgent, encode_state
from awale.ai.qpolicy import QPolicyAgent, build_policy, file_digest, load_player, state_key
from engine.game import Game


def random_games(count):
    for seed in range(count):
        rng, game = random.Random(seed), Game()
        while not game.is_game_over():
            yield rng, game
            game.play_move(rng.choice(game.get_valid_moves()))


class QPolicyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / 'q_table_best.json'
        self.policy = Path(directory.name) / 'q_policy_best.bin'

    def write_table(self):
        table, rng = {}, random.Random(99)
        for _, game in random_games(8):
            if rng.random() < 0.7:
                # Rounded values create ties; illegal actions must be ignored.
                table[encode_state(game)] = {str(a): round(rng.uniform(-1, 1), 1)
                                             for a in rng.sample(range(6), rng.randint(1, 6))}
        self.source.write_text(json.dumps({'q_table': table}), encoding='utf-8')
        build_policy(self.source, self.policy)
        full = QLearningAgent(load_models=False)
        full.q_table = table
        return full

    def test_moves_match_the_full_table_for_known_and_unknown_states(self):
        full = self.write_table()
        compact = QPolicyAgent(self.policy, self.source)
        known = unknown = 0
        for _, game in random_games(16):
            self.assertEqual(compact.choose_move(game), full.choose_move(game, greedy=True))
            if encode_state(game) in full.q_table:
                known += 1
            else:
                unknown += 1
        self.assertGreater(known, 100)
        self.assertGreater(unknown, 100)

    def test_state_keys_are_unique_and_fit_in_64_bits(self):
        keys = {}
        for _, game in random_games(100):
            state = encode_state(game)
            mine, other, score, _ = state.split('|')
            key = state_key([int(n) for n in mine.split(',')], [int(n) for n in other.split(',')], int(score))
            self.assertEqual(keys.setdefault(key, state), state)
        self.assertLess(state_key([0] * 6, [0] * 6, 48), 2 ** 64)
        self.assertLess(state_key([48, 0, 0, 0, 0, 0], [0] * 6, 0), 2 ** 64)

    def test_stale_corrupt_or_truncated_policy_is_rejected(self):
        self.write_table()
        valid = self.policy.read_bytes()
        for broken in (b'', valid[:20], valid[:-1], valid[:-1] + bytes([valid[-1] ^ 1]), b'X' + valid[1:]):
            with self.subTest(size=len(broken)):
                self.policy.write_bytes(broken)
                with self.assertRaises(ValueError):
                    QPolicyAgent(self.policy, self.source)
        self.policy.write_bytes(valid)
        self.source.write_text('{"q_table": {}}', encoding='utf-8')
        with self.assertRaises(ValueError):
            QPolicyAgent(self.policy, self.source)

    def test_policy_plays_without_the_training_table(self):
        self.write_table()
        self.source.unlink()
        self.assertIn(QPolicyAgent(self.policy, self.source).choose_move(Game()), range(6))

    def test_unusable_policy_falls_back_to_the_full_table(self):
        with patch.object(qpolicy, 'QPolicyAgent', side_effect=ValueError('périmée')), \
                patch.object(qpolicy, 'QLearningAgent', return_value='complet'), redirect_stdout(io.StringIO()):
            self.assertEqual(load_player(), 'complet')

    def test_committed_policy_matches_the_committed_table_and_is_used_to_play(self):
        header = Path(qpolicy.PATH_POLICY).read_bytes()[:40]
        self.assertEqual(header[8:], file_digest(qpolicy.PATH_BEST))
        with patch.object(difficulty, '_qlearning_agent', None):
            self.assertIsInstance(difficulty._get_qlearning_agent(), QPolicyAgent)


if __name__ == '__main__':
    unittest.main()
