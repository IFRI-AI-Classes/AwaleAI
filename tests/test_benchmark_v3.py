"""Benchmark v3 invariants, plus a check of the published results."""
from collections import Counter
import copy
import json
import unittest

from benchmark import run_50_v2 as v2
from benchmark import run_v3 as v3


def config():
    return json.loads((v3.ROOT / "benchmark/config_v3.json").read_text(encoding="utf-8"))


class BenchmarkV3Tests(unittest.TestCase):
    def test_schedule_covers_every_pair_except_minimax_vs_alphabeta(self):
        jobs = v3.make_schedule(config())
        duels = Counter(frozenset((j["player1"], j["player2"])) for j in jobs)
        self.assertEqual(len(jobs), 1800)
        self.assertEqual(len({j["game_id"] for j in jobs}), 1800)
        self.assertEqual((len(duels), set(duels.values())), (9, {200}))
        self.assertNotIn(frozenset(("minimax", "alphabeta")), duels)
        for agent, games in (("random", 800), ("qlearning", 800), ("qpairs", 800), ("minimax", 600), ("alphabeta", 600)):
            self.assertEqual(sum(j["player1"] == agent for j in jobs), games // 2)
            self.assertEqual(sum(j["player2"] == agent for j in jobs), games // 2)

    def test_paired_games_swap_players_and_share_seeds(self):
        pairs = {}
        for job in v3.make_schedule(config()):
            pairs.setdefault(job["pair_id"], []).append(job)
        self.assertEqual(len(pairs), 900)
        for first, second in pairs.values():
            self.assertEqual((first["player1"], first["player2"]), (second["player2"], second["player1"]))
            self.assertEqual((first["seed"], first["opening_seed"]), (second["seed"], second["opening_seed"]))

    def test_invalid_configurations_are_rejected(self):
        for key, value in (("total_games", 100), ("games_per_duel", 199), ("agents", ["random"]),
                           ("excluded_duel", ["random", "minimax"]), ("depths", {"minimax": 3, "alphabeta": 4})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                v3.check_config({**config(), key: value})

    def test_published_results_replay_and_match_their_summary(self):
        output = v3.ROOT / config()["output_directory"]
        rows = v2.read_csv(output / "games.csv")
        stats, versus = v3.validate_rows(rows, config())
        summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary, {"agents": stats, "versus": versus, "csv_sha256": v3.digest(output / "games.csv")})
        self.assertEqual(sum(s["wins"] for s in stats.values()), sum(s["losses"] for s in stats.values()))
        for a in v3.AGENTS:
            for b, result in versus[a].items():
                self.assertEqual((result["wins"], result["draws"]), (versus[b][a]["losses"], versus[b][a]["draws"]))
        tampered = copy.deepcopy(rows)
        tampered[0]["winner"] = "draw" if tampered[0]["winner"] != "draw" else tampered[0]["player1"]
        with self.assertRaises(ValueError):
            v3.validate_rows(tampered, config())


if __name__ == "__main__":
    unittest.main()
