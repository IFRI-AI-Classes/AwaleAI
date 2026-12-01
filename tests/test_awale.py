"""Unit tests for AwaleAI engine, agents, and Q-learning."""

import io
import contextlib
import unittest

from engine.board import Board
from engine.rules import Rules
from engine.game import Game
from agents.random.random_agent import random_move
from agents.minimax.minimax import Minimax, SearchState
from agents.alpha_beta.elagage import best_move as alpha_beta_move
from agents.difficulty import choose_move_by_agent
from awale.ai.qlearning import (
    QLearningAgent,
    encode_state,
    encode_action,
    decode_action,
    run_episode,
    evaluate_agent,
)


class TestEngine(unittest.TestCase):
    def test_initial_state(self):
        game = Game()
        self.assertEqual(game.board.holes, [4] * 12)
        self.assertEqual(sum(game.board.holes), 48)
        self.assertEqual(game.score_p1, 0)
        self.assertEqual(game.score_p2, 0)
        self.assertEqual(game.current_player, 1)
        self.assertFalse(game.is_game_over())

    def test_board_copy_is_independent(self):
        b1 = Board()
        b2 = b1.copy()
        b2.holes[0] = 99
        self.assertEqual(b1.holes[0], 4)

    def test_sow_kroo_skips_origin(self):
        board = Board()
        board.holes = [0] * 12
        board.holes[0] = 12
        last_hole = Rules.sow(board, 0)
        self.assertEqual(board.holes[0], 0)
        self.assertEqual(board.holes[1], 2)
        self.assertEqual(last_hole, 1)

    def test_chain_capture(self):
        game = Game()
        game.board.holes = [0, 0, 0, 0, 0, 3, 2, 1, 2, 0, 0, 0]
        game.current_player = 1
        self.assertTrue(game.play_move(5))
        # Hole 5 sows 3 seeds into 6, 7, 8 -> 6:3, 7:2, 8:3 -> all 3 captured (8 seeds)
        self.assertEqual(game.score_p1, 8)
        self.assertEqual(game.board.holes[6:9], [0, 0, 0])
        self.assertEqual(game.current_player, 2)

    def test_nourishing_move_required_when_opponent_empty(self):
        board = Board()
        board.holes = [1, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        # Hole 0 only reaches hole 1; hole 1 reaches holes 2,3,4 -> neither feeds P2?
        # Wait: hole 5 with 2 seeds feeds P2 (6,7), hole 0 with 1 seed does not.
        board.holes = [1, 0, 0, 0, 0, 2, 0, 0, 0, 0, 0, 0]
        self.assertEqual(Rules.get_valid_moves(board, 1), [5])

    def test_game_over_score_majority(self):
        game = Game()
        game.score_p1 = 25
        self.assertTrue(game.is_game_over())
        self.assertEqual(game.get_winner(), 1)

    def test_game_over_blockade_awards_remaining_idempotently(self):
        game = Game()
        game.board.holes = [0, 0, 0, 0, 0, 0, 3, 2, 0, 0, 0, 0]
        game.score_p1 = 20
        game.score_p2 = 23
        game.current_player = 1
        self.assertTrue(game.is_game_over())
        # P1 is blocked -> remaining 5 seeds go to P2 (23 + 5 = 28)
        self.assertEqual(game.get_winner(), 2)
        self.assertEqual(game.get_winner(), 2)
        self.assertEqual(game.score_p2, 23)


class TestAgents(unittest.TestCase):
    def test_random_move_empty_returns_none(self):
        game = Game()
        game.board.holes = [0] * 12
        self.assertIsNone(random_move(game))

    def test_minimax_and_alphabeta_agree_on_optimal_value(self):
        game = Game()
        game.play_move(2)
        game.play_move(8)

        depth = 3
        mv_mm, nodes_mm = Minimax(depth=depth).choose_move(
            game.board, game.current_player, game.score_p1, game.score_p2
        )
        mv_ab, nodes_ab = alpha_beta_move(game, depth=depth)

        mm = Minimax(depth=depth)
        mm._nodes = 0
        root = SearchState(game.board.holes[:], game.score_p1, game.score_p2, game.current_player)
        values = {
            mv: mm.minimax(mm.apply_move(root, mv), depth - 1, game.current_player)[0]
            for mv in mm.legal_moves(root)
        }
        best_val = max(values.values())
        optimal_moves = {mv for mv, v in values.items() if abs(v - best_val) < 1e-9}

        self.assertIn(mv_mm, optimal_moves)
        self.assertIn(mv_ab, optimal_moves)
        self.assertLessEqual(nodes_ab, nodes_mm)

    def test_zero_depth_does_not_hang(self):
        game = Game()
        mv_ab, nodes_ab = alpha_beta_move(game, depth=0)
        self.assertIn(mv_ab, Rules.get_valid_moves(game.board, game.current_player))
        self.assertEqual(nodes_ab, 7)  # 1 root + 6 depth-0 children

        mv_mm, _ = Minimax(depth=0).choose_move(game.board, 1, 0, 0)
        self.assertIsNone(mv_mm)

    def test_difficulty_validation(self):
        game = Game()
        with self.assertRaises(ValueError):
            choose_move_by_agent(game, "unknown_agent")
        with self.assertRaises(ValueError):
            choose_move_by_agent(game, "minimax", depth=99)
        with self.assertRaises(ValueError):
            choose_move_by_agent(game, "alphabeta", depth=0)


class TestQLearning(unittest.TestCase):
    def test_action_encoding_symmetry(self):
        game = Game()
        game.current_player = 1
        self.assertEqual(encode_action(game, 3), 3)
        self.assertEqual(decode_action(game, 3), 3)

        game.current_player = 2
        self.assertEqual(encode_action(game, 9), 3)
        self.assertEqual(decode_action(game, 3), 9)
        self.assertIn("|", encode_state(game))

    def test_run_episode_against_alphabeta_no_invalid_moves(self):
        with contextlib.redirect_stdout(io.StringIO()):
            agent = QLearningAgent()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            winner, _ = run_episode(
                agent,
                lambda g: alpha_beta_move(g, depth=1)[0],
                agent_player=1,
                update_agent=False,
            )
        self.assertNotIn("Coup invalide", buf.getvalue())
        self.assertIn(winner, (1, 2, None))

    def test_evaluate_agent_runs_cleanly(self):
        with contextlib.redirect_stdout(io.StringIO()):
            agent = QLearningAgent()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rate = evaluate_agent(agent, n_eval=8)
        self.assertNotIn("Coup invalide", buf.getvalue())
        self.assertGreaterEqual(rate, 0.0)
        self.assertLessEqual(rate, 1.0)


if __name__ == "__main__":
    unittest.main()
