"""50-game 5-duel benchmark (excluding equal-depth Minimax vs Alpha-Beta),
plus a separate equal-depth efficiency study and a cross-depth study."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.alpha_beta.elagage import best_move as alpha_beta_move
from agents.difficulty import choose_move_by_agent, effective_depth
from agents.minimax.minimax import Minimax
from agents.rng import turn_rng
from awale.ai.qlearning import QLearningAgent
from engine.game import Game

AGENTS = ("random", "minimax", "alphabeta", "qlearning")
LABELS = {
    "random": "Random",
    "minimax": "Minimax",
    "alphabeta": "Alpha-Bêta",
    "qlearning": "Q-Learning",
}
ENDINGS = {"score", "blocage", "repetition", "limite"}
FIELDS = [
    "game_id", "duel", "pair_id", "leg", "agent_a", "agent_b", "player1", "player2",
    "depth_player1", "depth_player2", "winner", "end_reason", "plies", "agent_plies",
    "duration_seconds", "seed", "opening_seed", "initial_position", "opening_moves",
    "moves", "final_board", "final_raw_scores", "final_scores",
    "decision_seconds_player1", "decision_seconds_player2",
    "nodes_player1", "nodes_player2", "position_trace_sha256",
]
JSON_FIELDS = (
    "depth_player1", "depth_player2", "initial_position", "opening_moves",
    "moves", "final_board", "final_raw_scores", "final_scores",
)
INT_FIELDS = ("leg", "plies", "agent_plies", "seed", "opening_seed", "nodes_player1", "nodes_player2")
FLOAT_FIELDS = ("duration_seconds", "decision_seconds_player1", "decision_seconds_player2")
SOURCES = (
    "engine/board.py", "engine/rules.py", "engine/game.py", "agents/rng.py",
    "agents/difficulty.py", "agents/random/random_agent.py", "agents/minimax/minimax.py",
    "agents/alpha_beta/elagage.py", "agents/heuristic/heuristic.py", "awale/ai/qlearning.py",
)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_config(config):
    require(config["total_games"] == 50 and type(config["total_games"]) is int, "Cette expérience exige exactement 50 parties.")
    require(tuple(config["agents"]) == AGENTS, "Les quatre agents et leur ordre doivent être conservés.")
    duels = [tuple(pair) for pair in config["duels"]]
    require(len(duels) == 5, "Ce protocole exige exactement 5 duels.")
    games_per_duel = config["games_per_duel"]
    require(type(games_per_duel) is int and games_per_duel == 10 and games_per_duel % 2 == 0, "Chaque duel exige 10 parties (5 aller-retours).")
    require(len(duels) * games_per_duel == config["total_games"], "Le produit duels * parties par duel doit valoir 50.")
    seen_pairs = set()
    for a, b in duels:
        require(a in AGENTS and b in AGENTS and a != b, "Duel invalide dans la configuration.")
        pair_key = frozenset((a, b))
        require(pair_key != frozenset(("minimax", "alphabeta")), "Le duel Minimax vs Alpha-Bêta est exclu du tournoi principal.")
        require(pair_key not in seen_pairs, "Les duels doivent être distincts.")
        seen_pairs.add(pair_key)
    require(type(config["master_seed"]) is int, "La graine doit être un entier.")
    opening, limit = config["opening_plies"], config["max_plies"]
    require(type(opening) is int and opening >= 0 and opening % 2 == 0, "L'ouverture exige un nombre pair de coups, positif ou nul.")
    require(type(limit) is int and limit > opening, "La limite doit dépasser la longueur de l'ouverture.")
    for agent in ("minimax", "alphabeta"):
        effective_depth(agent, config["depths"][agent])
    eff = config["efficiency"]
    require(type(eff["positions"]) is int and eff["positions"] >= 1, "Le nombre de positions d'efficacité doit être positif.")
    effective_depth("minimax", eff["depth"])
    effective_depth("alphabeta", eff["depth"])
    require(type(eff["seed"]) is int, "La graine d'efficacité doit être un entier.")
    require(type(eff["min_plies"]) is int and type(eff["max_plies"]) is int and 0 <= eff["min_plies"] <= eff["max_plies"], "Plage de demi-coups d'efficacité invalide.")
    ds = config["depth_study"]
    require(type(ds["games_per_matchup"]) is int and ds["games_per_matchup"] >= 2 and ds["games_per_matchup"] % 2 == 0, "Chaque confrontation de profondeur exige un nombre pair positif de parties.")
    require(type(ds["opening_plies"]) is int and ds["opening_plies"] >= 0 and ds["opening_plies"] % 2 == 0, "Ouverture invalide pour l'étude de profondeur.")
    require(type(ds["max_plies"]) is int and ds["max_plies"] > ds["opening_plies"], "Limite invalide pour l'étude de profondeur.")
    require(type(ds["seed"]) is int, "Graine invalide pour l'étude de profondeur.")
    require(isinstance(ds["matchups"], list) and len(ds["matchups"]) >= 1, "Au moins une confrontation de profondeur est requise.")
    for matchup in ds["matchups"]:
        effective_depth("minimax", matchup["minimax_depth"])
        effective_depth("alphabeta", matchup["alphabeta_depth"])
        require(matchup["minimax_depth"] != matchup["alphabeta_depth"], "L'étude de profondeur exige des profondeurs distinctes.")
    q = config["qlearning"]
    require(q["checkpoint"] == "best" and q["greedy"] is True and q["training"] is False, "Q-Learning doit utiliser best en exploitation, sans entraînement.")
    require(len(q["sha256"]) == 64, "Une empreinte du checkpoint est requise.")
    chart = config["chart"]
    require((chart["width_inches"], chart["height_inches"], chart["dpi"]) == (16, 9, 300), "Le graphique doit être en 16:9 à 300 dpi.")
    require(Path(chart["filename"]).name == chart["filename"] and chart["filename"].endswith(".png"), "Un seul nom de fichier PNG est autorisé.")
    require(chr(0x2014) not in canonical(config), "La configuration contient un tiret cadratin interdit.")


def make_schedule(config):
    """5 duels x 10 games (5 paired home/away openings each) = 50 games."""
    check_config(config)
    duels = [tuple(pair) for pair in config["duels"]]
    games_per_duel = config["games_per_duel"]
    pairs_per_duel = games_per_duel // 2
    rng = random.Random(config["master_seed"])
    pair_seeds = {}
    for a, b in duels:
        for pair_index in range(pairs_per_duel):
            pair_seeds[(a, b, pair_index)] = (rng.randrange(2**31), rng.randrange(2**31))
    schedule = []
    for leg_index in range(games_per_duel):
        for a, b in duels:
            opening_seed, seed = pair_seeds[(a, b, leg_index // 2)]
            p1, p2 = (a, b) if leg_index % 2 == 0 else (b, a)
            schedule.append({
                "game_id": f"G{len(schedule) + 1:03d}",
                "duel": f"{a}:{b}",
                "pair_id": f"{a}:{b}:{leg_index // 2 + 1}",
                "leg": leg_index % 2 + 1,
                "agent_a": a,
                "agent_b": b,
                "player1": p1,
                "player2": p2,
                "depth_player1": config["depths"].get(p1),
                "depth_player2": config["depths"].get(p2),
                "seed": seed,
                "opening_seed": opening_seed,
            })
    require(len(schedule) == 50, "Le calendrier ne contient pas 50 parties.")
    return schedule


def make_depth_study_schedule(config):
    """Paired home/away games comparing Minimax and Alpha-Beta at distinct depths."""
    check_config(config)
    ds = config["depth_study"]
    games_per_matchup = ds["games_per_matchup"]
    pairs = games_per_matchup // 2
    rng = random.Random(ds["seed"])
    schedule = []
    for matchup in ds["matchups"]:
        d_mm = matchup["minimax_depth"]
        d_ab = matchup["alphabeta_depth"]
        label = f"minimax_d{d_mm}:alphabeta_d{d_ab}"
        pair_seeds = [(rng.randrange(2**31), rng.randrange(2**31)) for _ in range(pairs)]
        for leg_index in range(games_per_matchup):
            opening_seed, seed = pair_seeds[leg_index // 2]
            if leg_index % 2 == 0:
                p1, p2, d1, d2 = "minimax", "alphabeta", d_mm, d_ab
            else:
                p1, p2, d1, d2 = "alphabeta", "minimax", d_ab, d_mm
            schedule.append({
                "game_id": f"D{len(schedule) + 1:03d}",
                "duel": label,
                "pair_id": f"{label}:{leg_index // 2 + 1}",
                "leg": leg_index % 2 + 1,
                "agent_a": "minimax",
                "agent_b": "alphabeta",
                "player1": p1,
                "player2": p2,
                "depth_player1": d1,
                "depth_player2": d2,
                "seed": seed,
                "opening_seed": opening_seed,
            })
    return schedule


def state_snapshot(game):
    return {
        "board": list(game.board.holes),
        "scores": [game.score_p1, game.score_p2],
        "current_player": game.current_player,
        "plies": game.plies,
        "max_plies": game.max_plies,
    }


def check_conservation(game):
    require(len(game.board.holes) == 12 and all(type(x) is int and x >= 0 for x in game.board.holes), "Plateau invalide.")
    require(sum(game.board.holes) + game.score_p1 + game.score_p2 == 48, "Conservation des 48 graines violée.")


def add_trace(trace, game):
    trace.update((canonical(state_snapshot(game)) + "\n").encode("utf-8"))


def play_one(job, opening_plies, max_plies, q_agent):
    """Play one game with isolated per-turn RNG and full engine validation."""
    started = time.perf_counter()
    game = Game(max_plies=max_plies)
    trace = hashlib.sha256()
    add_trace(trace, game)
    opening_rng = random.Random(job["opening_seed"])
    moves = []
    for _ in range(opening_plies):
        require(not game.is_game_over(), "Ouverture terminale : arrêter l'expérience, sans remplacer une partie.")
        move = opening_rng.choice(game.get_valid_moves())
        require(game.play_move(move), "Coup d'ouverture refusé.")
        moves.append(move)
        check_conservation(game)
        add_trace(trace, game)
    require(not game.is_game_over(), "L'ouverture ne doit pas terminer la partie.")
    initial = state_snapshot(game)
    opening_moves = list(moves)
    decision_times = [0.0, 0.0]
    node_counts = [0, 0]
    while not game.is_game_over():
        player = game.current_player
        agent = job[f"player{player}"]
        depth = job[f"depth_player{player}"]
        legal = game.get_valid_moves()
        decision_start = time.perf_counter()
        if agent == "qlearning":
            move, nodes = q_agent.choose_move(game, greedy=True), None
        else:
            move, nodes = choose_move_by_agent(
                game, agent, depth, rng=turn_rng(job["seed"], game.plies)
            )
        decision_times[player - 1] += time.perf_counter() - decision_start
        if nodes is not None:
            node_counts[player - 1] += nodes
        require(type(move) is int and move in legal, f"Coup illégal : {job['game_id']}, {agent}, {move}.")
        require(game.play_move(move), "Le moteur a refusé un coup validé.")
        moves.append(move)
        check_conservation(game)
        require(game.plies <= max_plies, "La partie a dépassé sa limite.")
        add_trace(trace, game)
    elapsed = time.perf_counter() - started
    reason = game.end_reason()
    require(reason in ENDINGS, "Fin de partie non reconnue.")
    winner_player = game.get_winner()
    require(winner_player in (None, 1, 2), "Gagnant invalide.")
    return {
        **job,
        "winner": job[f"player{winner_player}"] if winner_player else "draw",
        "end_reason": reason,
        "plies": game.plies,
        "agent_plies": game.plies - len(opening_moves),
        "duration_seconds": elapsed,
        "initial_position": initial,
        "opening_moves": opening_moves,
        "moves": moves,
        "final_board": list(game.board.holes),
        "final_raw_scores": [game.score_p1, game.score_p2],
        "final_scores": list(game.final_scores()),
        "decision_seconds_player1": decision_times[0],
        "decision_seconds_player2": decision_times[1],
        "nodes_player1": node_counts[0],
        "nodes_player2": node_counts[1],
        "position_trace_sha256": trace.hexdigest(),
    }


def write_row(writer, row):
    writer.writerow({key: canonical(row[key]) if key in JSON_FIELDS else row[key] for key in FIELDS})


def read_csv(path):
    with Path(path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == FIELDS, "Colonnes CSV inattendues.")
        rows = list(reader)
    for row in rows:
        for key in JSON_FIELDS:
            row[key] = json.loads(row[key])
        for key in INT_FIELDS:
            row[key] = int(row[key])
        for key in FLOAT_FIELDS:
            row[key] = float(row[key])
    return rows


def _replay_and_check(rows, schedule, opening_plies, max_plies):
    require(len(rows) == len(schedule), "Nombre de parties incohérent dans le CSV.")
    require(len({r["game_id"] for r in rows}) == len(schedule), "Identifiants de parties dupliqués.")
    paired = {}
    for row, job in zip(rows, schedule):
        require(all(row[k] == v for k, v in job.items()), f"Calendrier ou graine incohérents : {row['game_id']}.")
        for key in FLOAT_FIELDS:
            require(math.isfinite(row[key]) and row[key] >= 0, "Temps invalide dans le CSV.")
        require(row["duration_seconds"] > 0, "Une durée doit être mesurée.")
        require(row["nodes_player1"] >= 0 and row["nodes_player2"] >= 0, "Compteur de nœuds invalide.")
        require(row["winner"] in (row["player1"], row["player2"], "draw"), "Gagnant étranger au duel.")
        require(row["end_reason"] in ENDINGS, "Motif de fin invalide.")
        game = Game(max_plies=max_plies)
        trace = hashlib.sha256()
        add_trace(trace, game)
        require(len(row["opening_moves"]) == opening_plies, "Longueur d'ouverture incohérente.")
        require(row["moves"][:opening_plies] == row["opening_moves"], "Ouverture absente de la trajectoire.")
        rng = random.Random(row["opening_seed"])
        for index, move in enumerate(row["moves"]):
            require(type(move) is int and move in game.get_valid_moves(), "La trajectoire contient un coup illégal ou postérieur à la fin.")
            if index < opening_plies:
                require(move == rng.choice(game.get_valid_moves()), "L'ouverture ne correspond pas à sa graine.")
            require(game.play_move(move), "Trajectoire refusée par le moteur.")
            check_conservation(game)
            add_trace(trace, game)
            if index + 1 == opening_plies:
                require(state_snapshot(game) == row["initial_position"], "Position initiale incohérente.")
        if opening_plies == 0:
            require(row["initial_position"] == state_snapshot(Game(max_plies=max_plies)), "Position standard incohérente.")
        require(game.is_game_over() and not game.get_valid_moves(), "Partie non terminée.")
        winner = game.get_winner()
        winner_agent = row[f"player{winner}"] if winner else "draw"
        require(row["winner"] == winner_agent and row["end_reason"] == game.end_reason(), "Résultat incompatible avec le moteur.")
        require(row["plies"] == len(row["moves"]) == game.plies, "Nombre de coups incohérent.")
        require(row["agent_plies"] == game.plies - opening_plies, "Nombre de coups des agents incohérent.")
        require(row["final_board"] == game.board.holes and row["final_raw_scores"] == [game.score_p1, game.score_p2], "État final incohérent.")
        require(row["final_scores"] == list(game.final_scores()), "Scores finaux incohérents.")
        require(row["position_trace_sha256"] == trace.hexdigest(), "Empreinte de trajectoire incohérente.")
        previous = paired.setdefault(row["pair_id"], row)
        require(previous["initial_position"] == row["initial_position"] and previous["opening_moves"] == row["opening_moves"], "Ouvertures aller-retour différentes.")


def expected_games_per_agent(config):
    counts = {a: 0 for a in AGENTS}
    for a, b in config["duels"]:
        counts[a] += config["games_per_duel"]
        counts[b] += config["games_per_duel"]
    return counts


def validate_rows(rows, config):
    """Replay recorded main tournament moves only without calling agents."""
    schedule = make_schedule(config)
    _replay_and_check(rows, schedule, config["opening_plies"], config["max_plies"])
    stats, duels = aggregate(rows)
    expected = expected_games_per_agent(config)
    for agent, count in expected.items():
        s = stats[agent]
        require(s["games"] == count, f"Nombre de parties incorrect pour {agent}.")
        require(s["first_player_games"] == s["second_player_games"] == count // 2, f"Déséquilibre premier/second joueur pour {agent}.")
    decisive = sum(r["winner"] != "draw" for r in rows)
    draws = len(rows) - decisive
    require(sum(s["wins"] for s in stats.values()) == sum(s["losses"] for s in stats.values()) == decisive, "Comptes de victoires/défaites incohérents.")
    require(sum(s["draws"] for s in stats.values()) == 2 * draws, "Comptes de nuls incohérents.")
    require(sum(s["games"] for s in stats.values()) == 2 * len(rows), "Total de participations incohérent.")
    return stats, duels


def aggregate(rows):
    stats = {
        a: {
            "wins": 0, "draws": 0, "losses": 0, "games": 0,
            "first_player_games": 0, "second_player_games": 0,
            "decision_seconds": 0.0, "agent_moves": 0, "nodes_explored": 0,
        }
        for a in AGENTS
    }
    duels = {}
    for row in rows:
        d = duels.setdefault(row["duel"], {
            "agent_a": row["agent_a"], "agent_b": row["agent_b"],
            "games": 0, "wins_a": 0, "draws": 0, "wins_b": 0,
            "total_plies": 0, "end_reasons": Counter(),
        })
        d["games"] += 1
        d["total_plies"] += row["plies"]
        d["end_reasons"][row["end_reason"]] += 1
        if row["winner"] == "draw":
            d["draws"] += 1
        elif row["winner"] == row["agent_a"]:
            d["wins_a"] += 1
        else:
            d["wins_b"] += 1

        for seat in (1, 2):
            agent = row[f"player{seat}"]
            s = stats[agent]
            s["games"] += 1
            s["first_player_games" if seat == 1 else "second_player_games"] += 1
            outcome = "draws" if row["winner"] == "draw" else "wins" if row["winner"] == agent else "losses"
            s[outcome] += 1
            s["decision_seconds"] += row[f"decision_seconds_player{seat}"]
            s["nodes_explored"] += row[f"nodes_player{seat}"]
            s["agent_moves"] += (row["agent_plies"] + (1 if seat == 1 else 0)) // 2

    for s in stats.values():
        require(s["games"] == s["wins"] + s["draws"] + s["losses"], "Bilan individuel incohérent.")
        s["win_rate_denominator"] = s["games"]
        s["win_rate"] = s["wins"] / s["games"] if s["games"] else 0.0
        s["draw_rate"] = s["draws"] / s["games"] if s["games"] else 0.0
        s["loss_rate"] = s["losses"] / s["games"] if s["games"] else 0.0
        s["mean_decision_ms"] = 1000 * s["decision_seconds"] / s["agent_moves"] if s["agent_moves"] else None
        s["mean_nodes_per_move"] = s["nodes_explored"] / s["agent_moves"] if (s["agent_moves"] and s["nodes_explored"]) else None

    for d in duels.values():
        d["mean_plies"] = d["total_plies"] / d["games"] if d["games"] else 0.0
        d["end_reasons"] = dict(sorted(d["end_reasons"].items()))
    return stats, duels


def run_efficiency_study(config):
    """Compare Minimax and Alpha-Beta at identical depth and identical per-position RNG."""
    eff = config["efficiency"]
    depth = eff["depth"]
    sample_rng = random.Random(eff["seed"])
    positions = []
    seen = set()
    while len(positions) < eff["positions"]:
        game = Game(max_plies=config["max_plies"])
        target_plies = sample_rng.randint(eff["min_plies"], eff["max_plies"])
        for _ in range(target_plies):
            if game.is_game_over():
                break
            game.play_move(sample_rng.choice(game.get_valid_moves()))
        if not game.is_game_over() and game.position_key() not in seen:
            seen.add(game.position_key())
            positions.append(game)

    same_moves = 0
    mm_nodes_total = ab_nodes_total = 0
    mm_sec_total = ab_sec_total = 0.0
    for idx, game in enumerate(positions):
        t0 = time.perf_counter()
        mm_move, mm_nodes = Minimax(depth=depth, rng=turn_rng(eff["seed"], idx)).choose_move(
            game.board, game.current_player, game.score_p1, game.score_p2, game=game
        )
        mm_sec_total += time.perf_counter() - t0
        mm_nodes_total += mm_nodes

        t1 = time.perf_counter()
        ab_move, ab_nodes = alpha_beta_move(game, depth=depth, rng=turn_rng(eff["seed"], idx))
        ab_sec_total += time.perf_counter() - t1
        ab_nodes_total += ab_nodes

        if mm_move == ab_move:
            same_moves += 1

    n = len(positions)
    mm_mean_nodes = mm_nodes_total / n
    ab_mean_nodes = ab_nodes_total / n
    mm_mean_ms = 1000 * mm_sec_total / n
    ab_mean_ms = 1000 * ab_sec_total / n
    return {
        "positions": n,
        "depth": depth,
        "seed": eff["seed"],
        "same_move_count": same_moves,
        "same_move_rate": same_moves / n,
        "minimax_total_nodes": mm_nodes_total,
        "alphabeta_total_nodes": ab_nodes_total,
        "minimax_mean_nodes": mm_mean_nodes,
        "alphabeta_mean_nodes": ab_mean_nodes,
        "nodes_reduction_pct": 100.0 * (1.0 - ab_nodes_total / mm_nodes_total) if mm_nodes_total else 0.0,
        "minimax_mean_ms": mm_mean_ms,
        "alphabeta_mean_ms": ab_mean_ms,
        "speedup_factor": mm_sec_total / ab_sec_total if ab_sec_total > 0 else None,
    }


def aggregate_depth_study(rows, config):
    by_duel = {}
    for matchup in config["depth_study"]["matchups"]:
        d_mm, d_ab = matchup["minimax_depth"], matchup["alphabeta_depth"]
        key = f"minimax_d{d_mm}:alphabeta_d{d_ab}"
        by_duel[key] = {
            "duel": key,
            "minimax_depth": d_mm,
            "alphabeta_depth": d_ab,
            "games": 0,
            "minimax_wins": 0,
            "draws": 0,
            "alphabeta_wins": 0,
            "minimax_seconds": 0.0,
            "alphabeta_seconds": 0.0,
            "minimax_moves": 0,
            "alphabeta_moves": 0,
            "minimax_nodes": 0,
            "alphabeta_nodes": 0,
            "end_reasons": Counter(),
        }
    for row in rows:
        entry = by_duel[row["duel"]]
        entry["games"] += 1
        entry["end_reasons"][row["end_reason"]] += 1
        if row["winner"] == "draw":
            entry["draws"] += 1
        elif row["winner"] == "minimax":
            entry["minimax_wins"] += 1
        else:
            entry["alphabeta_wins"] += 1
        for seat in (1, 2):
            agent = row[f"player{seat}"]
            moves = (row["agent_plies"] + (1 if seat == 1 else 0)) // 2
            entry[f"{agent}_seconds"] += row[f"decision_seconds_player{seat}"]
            entry[f"{agent}_moves"] += moves
            entry[f"{agent}_nodes"] += row[f"nodes_player{seat}"]

    results = []
    for entry in by_duel.values():
        g = entry["games"]
        results.append({
            "duel": entry["duel"],
            "minimax_depth": entry["minimax_depth"],
            "alphabeta_depth": entry["alphabeta_depth"],
            "games": g,
            "minimax_wins": entry["minimax_wins"],
            "draws": entry["draws"],
            "alphabeta_wins": entry["alphabeta_wins"],
            "minimax_win_rate": entry["minimax_wins"] / g if g else 0.0,
            "alphabeta_win_rate": entry["alphabeta_wins"] / g if g else 0.0,
            "minimax_mean_ms": 1000 * entry["minimax_seconds"] / entry["minimax_moves"] if entry["minimax_moves"] else None,
            "alphabeta_mean_ms": 1000 * entry["alphabeta_seconds"] / entry["alphabeta_moves"] if entry["alphabeta_moves"] else None,
            "minimax_mean_nodes": entry["minimax_nodes"] / entry["minimax_moves"] if entry["minimax_moves"] else None,
            "alphabeta_mean_nodes": entry["alphabeta_nodes"] / entry["alphabeta_moves"] if entry["alphabeta_moves"] else None,
            "end_reasons": dict(sorted(entry["end_reasons"].items())),
        })
    return results


def validate_depth_study_rows(rows, config):
    ds = config["depth_study"]
    schedule = make_depth_study_schedule(config)
    _replay_and_check(rows, schedule, ds["opening_plies"], ds["max_plies"])
    return aggregate_depth_study(rows, config)


def chart_series(stats):
    return {
        a: {
            "wins": stats[a]["wins"],
            "draws": stats[a]["draws"],
            "losses": stats[a]["losses"],
            "games": stats[a]["games"],
            "win_pct": round(100.0 * stats[a]["win_rate"], 4),
            "draw_pct": round(100.0 * stats[a]["draw_rate"], 4),
            "loss_pct": round(100.0 * stats[a]["loss_rate"], 4),
        }
        for a in AGENTS
    }


def render_chart(stats, config, destination, total_episodes=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    colors = config["chart"]["colors"]
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 16,
        "axes.labelcolor": "#173B65",
        "text.color": "#173B65",
    })
    fig, ax = plt.subplots(figsize=(16, 9), dpi=300)
    fig.patch.set_facecolor("#F7FAFE")
    ax.set_facecolor("#F7FAFE")
    fig.subplots_adjust(left=0.085, right=0.965, bottom=0.25, top=0.76)
    fig.text(0.085, 0.925, config["chart"]["title"], fontsize=30, weight="bold")

    depth = config["depths"]
    ep_str = f"{total_episodes:,}".replace(",", " ") + " ép., " if total_episodes is not None else ""
    fig.text(
        0.085, 0.867,
        f"Minimax : prof. {depth['minimax']}  •  Alpha-Bêta : prof. {depth['alphabeta']}  •  Q-Learning : best ({ep_str}sans entraînement)",
        fontsize=15.5, color="#526B86",
    )

    positions = list(range(len(AGENTS)))
    bottom = [0.0] * len(AGENTS)
    for key, rate_key, label in (
        ("wins", "win_rate", "Victoires"),
        ("draws", "draw_rate", "Matchs nuls"),
        ("losses", "loss_rate", "Défaites"),
    ):
        values = [100.0 * stats[a][rate_key] for a in AGENTS]
        bars = ax.bar(positions, values, bottom=bottom, width=0.52, color=colors[key], label=label, linewidth=0)
        for i, (bar, value) in enumerate(zip(bars, values)):
            require(math.isclose(bar.get_height(), value, abs_tol=1e-9) and math.isclose(bar.get_y(), bottom[i], abs_tol=1e-9), "Le graphique ne correspond pas aux données.")
            if value >= 7.0:
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    bottom[i] + value / 2,
                    f"{value:.0f} %",
                    ha="center", va="center",
                    fontsize=16 if value < 14 else 20,
                    weight="bold",
                    color="#173B65" if key == "draws" else "white",
                )
        bottom = [b + v for b, v in zip(bottom, values)]

    require(all(math.isclose(b, 100.0, abs_tol=1e-6) for b in bottom), "Hauteurs totales incohérentes.")
    ax.set_ylim(0, 114)
    ax.set_xlim(-0.7, 3.7)
    ax.set_ylabel("Répartition des résultats", fontsize=18, labelpad=14)
    ax.set_xticks(positions, [LABELS[a] for a in AGENTS], fontsize=20, weight="bold")
    ax.tick_params(axis="x", length=0, pad=16)
    ax.tick_params(axis="y", length=0, labelsize=15, colors="#526B86")
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=0))
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#D9E4F0", linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_visible(False)

    for i, a in enumerate(AGENTS):
        s = stats[a]
        ax.text(i, 103.2, f"{100 * s['win_rate']:.0f} % de victoires", ha="center", fontsize=16, weight="bold")
        ax.text(
            i, -0.155,
            f"V {s['wins']}  •  N {s['draws']}  •  D {s['losses']}  ({s['games']} p.)",
            transform=ax.get_xaxis_transform(), ha="center", fontsize=13.5, color="#526B86",
        )

    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.015), ncol=3, frameon=False, fontsize=17, handlelength=1.25, columnspacing=2)
    fig.text(
        0.085, 0.092,
        "50 parties uniques  •  5 duels de 10 parties (sans Minimax vs Alpha-Bêta)  •  30 parties Random/Q-Learning, 20 Minimax/Alpha-Bêta",
        fontsize=14.2, color="#173B65",
    )
    fig.text(
        0.085, 0.045,
        "Départs alternés, ouvertures appariées, graines par tour et triple répétition tranchée au score. Limite de 500 demi-coups : nul.",
        fontsize=13, color="#526B86",
    )

    payload = canonical(chart_series(stats))
    fig.savefig(
        destination,
        dpi=300,
        facecolor=fig.get_facecolor(),
        metadata={"Title": config["chart"]["title"], "Description": payload, "Software": f"Matplotlib {matplotlib.__version__}"},
    )
    plt.close(fig)


def verify_outputs(output, config, metadata):
    from PIL import Image

    rows = read_csv(output / "games.csv")
    stats, duels = validate_rows(rows, config)
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    require(summary["agents"] == stats, "Résumé des agents différent de l'agrégation CSV.")
    require(summary["duels"] == duels, "Résumé des duels différent de l'agrégation CSV.")
    require(summary["unique_games"] == 50, "Résumé de taille incorrecte.")
    require(summary["csv_sha256"] == digest(output / "games.csv"), "Empreinte CSV différente du résumé.")

    depth_rows = read_csv(output / "depth_study_games.csv")
    depth_stats = validate_depth_study_rows(depth_rows, config)
    depth_json = json.loads((output / "depth_study.json").read_text(encoding="utf-8"))
    require(depth_json["matchups"] == depth_stats, "Résumé de l'étude de profondeur différent du CSV.")
    require(depth_json["csv_sha256"] == digest(output / "depth_study_games.csv"), "Empreinte CSV de l'étude de profondeur incohérente.")

    eff_json = json.loads((output / "efficiency.json").read_text(encoding="utf-8"))
    require(eff_json["positions"] == config["efficiency"]["positions"], "Nombre de positions d'efficacité incohérent.")

    for source, expected in metadata["source_sha256"].items():
        require(digest(ROOT / source) == expected, f"Source modifiée depuis l'expérience : {source}.")
    for model, expected in metadata["model_files_sha256"].items():
        require(digest(ROOT / model) == expected, f"Modèle modifié depuis l'expérience : {model}.")

    image_path = output / config["chart"]["filename"]
    with Image.open(image_path) as image:
        require(image.format == "PNG" and image.size == (4800, 2700), "Format du PNG incorrect.")
        require(json.loads(image.info["Description"]) == chart_series(stats), "Données du PNG différentes du CSV.")
    require(len(list(output.glob("*.png"))) == 1, "Un seul graphique final PNG est autorisé.")

    verification = {
        "unique_games": 50,
        "agent_participations": 100,
        "depth_study_games": len(depth_rows),
        "efficiency_positions": eff_json["positions"],
        "all_games_terminal": True,
        "all_recorded_moves_legal": True,
        "seed_conservation_checked_after_every_move": True,
        "paired_openings_identical": True,
        "csv_summary_chart_agree": True,
        "sources_and_models_unchanged": True,
        "chart_dimensions": [4800, 2700],
        "csv_sha256": digest(output / "games.csv"),
        "depth_study_csv_sha256": digest(output / "depth_study_games.csv"),
        "png_sha256": digest(image_path),
    }
    write_json(output / "verification.json", verification)
    return stats, duels, eff_json, depth_stats


def report_markdown(rows, stats, duels, efficiency, depth_stats, config, metadata):
    lines = [
        "# Benchmark des agents IA : 50 parties (5 duels)",
        "",
        "Résultats mesurés localement avec le moteur actualisé (triple répétition tranchée au score, limite de 500 demi-coups en nul, départage aléatoire isolé à la racine par graine de tour).",
        "",
        "## 1. Tournoi principal (50 parties, sans Minimax vs Alpha-Bêta)",
        "",
        "À profondeur et graine égales, Minimax et Alpha-Bêta choisissent les mêmes coups. Le tournoi principal retire donc leur face-à-face direct et compare Random et Q-Learning entre eux puis face à Minimax et Alpha-Bêta (10 parties par duel, 5 ouvertures aller-retour).",
        "",
        "| Agent | Victoires | Matchs nuls | Défaites | Parties | Taux de victoire | Premier / second joueur | Temps moy. / coup | Nœuds moy. / coup |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for a in AGENTS:
        s = stats[a]
        ms = f"{s['mean_decision_ms']:.2f} ms" if s["mean_decision_ms"] is not None else "n/a"
        nodes = f"{s['mean_nodes_per_move']:.1f}" if s["mean_nodes_per_move"] is not None else "n/a"
        lines.append(
            f"| {LABELS[a]} | {s['wins']} | {s['draws']} | {s['losses']} | {s['games']} | "
            f"{100 * s['win_rate']:.1f} % | {s['first_player_games']} / {s['second_player_games']} | {ms} | {nodes} |"
        )

    lines += [
        "",
        "Le taux de victoire utilise le nombre total de parties disputées par chaque agent (30 pour Random et Q-Learning, 20 pour Minimax et Alpha-Bêta), matchs nuls et défaites inclus.",
        "",
        "### Détail des 5 duels",
        "",
        "| Duel | Victoires A | Nuls | Victoires B | Coups moy. | Motifs de fin |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for key, d in duels.items():
        lines.append(
            f"| {LABELS[d['agent_a']]} vs {LABELS[d['agent_b']]} | {d['wins_a']} | {d['draws']} | {d['wins_b']} | "
            f"{d['mean_plies']:.1f} | `{canonical(d['end_reasons'])}` |"
        )

    reasons = Counter(r["end_reason"] for r in rows)
    total_seconds = sum(r["duration_seconds"] for r in rows)
    lines += [
        "",
        f"Durée cumulée mesurée des 50 parties : {total_seconds:.3f} s. Motifs de fin : `{canonical(dict(sorted(reasons.items())))}`.",
        "",
        "## 2. Efficacité : Minimax vs Alpha-Bêta à profondeur égale",
        "",
        f"Comparaison séparée sur **{efficiency['positions']} positions** distinctes de milieu de partie, à profondeur **{efficiency['depth']}** avec la même graine par position (`seed={efficiency['seed']}`).",
        "",
        "| Mesure | Minimax | Alpha-Bêta | Écart |",
        "| --- | ---: | ---: | ---: |",
        f"| Nœuds moyens par coup | {efficiency['minimax_mean_nodes']:.1f} | {efficiency['alphabeta_mean_nodes']:.1f} | -{efficiency['nodes_reduction_pct']:.1f} % |",
        f"| Temps moyen par coup | {efficiency['minimax_mean_ms']:.2f} ms | {efficiency['alphabeta_mean_ms']:.2f} ms | {efficiency['speedup_factor']:.2f}x plus rapide |",
        f"| Accord exact sur le coup choisi | {efficiency['same_move_count']} / {efficiency['positions']} | {100 * efficiency['same_move_rate']:.1f} % | identiques |",
        "",
        "## 3. Étude exploratoire de l'effet de la profondeur (Minimax vs Alpha-Bêta)",
        "",
        f"Confrontations séparées hors tournoi principal ({config['depth_study']['games_per_matchup']} parties appariées aller-retour par niveau, `seed={config['depth_study']['seed']}`), pour mesurer l'apport des profondeurs supplémentaires rendues accessibles par l'élagage Alpha-Bêta.",
        "",
        "| Confrontation | Victoires Minimax | Nuls | Victoires Alpha-Bêta | Temps moy. MM / AB | Nœuds moy. MM / AB | Motifs de fin |",
        "| --- | ---: | ---: | ---: | --- | --- | --- |",
    ]
    for m in depth_stats:
        mm_ms = f"{m['minimax_mean_ms']:.2f} ms" if m["minimax_mean_ms"] is not None else "n/a"
        ab_ms = f"{m['alphabeta_mean_ms']:.2f} ms" if m["alphabeta_mean_ms"] is not None else "n/a"
        mm_n = f"{m['minimax_mean_nodes']:.1f}" if m["minimax_mean_nodes"] is not None else "n/a"
        ab_n = f"{m['alphabeta_mean_nodes']:.1f}" if m["alphabeta_mean_nodes"] is not None else "n/a"
        lines.append(
            f"| Minimax prof. {m['minimax_depth']} vs Alpha-Bêta prof. {m['alphabeta_depth']} | "
            f"{m['minimax_wins']} | {m['draws']} | {m['alphabeta_wins']} | "
            f"{mm_ms} / {ab_ms} | {mm_n} / {ab_n} | `{canonical(m['end_reasons'])}` |"
        )

    lines += [
        "",
        "## 4. Protocole et Q-Learning",
        "",
        f"Graine maîtresse du tournoi : `{config['master_seed']}`. Ouvertures : {config['opening_plies']} demi-coups légaux tirés avec une graine fixe. Chaque paire aller-retour partage la même ouverture et la même graine de décisions par tour (`turn_rng(seed, game.plies)`), en inversant premier et second joueur.",
        f"Règles moteur : seuil de 25 graines, blocage avec attribution des graines restantes, triple répétition tranchée au score sans compter les graines restantes, limite de {config['max_plies']} demi-coups déclarée nulle.",
        f"Checkpoint Q-Learning chargé exactement : `{metadata['qlearning']['path']}` (SHA-256 : `{metadata['qlearning']['sha256']}`).",
        f"États de la table : {metadata['qlearning']['states']} ; épisodes dans le checkpoint : {metadata['qlearning']['total_episodes_in_checkpoint']}. Politique d'exploitation (`greedy=True`), aucune mise à jour de la Q-table.",
        "",
        "## 5. Vérifications et limites",
        "",
        "Les 50 parties du tournoi principal et les 20 parties de l'étude de profondeur sont relues depuis leurs CSV et rejouées intégralement avec le moteur (sans rappeler les agents) : légalité de chaque coup, conservation des 48 graines, ouvertures appariées, scores, gagnants, motifs de fin et empreintes de trajectoires sont vérifiés. Les données intégrées au PNG 4800 x 2700 sont contrôlées face au CSV (`verification.json`).",
        "Limites : 10 parties par duel restent un échantillon exploratoire ; les paires aller-retour ne sont pas des observations indépendantes ; Random et Q-Learning disputent 30 parties contre 20 pour Minimax et Alpha-Bêta (d'où la normalisation en pourcentage sur le graphique). Les temps dépendent de la machine et de la charge système.",
        "",
        "## Artefacts",
        "",
        "`games.csv`, `summary.json`, `efficiency.json`, `depth_study_games.csv`, `depth_study.json`, `run_metadata.json`, `verification.json`, `summary.md` et `benchmark_50.png` (4800 x 2700, 16:9, 300 dpi).",
        "",
    ]
    return "\n".join(lines)


def run(config, output):
    check_config(config)
    schedule = make_schedule(config)
    require(not output.exists() or not any(output.iterdir()), "Le dossier de résultats doit être vide. Utilisez --output pour une nouvelle exécution.")
    model = (ROOT / config["qlearning"]["path"]).resolve()
    require(model.is_file() and digest(model) == config["qlearning"]["sha256"], "Checkpoint absent ou empreinte différente de la configuration.")

    q_agent = QLearningAgent(checkpoint="best", model_dir=model.parent)
    require(q_agent.loaded_path is not None and Path(q_agent.loaded_path).resolve() == model, "Le checkpoint demandé n'a pas été chargé exactement.")
    table_before = hashlib.sha256(canonical(q_agent.q_table).encode("utf-8")).hexdigest()
    model_hashes = {f"models/{name}": digest(ROOT / "models" / name) for name in ("q_table_best.json", "q_table_latest.json")}

    metadata = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "config": config,
        "config_sha256": hashlib.sha256(canonical(config).encode("utf-8")).hexdigest(),
        "source_sha256": {source: digest(ROOT / source) for source in SOURCES},
        "model_files_sha256": model_hashes,
        "benchmark_script_sha256": digest(Path(__file__)),
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "git_branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
        "qlearning": {
            "path": config["qlearning"]["path"],
            "sha256": digest(model),
            "states": len(q_agent.q_table),
            "greedy": True,
            "training": False,
            "loaded_alpha": q_agent.alpha,
            "loaded_gamma": q_agent.gamma,
            "loaded_epsilon": q_agent.epsilon,
            "epsilon_applied_to_decisions": 0.0,
            "total_episodes_in_checkpoint": q_agent.total_episodes,
        },
        "rng_protocol": "Independent opening RNG; per-turn deterministic turn_rng(seed, game.plies) passed explicitly to agents; sequential execution.",
    }
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "run_metadata.json", metadata)

    rows = []
    with (output / "games.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for job in schedule:
            row = play_one(job, config["opening_plies"], config["max_plies"], q_agent)
            rows.append(row)
            write_row(writer, row)
            stream.flush()
            print(
                f"{len(rows):02d}/50 {LABELS[row['player1']]} / {LABELS[row['player2']]} : "
                f"{LABELS.get(row['winner'], 'Match nul')} ({row['end_reason']}), {row['plies']} coups, {row['duration_seconds']:.3f} s",
                flush=True,
            )

    require(hashlib.sha256(canonical(q_agent.q_table).encode("utf-8")).hexdigest() == table_before, "La Q-table a changé pendant l'expérience.")

    print("Running equal-depth Minimax vs Alpha-Beta efficiency study...", flush=True)
    efficiency = run_efficiency_study(config)
    write_json(output / "efficiency.json", efficiency)
    print(
        f"EFFICIENCY: {efficiency['same_move_count']}/{efficiency['positions']} exact move agreement, "
        f"-{efficiency['nodes_reduction_pct']:.1f}% nodes, {efficiency['speedup_factor']:.2f}x speedup",
        flush=True,
    )

    print("Running exploratory depth-effect study (Minimax vs Alpha-Beta)...", flush=True)
    ds = config["depth_study"]
    depth_schedule = make_depth_study_schedule(config)
    depth_rows = []
    with (output / "depth_study_games.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for job in depth_schedule:
            row = play_one(job, ds["opening_plies"], ds["max_plies"], q_agent)
            depth_rows.append(row)
            write_row(writer, row)
            stream.flush()
            print(
                f"D{len(depth_rows):02d}/{len(depth_schedule)} {row['duel']} ({LABELS[row['player1']]} vs {LABELS[row['player2']]}) : "
                f"{LABELS.get(row['winner'], 'Match nul')} ({row['end_reason']}), {row['plies']} coups, {row['duration_seconds']:.3f} s",
                flush=True,
            )

    persisted_depth = read_csv(output / "depth_study_games.csv")
    depth_stats = validate_depth_study_rows(persisted_depth, config)
    write_json(output / "depth_study.json", {
        "total_games": len(persisted_depth),
        "matchups": depth_stats,
        "csv_sha256": digest(output / "depth_study_games.csv"),
    })

    metadata["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    metadata["completed_games"] = len(rows)
    metadata["depth_study_games"] = len(depth_rows)
    write_json(output / "run_metadata.json", metadata)

    persisted = read_csv(output / "games.csv")
    stats, duels = validate_rows(persisted, config)
    summary = {
        "unique_games": 50,
        "agents": stats,
        "duels": duels,
        "end_reasons": dict(sorted(Counter(r["end_reason"] for r in persisted).items())),
        "csv_sha256": digest(output / "games.csv"),
        "total_game_duration_seconds": sum(r["duration_seconds"] for r in persisted),
    }
    write_json(output / "summary.json", summary)

    render_chart(stats, config, output / config["chart"]["filename"], total_episodes=q_agent.total_episodes)
    verify_outputs(output, config, metadata)
    (output / "summary.md").write_text(
        report_markdown(persisted, stats, duels, efficiency, depth_stats, config, metadata),
        encoding="utf-8",
    )
    print(f"VERIFIED: 50 parties (5 duels), efficacité 100 positions, étude profondeur {len(depth_rows)} parties. {output}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Benchmark v2 : 50 parties (5 duels), efficacité et effet de profondeur.")
    parser.add_argument("--config", type=Path, default=ROOT / "benchmark/config_50_v2.json")
    parser.add_argument("--output", type=Path, help="Nouveau dossier vide de résultats.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true", help="Vérifier les CSV, résumés et PNG sans rejouer les agents.")
    mode.add_argument("--render-only", action="store_true", help="Recréer uniquement le PNG depuis le CSV existant.")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    check_config(config)
    output = (args.output or ROOT / config["output_directory"]).resolve()
    if args.verify_only or args.render_only:
        metadata = json.loads((output / "run_metadata.json").read_text(encoding="utf-8"))
        require(metadata["config"] == config, "La configuration diffère de celle de l'exécution.")
        if args.render_only:
            stats, _ = validate_rows(read_csv(output / "games.csv"), config)
            summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
            require(summary["agents"] == stats, "Le résumé doit correspondre au CSV avant export.")
            render_chart(
                stats, config, output / config["chart"]["filename"],
                total_episodes=metadata["qlearning"].get("total_episodes_in_checkpoint"),
            )
        verify_outputs(output, config, metadata)
        print("VERIFIED: résultats enregistrés et cohérents, aucune confrontation supplémentaire.")
    else:
        run(config, output)


if __name__ == "__main__":
    main()
