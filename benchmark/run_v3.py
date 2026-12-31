"""Five-agent benchmark: 9 duels of 200 paired games, adding the evolving Q-learning.

Games are played, recorded and replayed by the v2 functions, which stay unchanged.
Equal-depth Minimax vs Alpha-Beta is excluded: both choose the same moves.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from itertools import combinations
import json
from pathlib import Path
import platform
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from awale.ai.qpairs import QPairsAgent
from awale.ai.qpolicy import QPolicyAgent
from benchmark import run_50_v2 as v2
from benchmark.run_50_v2 import canonical, digest, require, write_json

AGENTS = ("random", "qlearning", "qpairs", "minimax", "alphabeta")
LABELS = {**v2.LABELS, "qpairs": "Q-Learning évolutif"}
SOURCES = (*v2.SOURCES, "awale/ai/qpolicy.py", "awale/ai/qpairs.py")


def duels_of(config):
    excluded = frozenset(config["excluded_duel"])
    return [pair for pair in combinations(config["agents"], 2) if frozenset(pair) != excluded]


def check_config(config):
    require(tuple(config["agents"]) == AGENTS, "Les cinq agents et leur ordre doivent être conservés.")
    require(set(config["excluded_duel"]) == {"minimax", "alphabeta"}, "Seul le duel Minimax vs Alpha-Bêta est exclu.")
    games = config["games_per_duel"]
    require(type(games) is int and games > 0 and games % 2 == 0, "Chaque duel exige un nombre pair de parties.")
    require(len(duels_of(config)) * games == config["total_games"], "Le total ne correspond pas aux duels.")
    require(type(config["master_seed"]) is int, "La graine doit être un entier.")
    opening, limit = config["opening_plies"], config["max_plies"]
    require(type(opening) is int and opening >= 0 and opening % 2 == 0 and type(limit) is int and limit > opening, "Ouverture ou limite invalide.")
    require(config["depths"]["minimax"] == config["depths"]["alphabeta"], "Le duel n'est exclu qu'à profondeur égale.")
    for agent, depth in config["depths"].items():
        v2.effective_depth(agent, depth)
    require(Path(config["chart"]["filename"]).name == config["chart"]["filename"], "Nom de graphique invalide.")


def make_schedule(config):
    """Each opening is played twice, with the players swapped and the same seeds."""
    check_config(config)
    rng, schedule = random.Random(config["master_seed"]), []
    for a, b in duels_of(config):
        for pair in range(1, config["games_per_duel"] // 2 + 1):
            opening_seed, seed = rng.randrange(2**31), rng.randrange(2**31)
            for leg, (first, second) in enumerate(((a, b), (b, a)), 1):
                schedule.append({
                    "game_id": f"G{len(schedule) + 1:03d}", "duel": f"{a}:{b}", "pair_id": f"{a}:{b}:{pair}",
                    "leg": leg, "agent_a": a, "agent_b": b, "player1": first, "player2": second,
                    "depth_player1": config["depths"].get(first), "depth_player2": config["depths"].get(second),
                    "seed": seed, "opening_seed": opening_seed,
                })
    return schedule


def aggregate(rows):
    """Return per-agent results and results[agent][opponent] = wins, draws, losses."""
    stats = {a: {"wins": 0, "draws": 0, "losses": 0, "games": 0, "seconds": 0.0, "moves": 0} for a in AGENTS}
    versus = {a: {} for a in AGENTS}
    for row in rows:
        for seat in (1, 2):
            agent, opponent = row[f"player{seat}"], row[f"player{3 - seat}"]
            outcome = "draws" if row["winner"] == "draw" else "wins" if row["winner"] == agent else "losses"
            pair = versus[agent].setdefault(opponent, {"wins": 0, "draws": 0, "losses": 0})
            pair[outcome] += 1
            stats[agent][outcome] += 1
            stats[agent]["games"] += 1
            stats[agent]["seconds"] += row[f"decision_seconds_player{seat}"]
            stats[agent]["moves"] += (row["agent_plies"] + (seat == 1)) // 2
    for s in stats.values():
        s["win_rate"] = s["wins"] / s["games"] if s["games"] else 0.0
        s["mean_decision_ms"] = 1000 * s["seconds"] / s["moves"] if s["moves"] else None
    return stats, versus


def validate_rows(rows, config):
    """Replay every recorded move with the engine, without calling the agents."""
    v2._replay_and_check(rows, make_schedule(config), config["opening_plies"], config["max_plies"])
    return aggregate(rows)


def chart_data(stats, versus):
    return {
        "results": {a: [stats[a][k] for k in ("wins", "draws", "losses")] for a in AGENTS},
        "win_pct": {a: {b: round(100 * r["wins"] / sum(r.values()), 2) for b, r in versus[a].items()} for a in AGENTS},
    }


def render_chart(stats, versus, config, destination):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    ink, muted, surface = "#173B65", "#526B86", "#F7FAFE"
    colors, data = config["chart"]["colors"], chart_data(stats, versus)
    names = [LABELS[a].replace("Q-Learning évolutif", "Q-Learning\névolutif") for a in AGENTS]
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": ink})
    fig = plt.figure(figsize=(16, 9), dpi=300, facecolor=surface)
    fig.text(0.045, 0.925, config["chart"]["title"], fontsize=29, weight="bold")
    fig.text(0.045, 0.875, f"Minimax et Alpha-Bêta : profondeur {config['depths']['minimax']}  •  les deux Q-Learning jouent sans recherche",
             fontsize=15.5, color=muted)

    # Left: overall results of each agent.
    bars = fig.add_axes([0.135, 0.15, 0.335, 0.555], facecolor=surface)
    left = [0.0] * len(AGENTS)
    for index, (key, label) in enumerate((("wins", "Victoires"), ("draws", "Nuls"), ("losses", "Défaites"))):
        values = [100 * data["results"][a][index] / stats[a]["games"] for a in AGENTS]
        bars.barh(range(len(AGENTS)), values, left=left, height=0.5, color=colors[key], label=label, edgecolor=surface, linewidth=1.5)
        for row, value in enumerate(values):
            if value >= 8:
                bars.text(left[row] + value / 2, row, f"{value:.0f} %", ha="center", va="center", fontsize=15 if value >= 14 else 12, weight="bold",
                          color=ink if key == "draws" else "white")
        left = [x + v for x, v in zip(left, values)]
    for row, agent in enumerate(AGENTS):
        wins, draws, losses = data["results"][agent]
        bars.text(0, row + 0.41, f"V {wins}  •  N {draws}  •  D {losses}  ({stats[agent]['games']} parties)", fontsize=11.5, color=muted, va="center")
    bars.set(xlim=(0, 100), ylim=(len(AGENTS) - 0.35, -0.45), xticks=[])
    bars.set_yticks(range(len(AGENTS)), names, fontsize=15, weight="bold", color=ink)
    bars.tick_params(length=0, pad=10)
    fig.text(0.045, 0.80, "Bilan de chaque agent", fontsize=19, weight="bold")
    bars.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncol=3, frameon=False, fontsize=13.5, handlelength=1.1, columnspacing=1.6)

    # Right: who beats whom. This is the fair comparison, opponent by opponent.
    grid = fig.add_axes([0.61, 0.15, 0.36, 0.555], facecolor=surface)
    scale = LinearSegmentedColormap.from_list("wins", ["#E3ECFA", colors["wins"]])
    for y, agent in enumerate(AGENTS):
        for x, opponent in enumerate(AGENTS):
            percent = data["win_pct"][agent].get(opponent)
            face = "#EDF1F6" if percent is None else scale(percent / 100)
            grid.add_patch(plt.Rectangle((x - 0.485, y - 0.475), 0.97, 0.95, color=face, linewidth=0))
            text = f"{percent:.0f} %" if percent is not None else "" if agent == opponent else "exclu"
            grid.text(x, y, text, ha="center", va="center", fontsize=17 if percent is not None else 12,
                      weight="bold" if percent is not None else "normal",
                      color=muted if percent is None else "white" if percent >= 65 else ink)
    grid.set(xlim=(-0.5, 4.5), ylim=(4.5, -0.5))
    grid.set_xticks(range(5), names, fontsize=11.5, color=ink)
    grid.set_yticks(range(5), names, fontsize=12.5, weight="bold", color=ink)
    grid.xaxis.tick_top()
    grid.tick_params(length=0, pad=7)
    fig.text(0.525, 0.80, "Victoires de la ligne contre la colonne", fontsize=19, weight="bold")
    for axes in (bars, grid):
        for spine in axes.spines.values():
            spine.set_visible(False)

    fig.text(0.045, 0.083, f"{config['games_per_duel']} parties par duel, départs alternés et ouvertures appariées. Minimax vs Alpha-Bêta est exclu : à profondeur égale, ils jouent les mêmes coups.",
             fontsize=12.8)
    fig.text(0.045, 0.045, "Les bilans ne portent donc pas sur les mêmes adversaires : comparer les agents avec le tableau de droite.", fontsize=12.8, color=muted)
    fig.savefig(destination, dpi=300, facecolor=surface,
                metadata={"Title": config["chart"]["title"], "Description": canonical(data), "Software": f"Matplotlib {matplotlib.__version__}"})
    plt.close(fig)


def report_markdown(rows, stats, versus, config, metadata):
    lines = [
        f"# Benchmark v3 : cinq agents, {config['total_games']} parties", "",
        f"{len(duels_of(config))} duels de {config['games_per_duel']} parties, ouvertures de {config['opening_plies']} demi-coups jouées des deux côtés, "
        f"graine maîtresse `{config['master_seed']}`. Minimax et Alpha-Bêta cherchent à profondeur {config['depths']['minimax']}. "
        "Leur face-à-face est exclu, car ils choisissent les mêmes coups à profondeur et graine égales.", "",
        "## Bilan de chaque agent", "",
        "| Agent | Victoires | Nuls | Défaites | Parties | Taux de victoire | Temps moyen par coup |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for a in AGENTS:
        s = stats[a]
        lines.append(f"| {LABELS[a]} | {s['wins']} | {s['draws']} | {s['losses']} | {s['games']} | {100 * s['win_rate']:.1f} % | {s['mean_decision_ms']:.2f} ms |")
    lines += ["", "Minimax et Alpha-Bêta ont trois adversaires, les autres en ont quatre : ces taux ne se comparent pas directement.", "",
              "## Détail des duels", "", "| Duel | Victoires du premier | Nuls | Victoires du second |", "| --- | ---: | ---: | ---: |"]
    for a, b in duels_of(config):
        r = versus[a][b]
        lines.append(f"| {LABELS[a]} vs {LABELS[b]} | {r['wins']} | {r['draws']} | {r['losses']} |")
    endings = canonical(dict(sorted(Counter(r["end_reason"] for r in rows).items())))
    lines += ["", f"Motifs de fin : `{endings}`.", "",
              "## Vérifications et limites", "",
              "Toutes les parties sont relues depuis `games.csv` et rejouées par le moteur : coups légaux, 48 graines conservées, ouvertures appariées, scores et gagnants. "
              "Les données intégrées au PNG sont comparées au CSV, et les empreintes du code et des modèles sont contrôlées.", "",
              "Un premier essai à 20 parties par duel donnait le Q-Learning évolutif à égalité ou mieux contre la profondeur 3 ; 600 parties sur d'autres graines ont montré que c'était dû au hasard. Le protocole est donc passé à 200 parties par duel, avec la même graine maîtresse. Il reste une marge d'environ 7 points sur les duels serrés, et les deux parties d'une même ouverture ne sont pas indépendantes. Les temps dépendent de la machine. "
              f"Le Q-Learning évolutif a appris sur {metadata['qpairs_games']} parties contre lui-même.", "",
              "Les études d'efficacité et de profondeur restent dans le benchmark v2.", ""]
    return "\n".join(lines)


def verify_outputs(output, config, metadata):
    from PIL import Image

    rows = v2.read_csv(output / "games.csv")
    stats, versus = validate_rows(rows, config)
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    require(summary == {"agents": stats, "versus": versus, "csv_sha256": digest(output / "games.csv")}, "Résumé différent du CSV.")
    require(metadata["config"] == config, "La configuration diffère de celle de l'exécution.")
    for path, expected in {**metadata["source_sha256"], **config["models"]}.items():
        require(digest(ROOT / path) == expected, f"Fichier modifié depuis l'expérience : {path}.")
    with Image.open(output / config["chart"]["filename"]) as image:
        require(image.size == (4800, 2700), "Format du PNG incorrect.")
        require(json.loads(image.info["Description"]) == chart_data(stats, versus), "Données du PNG différentes du CSV.")
    require((output / "summary.md").read_text(encoding="utf-8") == report_markdown(rows, stats, versus, config, metadata), "Rapport différent du CSV.")
    return rows, stats, versus


def run(config, output):
    schedule = make_schedule(config)
    require(not output.exists() or not any(output.iterdir()), "Le dossier de résultats doit être vide. Utilisez --output pour une nouvelle exécution.")
    for path, expected in config["models"].items():
        require(digest(ROOT / path) == expected, f"Modèle différent de la configuration : {path}.")
    metadata = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(), "python": sys.version, "platform": platform.platform(), "config": config,
        "source_sha256": {source: digest(ROOT / source) for source in SOURCES},
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "qpairs_games": QPairsAgent.load().games,
    }
    tabular = QPolicyAgent()  # same moves as the full table, checked by tests/test_qpolicy.py
    output.mkdir(parents=True, exist_ok=True)
    with (output / "games.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=v2.FIELDS)
        writer.writeheader()
        for index, job in enumerate(schedule, 1):
            v2.write_row(writer, v2.play_one(job, config["opening_plies"], config["max_plies"], tabular))
            if index % config["games_per_duel"] == 0:
                print(f"{index}/{len(schedule)} parties, duel {job['duel']} termine", flush=True)
    metadata["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(output / "run_metadata.json", metadata)
    rows = v2.read_csv(output / "games.csv")
    stats, versus = validate_rows(rows, config)
    write_json(output / "summary.json", {"agents": stats, "versus": versus, "csv_sha256": digest(output / "games.csv")})
    (output / "summary.md").write_text(report_markdown(rows, stats, versus, config, metadata), encoding="utf-8")
    render_chart(stats, versus, config, output / config["chart"]["filename"])
    verify_outputs(output, config, metadata)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Benchmark v3 : cinq agents, 9 duels de 200 parties.")
    parser.add_argument("--output", type=Path, help="Nouveau dossier vide de résultats.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true", help="Vérifier les résultats sans rejouer les agents.")
    mode.add_argument("--render-only", action="store_true", help="Recréer uniquement le PNG depuis le CSV.")
    args = parser.parse_args(argv)
    config = json.loads((ROOT / "benchmark/config_v3.json").read_text(encoding="utf-8"))
    check_config(config)
    output = (args.output or ROOT / config["output_directory"]).resolve()
    if args.verify_only or args.render_only:
        metadata = json.loads((output / "run_metadata.json").read_text(encoding="utf-8"))
        if args.render_only:
            render_chart(*validate_rows(v2.read_csv(output / "games.csv"), config), config, output / config["chart"]["filename"])
        verify_outputs(output, config, metadata)
    else:
        run(config, output)
    print("VERIFIED: resultats enregistres et coherents.")


if __name__ == "__main__":
    main()
