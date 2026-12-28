"""Benchmark invariants; fixtures are synthetic and never measured results."""
from collections import Counter
import csv
import io
import json
import unittest

from benchmark import run_50 as bench
from benchmark import run_50_v2 as bench_v2


def config():
    return json.loads((bench.ROOT / "benchmark/config_50.json").read_text(encoding="utf-8"))


def config_v2():
    return json.loads((bench_v2.ROOT / "benchmark/config_50_v2.json").read_text(encoding="utf-8"))


class BenchmarkTests(unittest.TestCase):
    def test_schedule_has_exactly_50_unique_games_and_six_balanced_duels(self):
        jobs = bench.make_schedule(config())
        self.assertEqual(len(jobs), 50)
        self.assertEqual(len({j['game_id'] for j in jobs}), 50)
        counts = Counter(j['duel'] for j in jobs)
        self.assertEqual(sorted(counts.values()), [8, 8, 8, 8, 9, 9])

    def test_each_agent_gets_25_games_and_balanced_seats(self):
        jobs = bench.make_schedule(config())
        for agent in bench.AGENTS:
            p1 = sum(j['player1'] == agent for j in jobs)
            p2 = sum(j['player2'] == agent for j in jobs)
            self.assertEqual(p1 + p2, 25)
            self.assertEqual(abs(p1 - p2), 1)

    def test_paired_games_reverse_players_and_share_both_seeds(self):
        pairs = {}
        for job in bench.make_schedule(config()):
            pairs.setdefault(job['pair_id'], []).append(job)
        self.assertEqual(Counter(len(group) for group in pairs.values()), {2: 24, 1: 2})
        for group in pairs.values():
            if len(group) == 2:
                first, second = group
                self.assertEqual((first['player1'], first['player2']), (second['player2'], second['player1']))
                self.assertEqual(first['seed'], second['seed'])
                self.assertEqual(first['opening_seed'], second['opening_seed'])

    def test_schedule_is_deterministic_and_master_seed_changes_only_randomness(self):
        first = bench.make_schedule(config())
        self.assertEqual(first, bench.make_schedule(config()))
        other = config()
        other['master_seed'] += 1
        second = bench.make_schedule(other)
        self.assertNotEqual([j['seed'] for j in first], [j['seed'] for j in second])
        self.assertEqual([j['player1'] for j in first], [j['player1'] for j in second])

    def test_invalid_total_or_extra_duels_cannot_start_an_experiment(self):
        for size in (0, 49, 51, True):
            invalid = config()
            invalid['total_games'] = size
            with self.assertRaises(ValueError):
                bench.make_schedule(invalid)
        invalid = config()
        invalid['extra_duels'] = [['random', 'minimax'], ['random', 'alphabeta']]
        with self.assertRaises(ValueError):
            bench.make_schedule(invalid)

    def test_win_rate_denominator_includes_draws_and_losses(self):
        # Synthetic fixtures test accounting, not agent performance.
        base = {'agent_plies': 3, 'decision_seconds_player1': .01, 'decision_seconds_player2': .02}
        rows = [dict(base, player1='random', player2='minimax', winner='random'),
                dict(base, player1='alphabeta', player2='random', winner='draw')]
        stats = bench.aggregate(rows)
        self.assertEqual((stats['random']['wins'], stats['random']['draws'], stats['random']['losses']), (1, 1, 0))
        self.assertEqual(stats['random']['win_rate'], .5)
        self.assertEqual(stats['random']['win_rate_denominator'], 2)
        self.assertEqual(stats['minimax']['losses'], 1)
        self.assertEqual(sum(s['games'] for s in stats.values()), 4)
        self.assertEqual(sum(s['wins'] for s in stats.values()), 1)
        self.assertEqual(sum(s['losses'] for s in stats.values()), 1)
        self.assertEqual(sum(s['draws'] for s in stats.values()), 2)

    def test_csv_serializes_initial_position_and_all_moves_losslessly(self):
        job = bench.make_schedule(config())[0]
        row = {**job, **{key: 0 for key in bench.FIELDS if key not in job}}
        row.update({key: [] for key in bench.JSON_FIELDS})
        row['initial_position'] = {'board': [4] * 12, 'scores': [0, 0], 'current_player': 1}
        row['moves'] = [0, 6, 1, 7]
        stream = io.StringIO(newline='')
        writer = csv.DictWriter(stream, fieldnames=bench.FIELDS)
        writer.writeheader()
        bench.write_row(writer, row)
        stream.seek(0)
        decoded = next(csv.DictReader(stream))
        self.assertEqual(json.loads(decoded['initial_position']), row['initial_position'])
        self.assertEqual(json.loads(decoded['moves']), row['moves'])

    def test_incomplete_csv_is_refused_before_trace_replay(self):
        with self.assertRaises(ValueError):
            bench.validate_rows([], config())


class BenchmarkV2Tests(unittest.TestCase):
    def test_v2_schedule_has_50_games_across_five_duels_without_mm_vs_ab(self):
        jobs = bench_v2.make_schedule(config_v2())
        self.assertEqual(len(jobs), 50)
        self.assertEqual(len({j['game_id'] for j in jobs}), 50)
        counts = Counter(j['duel'] for j in jobs)
        self.assertEqual(len(counts), 5)
        self.assertEqual(set(counts.values()), {10})
        self.assertNotIn('minimax:alphabeta', counts)
        self.assertNotIn('alphabeta:minimax', counts)

    def test_v2_seats_and_denominators_are_balanced_per_agent(self):
        jobs = bench_v2.make_schedule(config_v2())
        expected = {'random': 30, 'qlearning': 30, 'minimax': 20, 'alphabeta': 20}
        for agent, total in expected.items():
            p1 = sum(j['player1'] == agent for j in jobs)
            p2 = sum(j['player2'] == agent for j in jobs)
            self.assertEqual(p1 + p2, total)
            self.assertEqual(p1, total // 2)
            self.assertEqual(p2, total // 2)

    def test_v2_paired_openings_reverse_players_and_share_seeds(self):
        pairs = {}
        for job in bench_v2.make_schedule(config_v2()):
            pairs.setdefault(job['pair_id'], []).append(job)
        self.assertEqual(len(pairs), 25)
        for first, second in pairs.values():
            self.assertEqual((first['player1'], first['player2']), (second['player2'], second['player1']))
            self.assertEqual(first['seed'], second['seed'])
            self.assertEqual(first['opening_seed'], second['opening_seed'])

    def test_v2_rejects_mm_vs_ab_in_main_tournament_or_wrong_counts(self):
        invalid = config_v2()
        invalid['duels'][-1] = ['minimax', 'alphabeta']
        with self.assertRaises(ValueError):
            bench_v2.check_config(invalid)
        invalid_count = config_v2()
        invalid_count['games_per_duel'] = 8
        with self.assertRaises(ValueError):
            bench_v2.check_config(invalid_count)

    def test_v2_aggregation_uses_per_agent_denominators(self):
        base = {
            'duel': 'random:minimax', 'agent_a': 'random', 'agent_b': 'minimax',
            'plies': 10, 'agent_plies': 6, 'end_reason': 'score',
            'decision_seconds_player1': 0.01, 'decision_seconds_player2': 0.02,
            'nodes_player1': 0, 'nodes_player2': 120,
        }
        rows = [
            dict(base, player1='random', player2='minimax', winner='minimax'),
            dict(base, duel='random:qlearning', agent_a='random', agent_b='qlearning',
                 player1='random', player2='qlearning', winner='draw', nodes_player2=0),
        ]
        stats, duels = bench_v2.aggregate(rows)
        self.assertEqual(stats['random']['games'], 2)
        self.assertEqual(stats['random']['win_rate_denominator'], 2)
        self.assertEqual(stats['minimax']['games'], 1)
        self.assertEqual(stats['minimax']['win_rate'], 1.0)
        self.assertEqual(stats['qlearning']['draws'], 1)
        self.assertEqual(duels['random:minimax']['wins_b'], 1)
        self.assertEqual(duels['random:qlearning']['draws'], 1)

    def test_v2_depth_study_schedule_pairs_distinct_depths(self):
        jobs = bench_v2.make_depth_study_schedule(config_v2())
        self.assertEqual(len(jobs), 20)
        duels = Counter(j['duel'] for j in jobs)
        self.assertEqual(duels, {'minimax_d3:alphabeta_d4': 10, 'minimax_d3:alphabeta_d5': 10})
        for j in jobs:
            self.assertNotEqual(j['depth_player1'], j['depth_player2'])


if __name__ == '__main__':
    unittest.main()
