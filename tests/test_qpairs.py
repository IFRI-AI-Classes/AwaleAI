import io
import random
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import train_qpairs
from agents.difficulty import choose_move_by_agent
from agents.random.random_agent import random_move
from awale.ai.qpairs import QPairsAgent, match, transitions
from engine.game import Game
from engine.rules import Rules
from tests.test_engine import position


class QPairsAgentTests(unittest.TestCase):
    def test_fast_rules_match_the_engine_on_both_sides(self):
        checked = 0
        for seed in range(150):
            rng, game = random.Random(seed), Game()
            while not game.is_game_over():
                player, holes = game.current_player, game.board.holes
                offset = 0 if player == 1 else 6
                options = transitions(holes[offset:] + holes[:offset])
                self.assertEqual([move + offset for move, _, _ in options], game.get_valid_moves())
                for move, pits, captured in options:
                    board, expected = Rules.simulate_move(game.board, move + offset, player)
                    self.assertEqual(captured, expected)
                    self.assertEqual(pits, board.holes[6 - offset:] + board.holes[:6 - offset])
                    checked += 1
                game.play_move(rng.choice(game.get_valid_moves()))
        self.assertGreater(checked, 10_000)

    def test_an_immediate_win_is_always_played(self):
        # Pit 5 captures 2 seeds and reaches 25, even if the model dislikes the result.
        game = position([1, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0, 5], (23, 17), 1)
        agent = QPairsAgent()
        with patch.object(agent, 'value', side_effect=lambda pits: 100 if sum(pits) < 8 else 0):
            move = agent.choose_move(game)
        game.play_move(move)
        self.assertEqual(game.get_winner(), 1)

    def test_finished_game_has_no_move(self):
        self.assertIsNone(QPairsAgent().choose_move(position([1] * 12, (25, 11), 1)))

    def test_training_is_reproducible_and_beats_random_quickly(self):
        first, second = QPairsAgent(), QPairsAgent()
        first.train(games=60, seed=3)
        second.train(games=60, seed=3)
        self.assertEqual(first.weights, second.weights)
        self.assertEqual(first.games, 60)
        wins, _, losses = match(first.choose_move, lambda game: random_move(game, seed=game.plies), 20)
        self.assertGreater(wins, losses * 2)

    def test_model_roundtrip_and_corruption(self):
        agent = QPairsAgent()
        agent.train(games=3, seed=1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'model.bin'
            agent.save(path)
            loaded = QPairsAgent.load(path)
            self.assertEqual((loaded.weights, loaded.games), (agent.weights, 3))
            raw = path.read_bytes()
            for broken in (b'', raw[:-1], raw[:-1] + bytes([raw[-1] ^ 1]), b'X' + raw[1:]):
                path.write_bytes(broken)
                with self.assertRaises(ValueError):
                    QPairsAgent.load(path)

    def test_invalid_training_parameters_are_rejected(self):
        for arguments in ({}, {'games': 0}, {'seconds': -1}, {'games': 1, 'seconds': 1},
                          {'games': 1, 'alpha': 2}, {'games': 1, 'alpha_end': 0}, {'games': 1, 'epsilon': 2}):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                QPairsAgent().train(**arguments)

    def test_committed_champion_beats_both_random_and_the_tabular_agent(self):
        def player(name):
            return lambda game: choose_move_by_agent(game, name, seed=game.plies)[0]
        for opponent in ('random', 'qlearning'):
            with self.subTest(opponent=opponent):
                wins, _, _ = match(player('qpairs'), player(opponent), 15, seed='test')
                self.assertGreaterEqual(wins, 27)


class TrainingScriptTests(unittest.TestCase):
    def run_script(self, directory, *arguments):
        with redirect_stdout(io.StringIO()):
            return train_qpairs.main(['--model-dir', directory, '--games', '2', '--duel-openings', '1', *arguments])

    def test_training_resumes_and_only_a_clear_winner_replaces_the_champion(self):
        with tempfile.TemporaryDirectory() as directory:
            best, latest = (Path(directory) / f'q_pairs_{name}.bin' for name in ('best', 'latest'))
            self.assertTrue(self.run_script(directory))
            champion = best.read_bytes()
            with patch.object(train_qpairs, 'match', return_value=(109, 0, 91)):
                self.assertFalse(self.run_script(directory))
            self.assertEqual(best.read_bytes(), champion)
            self.assertEqual(QPairsAgent.load(latest).games, 4)
            with patch.object(train_qpairs, 'match', return_value=(110, 0, 90)):
                self.assertTrue(self.run_script(directory))
            self.assertEqual(QPairsAgent.load(best).games, 6)
            with patch.object(train_qpairs, 'match', return_value=(0, 0, 2)):
                self.assertFalse(self.run_script(directory, '--fresh'))
            self.assertEqual(QPairsAgent.load(latest).games, 2)


if __name__ == '__main__':
    unittest.main()
