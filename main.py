from engine.game import Game
from agents import difficulty

NIVEAUX_DISPONIBLES = ["facile", "moyen", "difficile", "expert"]

def demander_niveau(nom_joueur: str) -> str:
    """Prompt for a valid difficulty level.

    Args:
        nom_joueur: Display name of the player being configured.

    Returns:
        str: A validated difficulty level.
    """
    while True:
        choix = input(f"Choisissez le niveau pour {nom_joueur} : ").strip().lower()
        if choix in NIVEAUX_DISPONIBLES:
            return choix
        print(f"Niveau inconnu. Choix possibles : {NIVEAUX_DISPONIBLES}")


def main() -> None:
    """Run an interactive CLI match between two AI difficulty levels."""
    print("=======NIVEAUX DE JEU=======")
    for niveau in NIVEAUX_DISPONIBLES:
        print(niveau)

    level_p1 = demander_niveau("Joueur 1")
    level_p2 = demander_niveau("Joueur 2")

    agent_names = {
        1: f"Joueur 1 ({level_p1})",
        2: f"Joueur 2 ({level_p2})",
    }

    game = Game()
    historique = set()
    max_tours = 500

    for _ in range(max_tours):
        game.display()

        etat = (tuple(game.board.holes), game.score_p1, game.score_p2, game.current_player)
        if etat in historique:
            print("\n=== Nulle par répétition de position ===")
            print(f"Score final — J1 : {game.score_p1} | J2 : {game.score_p2}")
            break
        historique.add(etat)

        if game.is_game_over():
            print("\n=== Partie terminée ===")
            print(f"Score final — J1 : {game.score_p1} | J2 : {game.score_p2}")
            winner = game.get_winner()
            if winner:
                print(f"Vainqueur : Joueur {winner} — {agent_names[winner]}")
            else:
                print("Résultat : Egalite")
            break

        level_courant = level_p1 if game.current_player == 1 else level_p2

        print(f"{agent_names[game.current_player]} réfléchit...")
        hole = difficulty.choose_move(game, level_courant)
        print(f"{agent_names[game.current_player]} joue la case {hole}")
        game.play_move(hole)

    else:
        print(f"\n=== Partie interrompue après {max_tours} tours ===")
        print(f"Score final — J1 : {game.score_p1} | J2 : {game.score_p2}")


if __name__ == "__main__":
    main()
