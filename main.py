"""Console match using the same game endings as the API and training."""
import argparse

from engine.game import Game
from agents import difficulty
from agents.rng import MAX_SEED, generate_seed, turn_rng, validate_seed

NIVEAUX_DISPONIBLES = list(difficulty.LEVELS)


def demander_niveau(nom_joueur):
    while True:
        choix = input(f"Choisissez le niveau pour {nom_joueur} : ").strip().lower()
        if choix in NIVEAUX_DISPONIBLES:
            return choix
        print(f"Niveau inconnu. Choix possibles : {NIVEAUX_DISPONIBLES}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Match Awalé IA vs IA en console.")
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help=f"Graine entière reproductible (0 à {MAX_SEED}).",
    )
    args = parser.parse_args(argv)
    seed = validate_seed(args.seed) if args.seed is not None else generate_seed()

    print("======= NIVEAUX DE JEU =======")
    for niveau in NIVEAUX_DISPONIBLES:
        print(niveau)
    levels = {1: demander_niveau("Joueur 1"), 2: demander_niveau("Joueur 2")}
    print(f"Graine de la partie : {seed}")
    game = Game()
    while not game.is_game_over():
        game.display()
        p = game.current_player
        print(f"Joueur {p} ({levels[p]}) réfléchit...")
        hole = difficulty.choose_move(game, levels[p], rng=turn_rng(seed, game.plies))
        if not game.play_move(hole):
            raise ValueError(f"L'agent a renvoyé un coup invalide : {hole}")
    game.display()
    print(f"Partie terminée : {game.end_reason()}")
    winner = game.get_winner()
    print(f"Vainqueur : Joueur {winner}" if winner else "Résultat : égalité")


if __name__ == "__main__":
    main()
