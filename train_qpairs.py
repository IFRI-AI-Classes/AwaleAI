"""Entraîne le Q-Learning évolutif et ne remplace le champion que s'il est battu.

    python train_qpairs.py --minutes 5
"""
import argparse
import os

from awale.ai.qpairs import MODEL_DIR, QPairsAgent, match

PROMOTION_SCORE = 0.55  # part des points à obtenir contre le champion


def main(argv=None):
    parser = argparse.ArgumentParser(description="Entraînement du Q-Learning évolutif, contre lui-même.")
    duration = parser.add_mutually_exclusive_group()
    duration.add_argument("--minutes", type=float, default=5.0, help="Durée de l'entraînement (5 par défaut).")
    duration.add_argument("--games", type=int, help="Nombre de parties, à la place d'une durée.")
    parser.add_argument("--seed", type=int, help="Graine de l'entraînement.")
    parser.add_argument("--fresh", action="store_true", help="Repartir de zéro au lieu de continuer.")
    parser.add_argument("--duel-openings", type=int, default=200, help="Ouvertures du duel, jouées des deux côtés.")
    parser.add_argument("--model-dir", default=MODEL_DIR, help="Dossier des modèles.")
    args = parser.parse_args(argv)
    if args.duel_openings < 1 or (args.minutes if args.games is None else args.games) <= 0:
        parser.error("Les durées et les nombres de parties doivent être strictement positifs.")

    best_path = os.path.join(args.model_dir, "q_pairs_best.bin")
    latest_path = os.path.join(args.model_dir, "q_pairs_latest.bin")
    start = next((path for path in (latest_path, best_path) if not args.fresh and os.path.isfile(path)), None)
    agent = QPairsAgent.load(start) if start else QPairsAgent()
    print(f"Depart : {agent.games} parties deja apprises. Entrainement en cours...", flush=True)
    # Un modèle déjà entraîné s'affine avec des pas plus petits.
    agent.train(games=args.games, seconds=args.minutes * 60 if args.games is None else None,
                seed=args.seed, alpha=0.1 if start else 0.5)
    agent.save(latest_path)
    print(f"Modele a {agent.games} parties enregistre : {os.path.basename(latest_path)}")

    if os.path.isfile(best_path):
        champion = QPairsAgent.load(best_path)
        wins, draws, losses = match(agent.choose_move, champion.choose_move, args.duel_openings, agent.games)
        score = (wins + draws / 2) / (wins + draws + losses)
        print(f"Duel contre le champion : {wins} victoires, {draws} nuls, {losses} defaites ({score:.1%})")
        if score < PROMOTION_SCORE:
            print("Le champion garde sa place. Relancez la commande pour continuer l'entrainement.")
            return False
    agent.save(best_path)
    print("Nouveau champion : il jouera au prochain demarrage du serveur.")
    return True


if __name__ == "__main__":
    main()
