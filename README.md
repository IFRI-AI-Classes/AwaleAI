# AwaleAI

Moteur de jeu Awalé en Python avec architecture modulaire.  
Le projet implémente une variante documentée de l'Awalé, cinq agents IA (Aléatoire, Minimax, Alpha-Bêta, Q-Learning, Q-Learning évolutif) et une interface web interactive connectée à une API REST FastAPI. Le Q-Learning reste expérimental : son apprentissage tactique est démontré, mais sa progression générale n'est pas établie.

> Projet développé dans le cadre du **Club IA & IoT, IFRI**.

---

## Sommaire

- [Architecture](#architecture)
- [Installation](#installation)
- [Lancement](#lancement)
- [Moteur de jeu](#moteur-de-jeu)
- [Agents IA](#agents-ia)
- [API REST](#api-rest)
- [Interface Web](#interface-web)
- [Entraînement Q-Learning](#entraînement-q-learning)
- [Entraînement du Q-Learning évolutif](#entraînement-du-q-learning-évolutif)
- [Règles implémentées](#règles-implémentées)
- [Tests et benchmarks](#tests-et-benchmarks)
- [Audit technique des agents](#audit-technique-des-agents)
- [Roadmap](#roadmap)

---

## Architecture

```
AwaleAI/
├── engine/
│   ├── board.py          # Modélisation du plateau (12 cases)
│   ├── rules.py          # Règles, distribution des graines, coups valides
│   ├── game.py           # Moteur de jeu : captures, scores, fin de partie
│   ├── env.py            # Wrapper minimal AwaleEnv, non utilisé par le Q-Learning
│   └── random_agent/
│       └── agent.py      # Ancien RandomAgent, hors routeur principal
│
├── agents/
│   ├── difficulty.py           # Routage agent/profondeur (point d'entrée unique)
│   ├── random/
│   │   └── random_agent.py     # Agent aléatoire
│   ├── heuristic/
│   │   └── heuristic.py        # Fonction d'évaluation statique
│   ├── minimax/
│   │   └── minimax.py          # Minimax utilisant les règles du moteur
│   └── alpha_beta/
│       └── elagage.py          # Alpha-Bêta MAX/MIN + évaluation partagée
│
├── awale/
│   └── ai/
│       ├── qlearning.py        # Agent Q-Learning persistant + curriculum
│       ├── qpolicy.py          # Version compacte, utilisée pour jouer
│       └── qpairs.py           # Q-Learning évolutif, par paires de cases
│
├── models/
│   ├── q_table_latest.json     # Dernier checkpoint Q-Learning
│   ├── q_table_best.json       # Checkpoint choisi par l'évaluation interne
│   ├── q_policy_best.bin       # Politique compacte dérivée de q_table_best.json
│   └── q_pairs_best.bin        # Champion du Q-Learning évolutif
│
├── api/
│   ├── server.py               # API REST FastAPI (sessions isolées)
│   └── session_store.py        # Sauvegardes SQLite et contrôle atomique de version
│
├── web/
│   ├── index.html              # Interface HTML, plateau, configuration, modale
│   ├── app.js                  # Client JS, UX complète (toasts, animations, modale)
│   └── styles.css              # Styles, pits, graines, granaires, responsive
│
├── benchmark/                  # Tournoi, rapports et métadonnées de reproduction
├── audit/                      # Audit local uniquement, dossier ignoré par Git
├── tests/                      # Tests moteur, IA, API, benchmarks et interface
├── requirements-dev.txt        # Dépendances pour les tests API
├── main.py                     # Point d'entrée CLI, match IA vs IA en console
├── train_qlearning.py          # Lancement du curriculum d'entraînement
├── train_qpairs.py             # Entraînement du Q-Learning évolutif
├── Les règles d'Awale.md       # Document de référence ; variantes régionales possibles
├── requirements.txt            # Dépendances Python
├── vercel.json                 # Frontend statique et proxy API vers Render
└── render.yaml                 # Backend avec disque SQLite persistant
```

---

## Installation

**Prérequis : Python 3.10+**

Exécuter les commandes depuis la racine du projet. L'audit a été réalisé avec Python 3.13.0 et Node.js 24.3.0. Node.js est nécessaire uniquement aux tests JavaScript ; l'interface web ne nécessite pas de build.

```bash
python -m pip install -r requirements.txt
```

Dépendances :

| Paquet | Version minimale | Rôle |
| --- | --- | --- |
| `fastapi` | 0.110.0 | Framework API REST |
| `uvicorn[standard]` | 0.29.0 | Serveur ASGI |
| `pydantic` | 2.0.0 | Validation des schémas de requêtes |

---

## Lancement

### Interface web (mode normal)

```bash
# 1. Démarrer le backend
uvicorn api.server:app --reload --port 8000

# 2. Ouvrir l'interface dans un navigateur
# Double-cliquer sur web/index.html
# ou servir web/ avec python -m http.server 8080 --directory web
# puis ouvrir http://localhost:8080
```

### CLI, match IA vs IA en console

```bash
python main.py
```

Le programme propose de choisir un niveau de difficulté pour chaque joueur, puis simule la partie en console avec détection de répétition de position.

### Entraînement Q-Learning

```bash
python train_qlearning.py
```

Reprend le dernier checkpoint disponible et ajoute 4 500 épisodes d'entraînement. Les checkpoints sont mis à jour dans `models/`. Pour démarrer une table neuve et conserver les modèles historiques, utiliser l'exemple de dossier isolé dans [Entraînement Q-Learning](#entraînement-q-learning).

---

## Moteur de jeu

### `engine/board.py`, Plateau

Représente le plateau Awalé : 12 cases, 4 graines chacune à l'initialisation.

```python
board.holes  # list[int] de longueur 12
             # indices 0–5  → Joueur 1 (rangée du bas)
             # indices 6–11 → Joueur 2 (rangée du haut, affichée de droite à gauche)
```

| Méthode | Description |
| --- | --- |
| `copy()` | Retourne une copie indépendante du plateau |
| `display()` | Affiche le plateau en vue miroir (J2 en haut, J1 en bas) |

---

### `engine/rules.py`, Règles

Valide les coups et distribue les graines. Toutes les méthodes sont `@staticmethod`.

| Méthode | Description |
| --- | --- |
| `is_valid_move(board, hole, player=None)` | Vérification de base : indice entier, case non vide et, si précisé, camp du joueur ; le nourrissage est vérifié par `get_valid_moves()` |
| `sow(board, hole)` | Distribue les graines en sens `+1 % 12`, saute la case de départ si tour complet (règle Kroo), retourne le dernier index |
| `get_valid_moves(board, player)` | Retourne les coups légaux, applique la règle de nourrissage par simulation |
| `simulate_move(board, hole, player)` | Sème et capture sur une copie ; retourne `(nouveau_plateau, graines_capturées)` |

**Convention d'index :** le semis incrémente l'index modulo 12 (sens anti-horaire dans la vue plateau : bas de gauche à droite, puis haut de droite à gauche).

---

### `engine/game.py`, Moteur

Orchestre une partie complète.

| Attribut | Type | Description |
| --- | --- | --- |
| `board` | `Board` | Plateau courant |
| `score_p1` | `int` | Graines capturées par le joueur 1 |
| `score_p2` | `int` | Graines capturées par le joueur 2 |
| `current_player` | `int` | Joueur actif (`1` ou `2`) |
| `plies` | `int` | Nombre de demi-coups joués |
| `max_plies` | `int` ou `None` | Limite de demi-coups, 500 par défaut ; `None` désactive cette limite |

| Méthode | Description |
| --- | --- |
| `play_move(hole)` | Retourne `True` après un coup légal ; `False` sans mutation pour un coup invalide ou après la fin |
| `capture(last_hole)` | Remonte depuis `last_hole`, capture tant que la case contient 2 ou 3 graines dans le camp adverse |
| `is_game_over()` | Victoire à ≥ 25 graines, blocage, répétition ou limite de demi-coups (500 par défaut) |
| `end_reason()` | `score`, `blocage`, `repetition`, `limite` ou `None` |
| `final_scores()` | Scores finaux avec graines résiduelles en cas de blocage, sans mutation |
| `copy()` | Copie indépendante conservant les scores et l'historique réel |
| `get_valid_moves()` | Coups légaux de la partie ; liste vide lorsqu'elle est terminée |
| `get_winner()` | Retourne `1`, `2` ou `None` (partie en cours ou nul), **idempotent, ne modifie pas l'état** |
| `get_children()` | Génère tous les états enfants pour les agents de recherche |
| `display()` | Affiche le plateau et les scores en console |

---

### `engine/env.py`, Environnement RL

Wrapper minimal autour de `Game`, avec accès au plateau. Il n'expose pas de méthode `step()` ni de récompense et n'est pas utilisé par l'agent Q-Learning actuel.

| Méthode | Description |
| --- | --- |
| `reset()` | Démarre une nouvelle partie, retourne l'état initial sous forme de liste |
| `state()` | Retourne le plateau courant sous forme de liste |

---

## Agents IA

### `agents/difficulty.py`, Routage

Module centralisé exposant deux points d'entrée :

Contrats de retour (certaines annotations du code ne mentionnent pas encore `None`) :

```text
# Entrée CLI, niveau prédéfini
choose_move(game, level: str) -> int | None

# Entrée Web UI, agent + profondeur libres
choose_move_by_agent(game, agent: str, depth: int | None = None) -> tuple[int | None, int | None]
```

**Niveaux prédéfinis (CLI) :**

| Niveau | Agent | Profondeur |
| --- | --- | --- |
| `"facile"` | Aléatoire | Sans objet |
| `"moyen"` | Minimax | 2 |
| `"difficile"` | Alpha-Bêta | 5 |
| `"expert"` | Alpha-Bêta | 8 |
| `"qlearning"` | Q-Learning | Sans objet |
| `"qpairs"` | Q-Learning évolutif | Sans objet |

**Agents disponibles (Web UI) :**

| Agent | Identifiant | Profondeurs valides |
| --- | --- | --- |
| Aléatoire | `random` | Sans objet |
| Minimax | `minimax` | 1 – 8 |
| Alpha-Bêta | `alphabeta` | 1 – 12 |
| Q-Learning | `qlearning` | Sans objet |
| Q-Learning évolutif | `qpairs` | Sans objet |

Le routeur valide les profondeurs et applique, si elles sont omises, Minimax 2 et Alpha-Bêta 5. Les agents sans recherche ignorent la profondeur. Une partie terminée retourne `(None, None)`.

L'agent Q-Learning est chargé paresseusement (`_get_qlearning_agent()`) : il joue avec `models/q_policy_best.bin`, version compacte de `models/q_table_best.json`. Si elle est absente, abîmée ou plus ancienne que la table, la table complète est chargée, avec repli sur `q_table_latest.json`. « Best » désigne le record d'une évaluation interne bruitée et ne garantit pas une meilleure performance sur d'autres parties. L'entraînement reprend le dernier checkpoint (`QLearningAgent(checkpoint="latest")`).

---

### `agents/random/random_agent.py`

```text
random_move(game) -> int | None
```

Choisit uniformément un coup légal du joueur courant et retourne `None` après toute fin de partie. L'ancien `engine/random_agent/agent.py` expose aussi `RandomAgent(player)` ; il refuse de jouer pour un autre joueur que celui configuré.

---

### `agents/heuristic/heuristic.py`

Fonction d'évaluation partagée par Minimax et Alpha-Bêta. Les fins de partie priment sur les composantes statiques : victoire `+999999`, défaite `-999999`, nul `0`, avec prise en compte des graines résiduelles. Toutes les méthodes sont `@staticmethod`.

```text
heuristic.evaluate(game, player) -> float
```

| Composante | Poids | Description |
| --- | --- | --- |
| Différence de captures | `1.0` | `score_joueur − score_adversaire` |
| Mobilité | `0.5` | Coups valides joueur − coups valides adversaire |
| Graines dans le camp adverse | `-0.1` | Nombre de graines adverses, pondéré négativement : garder ses graines est préféré |

Ces poids ont été choisis parmi 22 combinaisons, par des parties Alpha-Bêta contre les anciens poids (`1.0`, `3.0`, `0.1`). Sur des ouvertures non utilisées pour ce choix, ils obtiennent 68 victoires, 5 nuls et 27 défaites à profondeur 3, 65 / 1 / 14 à profondeur 4 et 24 / 0 / 8 à profondeur 5. Ce réglage reste empirique et n'est pas prouvé optimal. L'évaluation terminale est prioritaire.

---

### `agents/minimax/minimax.py`

Algorithme Minimax pur avec profondeur configurable, mesurée en **demi-coups**. La perspective reste celle du joueur racine : MAX à ses tours, MIN aux tours adverses.

```python
from agents.minimax.minimax import Minimax
from engine.game import Game

game = Game()
move, nodes = Minimax(depth=2).choose_move(
    game.board, game.current_player, game.score_p1, game.score_p2, game=game
)
```

- Utilise les transitions du moteur ; `SearchState` reste disponible comme adaptateur
- Le routeur transmet aussi `game=game` pour préserver l'historique et la limite de coups
- Reçoit les **vrais scores courants** (`score1`, `score2`) pour une évaluation correcte
- Vérifie que `player` correspond au joueur actif de `game`
- Préfère une victoire immédiate à une victoire différée de même valeur ; mélange les coups uniquement à la racine (via `rng` ou `seed` optionnels) pour départager les autres égalités
- Évaluation terminale via `heuristic.evaluate()`

Retour : `(indice_absolu, nœuds)` ou `(None, 1)` si la partie est terminée. Créer une instance par recherche concurrente pour isoler le compteur.

---

### `agents/alpha_beta/elagage.py`

Alpha-Bêta utilise la formulation MAX/MIN avec le joueur racine comme perspective fixe.

```text
best_move(game, depth=5, *, rng=None, seed=None) -> tuple[int | None, int]
# Retourne : (case jouée, nombre de nœuds explorés)
```

Minimax et Alpha-Bêta partagent les règles, les fins de partie et l'évaluation de `agents/heuristic/heuristic.py`. À profondeur et graine égales, ils choisissent le même coup : les deux mélangent uniquement les coups à la racine (sans perturber l'élagage dans les nœuds internes). Les victoires immédiates priment en cas d'égalité. Le compteur Alpha-Bêta est propre à chaque recherche. Une partie terminée retourne `(None, 1)`.

L'élagage s'arrête lorsque `alpha >= beta`. Il n'y a pas de tri stratégique des coups, de table de transposition ni de budget de temps. La recherche choisit un coup optimal pour son horizon et son heuristique ; cela ne garantit pas le meilleur coup jusqu'à la fin de la partie.

---

### `awale/ai/qlearning.py`

Agent Q-Learning tabulaire avec encodage symétrique et curriculum d'entraînement progressif.

```text
QLearningAgent().choose_move(game, greedy=True) -> int | None
```

**Encodage de l'état :**

```
"mes_trous|trous_adversaire|score_moi|score_lui"
```

Grâce à cette symétrie, la même Q-Table fonctionne pour les deux joueurs. Les actions sont encodées en indices relatifs (0–5) plutôt qu'absolus (0–11).

La clé omet l'historique des répétitions et le budget de demi-coups restant : elle ne représente pas l'état complet du moteur. La politique sélectionne uniquement des coups légaux et retourne `None` après la fin. En mode greedy, les égalités favorisent la première action légale ; une table vide joue donc le premier coup légal.

**Mise à jour :**

```text
Q(s,a) ← Q(s,a) + alpha × (r + gamma × max_{a' légal} Q(s',a') − Q(s,a))
```

Pour un état terminal, la cible est uniquement `r`, sans bootstrap. `greedy=True` force l'exploitation ; sinon la politique explore avec probabilité epsilon.

**Hyperparamètres :**

| Paramètre | Valeur | Description |
| --- | --- | --- |
| `ALPHA` | 0.15 | Taux d'apprentissage constant |
| `GAMMA` | 0.95 | Actualisation par transition entre décisions du même joueur |
| `EPSILON_START` | 1.00 | Taux d'exploration initial |
| `EPSILON_MIN` | 0.05 | Taux d'exploration plancher |

Les paramètres doivent être finis et respecter `0 < alpha <= 1`, `0 <= gamma <= 1`, `0 <= epsilon_min <= epsilon <= 1`. Epsilon diminue linéairement jusqu'au plancher pendant chaque phase.

**Récompenses :**

| Événement | Récompense |
| --- | --- |
| Victoire | +100 |
| Défaite | −100 |
| Égalité | 0 |
| Capture | +2 par graine |
| Capture adverse | −2 par graine |
| Pénalité temporelle | −0.5 par décision de l'agent |

**Curriculum d'entraînement (`run_curriculum`) :**

| Phase | Adversaire | Parties |
| --- | --- | --- |
| 1 | Agent aléatoire | 1 000 |
| 2.1 – 2.5 | Alpha-Bêta profondeur 1 à 5 | 500 × 5 |
| 3 | Self-play | 1 000 |

Un checkpoint "champion" est sauvegardé après chaque phase si le taux de victoire de l'évaluation interne dépasse le record. Cela ne prouve pas une progression générale.

Une transition relie deux tours du même joueur, après la réponse réelle de l'adversaire. Les récompenses utilisent les captures effectives et le bootstrap prend le maximum des actions légales de cet état suivant. Les erreurs des agents sont signalées. Les Q-tables historiques ont été entraînées avant ces corrections : leur niveau ne valide pas le nouvel apprentissage.

Les nouveaux checkpoints version 2 sauvegardent la table, `alpha`, `gamma`, `epsilon`, `epsilon_min`, le décrément d'epsilon, les compteurs et l'identifiant d'encodage. Les anciens fichiers version 1 restent lisibles ; leurs paramètres absents utilisent les valeurs de construction. Le chargement valide le fichier avant application, et la sauvegarde remplace atomiquement la destination. Le RNG et la phase d'entraînement ne sont pas persistés.

---

## API REST

Backend FastAPI avec parties isolées et coups versionnés.

**Lancement :**

```bash
uvicorn api.server:app --reload --port 8000
```

| Endpoint | Méthode | Description |
| --- | --- | --- |
| `/api/game/start` | `POST` | Démarre une partie, retourne l'état initial et son `game_id` |
| `/api/game/{game_id}` | `GET` | Relit l'état de cette partie |
| `/api/game/move` | `POST` | Applique un coup humain, retourne le nouvel état |
| `/api/game/ai-move` | `POST` | Fait jouer l'IA (agent + profondeur libres), retourne état + télémétrie |
| `/api/agents` | `GET` | Liste les agents disponibles et leurs profondeurs valides |
| `/` | `GET` | Health check |

**État de jeu retourné par `/api/game/start`, `/api/game/{game_id}` et `/api/game/move`, ou sous `game_state` par `/api/game/ai-move` :**

```json
{
  "game_id": "123e4567-e89b-42d3-a456-426614174000",
  "seed": 123456,
  "version": 0,
  "end_reason": null,
  "board": [4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4],
  "scores":    { "player1": 0, "player2": 0 },
  "granaries": { "player1": 0, "player2": 0 },
  "current_player": "player1",
  "game_over": false,
  "winner": null,
  "valid_moves": [0, 1, 2, 3, 4, 5]
}
```

**Payload `POST /api/game/start` :**

Le champ `seed` (entier de `0` à `2147483647`) est facultatif ; s'il est omis, le serveur génère une graine aléatoire et la renvoie dans chaque état de partie pour permettre de reproduire les tirages IA.

```json
{
  "player1": { "name": "Alice", "type": "human" },
  "player2": { "name": "IA",    "type": "ai"    },
  "seed": 123456
}
```

**Payload `POST /api/game/move` :**

```json
{
  "game_id": "123e4567-e89b-42d3-a456-426614174000",
  "version": 0,
  "pit_index": 3,
  "player": "player1"
}
```

**Payload `POST /api/game/ai-move` :**

```json
{
  "game_id": "123e4567-e89b-42d3-a456-426614174000",
  "version": 1,
  "player": "player2",
  "agent": "alphabeta",
  "depth": 6
}
```

**Réponse `POST /api/game/ai-move` :**

Exemple après le coup humain `3`, puis le coup Alpha-Bêta `9` ; les temps dépendent de la machine. Remplacer le `game_id` illustratif par celui retourné au démarrage dans les requêtes.

```json
{
  "game_state": {
    "game_id": "123e4567-e89b-42d3-a456-426614174000",
    "version": 2,
    "board": [5, 5, 4, 0, 5, 5, 5, 5, 4, 0, 5, 5],
    "scores": { "player1": 0, "player2": 0 },
    "granaries": { "player1": 0, "player2": 0 },
    "current_player": "player1",
    "game_over": false,
    "end_reason": null,
    "winner": null,
    "valid_moves": [0, 1, 2, 4, 5]
  },
  "telemetry": {
    "computation_time": 146.4,
    "depth": 6,
    "nodes_explored": 4160,
    "win_rate": null,
    "pit_played": 9,
    "agent": "alphabeta"
  }
}
```

Chaque coup exige le `game_id` retourné au démarrage et la dernière `version`. Une version ou un plateau périmé est refusé avec HTTP 409 ; un mauvais joueur, un mauvais type de joueur ou une profondeur hors limites avec HTTP 400. Les champs de type incorrect sont refusés avec HTTP 422. Les appels d'une même partie sont sérialisés.

Les sessions sont conservées dans SQLite, expirent après une heure d'inactivité et sont limitées à 256 parties actives. Le fichier par défaut est `var/sessions.sqlite3` ; `AWALE_DB_PATH` permet de choisir un autre chemin. Tous les workers doivent ouvrir le même fichier sur un disque local persistant. La base utilise le mode WAL avec `synchronous=FULL` : une lecture n'attend pas une écriture en cours, et deux fichiers `-wal` et `-shm` peuvent accompagner la base pendant son utilisation. Une simple lecture ne prolonge l'expiration que si plus d'un dixième de l'heure s'est écoulé ; chaque coup enregistré la prolonge toujours. Chaque requête restaure son propre état, sans cache de plateau en mémoire. Plateau, scores bruts, joueurs, dernier agent et profondeur utilisés, tour, historique des positions, historique chronologique des coups et paramètres de fin sont sauvegardés ensemble.

L'écriture exige l'identifiant de la session et la version précédente dans une transaction `BEGIN IMMEDIATE`. Deux requêtes concurrentes sur la même version produisent un seul coup enregistré et HTTP 409 pour l'autre. Les calculs IA ne conservent pas le verrou SQLite. En cas d'erreur de sauvegarde ou de commit, HTTP 503 est renvoyé et le coup n'est pas annoncé comme réussi. Les réponses des endpoints de partie portent `Cache-Control: no-store`. Les champs et règles de l'API existante sont conservés ; `/start` accepte aussi les champs facultatifs `agent` et `depth` des joueurs.

Après un HTTP 409, le frontend relit exclusivement la partie concernée et vérifie l'identifiant, la version et la génération avant de l'afficher. Le prochain coup utilise la version actualisée ; une actualisation retardée ne remplace pas une nouvelle partie ou un état plus récent.

### Déploiement avec sessions persistantes

Le fichier `render.yaml` décrit un service Python avec **une instance**, un disque persistant monté sur `/var/data`, `AWALE_DB_PATH=/var/data/awale/sessions.sqlite3` et deux workers Uvicorn utilisant ce même fichier. Un disque persistant nécessite une offre Render compatible, le fichier propose `starter`. Pour un service existant configuré dans le tableau de bord, appliquer ces paramètres à ce service. Aucun déploiement distant n'a été effectué ou validé par les tests locaux.

Vercel sert les fichiers statiques et transmet les éventuels appels `/api/*` à `https://awale-ai-backend.onrender.com/api/*`. Le frontend public continue d'appeler directement ce backend. L'ancien point d'entrée Python Vercel est supprimé pour éviter un second stockage de sessions dans une fonction éphémère. Si l'adresse du backend change, mettre à jour `web/app.js` et `vercel.json` ensemble.

SQLite coordonne plusieurs processus sur un même fichier local ; il ne partage pas les données entre des instances ayant des disques indépendants. Ne pas augmenter le nombre d'instances Render avec cette configuration. Une extension à plusieurs hôtes nécessite un stockage transactionnel partagé. Le TTL d'une heure, la limite de 256 parties et l'absence de reprise automatique après rechargement du navigateur sont conservés. Les parties précédemment en mémoire ne peuvent pas être récupérées au premier déploiement de cette correction.

Les tests de sessions utilisent des bases temporaires et plusieurs clients et processus. Voir le [diagnostic avant correction](docs/session-diagnosis.md) et le [rapport de validation](docs/session-validation.md).

---

## Interface Web

Interface jouable dans un navigateur, **sans build ni installation**.  
Icônes **Font Awesome 6** (CDN). Aucune dépendance JS additionnelle.

L'URL de l'API est sélectionnée selon l'hôte de la page :

- `localhost`, `127.0.0.1` ou ouverture directe du fichier → `http://localhost:8000`
- Tout autre hôte → `https://awale-ai-backend.onrender.com` (adresse configurée dans `web/app.js`, disponibilité non vérifiée)

### Configuration des joueurs

Chaque joueur est configurable indépendamment avant le lancement d'une partie :

| Paramètre | Valeurs |
| --- | --- |
| **Type de joueur** | Humain / Agent IA |
| **Nom du joueur** | Facultatif, 80 caractères maximum |
| **Agent IA** | Aléatoire / Minimax / Alpha-Bêta / Q-Learning / Q-Learning évolutif |
| **Profondeur de recherche** | Valeur affichée en niveaux, masquée pour les agents sans recherche |
| **Graine (reproductibilité)** | Champ entier facultatif (`0` à `2147483647`) permettant de rejouer exactement les mêmes tirages IA, avec affichage et bouton « Réutiliser » sur la graine active |

L'interface choisit initialement Minimax 5 et Alpha-Bêta 6 lorsqu'on sélectionne ces agents. Ces valeurs sont envoyées explicitement à l'API ; elles diffèrent des valeurs du routeur lorsqu'aucune profondeur n'est fournie. Un demi-coup correspond au tour d'un joueur. Les options affichent « Niveau 8 » à « Niveau 1 » pour Minimax et « Niveau 12 » à « Niveau 1 » pour Alpha-Bêta, dans l'ordre décroissant. Une reconstruction du sélecteur pour le même agent conserve la sélection. Ces libellés et cet ordre ne changent ni les valeurs transmises ni leur interprétation algorithmique.

Une courte explication accompagne chaque agent ; le Q-Learning est signalé comme expérimental. Les réglages sont verrouillés pendant la partie et réactivés après l'abandon ou la fin.

### Plateau de jeu

- De 1 à 6 graines : disposition régulière ; au-delà : maille hexagonale symétrique, taille adaptée à la densité, positions relatives à la case et mises en cache dans `SEED_LAYOUTS`
- **Cases jouables** : anneau doré (`pit--playable`), cases invalides grisées (`pit--disabled`)
- **Animation du semis** case par case à 110 ms/étape (`animateSow`)
- **Flash rouge** (`pit--captured`) sur les cases capturées après semis
- **Granaires** animés avec graines positionnées aléatoirement en cache
- **Indicateur de joueur actif** : bordure dorée sur la score-box du joueur courant
- **Compte des graines** séparé sous chaque case pour ne masquer aucune graine ; toutes les graines sont rendues, même dans une case contenant les 48 graines
- **Clavier** : Tab pour accéder aux cases légales, flèches gauche/droite dans l'ordre visuel, Entrée ou Espace pour jouer
- **Mobile** : le démarrage ramène au plateau ; les grands blocs conservent leur disposition

### Boutons

| Bouton | Comportement |
| --- | --- |
| **Nouvelle partie / Recommencer** | Appelle `POST /api/game/start`, confirme le remplacement d'une partie en cours et lance automatiquement l'IA si nécessaire |
| **Abandonner la partie** | Annule les requêtes côté client et ignore les réponses, animations ou tours programmés de la partie arrêtée |

### Modale de fin de partie

Apparaît automatiquement 600 ms après la dernière animation :

- **Victoire** : icône trophée doré, nom du vainqueur, confettis CSS
- **Match nul** : icône `handshake`, message adapté, pas de confettis
- **Scores** des deux joueurs avec encadré doré sur le gagnant
- **Cause de fin** : seuil de capture, blocage, répétition ou limite de coups ; un nul peut avoir des scores différents
- Boutons **Rejouer** et **Fermer**, fermable aussi via `Escape` ou clic sur l'overlay
- Focus clavier contenu dans la fenêtre, arrière-plan inactif, focus restauré à la fermeture et contenu défilant sur petit écran

### Notifications (toasts)

Notifications contextuelles en bas à droite, disparition automatique, limitées à deux et effacées à l'ouverture du résultat. Elles n'interceptent pas les clics sur les commandes du jeu :

| Situation | Type |
| --- | --- |
| Partie démarrée | Succès (vert) |
| Serveur inaccessible | Erreur (rouge) |
| Partie abandonnée | Avertissement (orange) |
| Coup refusé par l'API | Avertissement (orange) |
| Erreur IA / réseau | Erreur (rouge) |

### Panneau « Analyse de la décision de l’IA »

- **Barre de temps de calcul** animée avec couleur adaptative :
  - vert < 200 ms
  - or < 800 ms
  - rouge ≥ 800 ms
- **Profondeur de recherche** : valeur affichée en niveaux (ex. `6 niveaux`)
- **Positions évaluées** : nombre formaté avec séparateurs (`12 345`). La donnée `nodes_explored` compte les positions visitées, racine comprise, et non uniquement les appels à l'évaluation heuristique. Une infobulle précise cette différence.
- **Taux de victoire** : champ masqué avec l'API actuelle, qui renvoie `win_rate: null`. Aucun résultat d'entraînement n'est fourni par cette route.
- Message d'aide initial jusqu'au premier coup IA

### Panneau Statut

Pastille colorée avec indicateur d'état :

| État | Couleur | Animation |
| --- | --- | --- |
| En attente | Gris | Aucune |
| Tour joueur | Vert forêt | pulsation |
| Calcul de l'agent IA | Violet | pulsation |
| Victoire | Vert | Aucune |
| Match nul | Ambre | Aucune |
| Erreur | Rouge | Aucune |

Le panneau contient une aide « Règles du jeu » repliable, avec les règles de la variante locale et les commandes clavier.

### Historique des coups

Liste scrollable des coups joués avec : numéro de tour, joueur, rangée et case jouée, graines capturées.

La règle typographique du projet est définie dans [AGENTS.md](AGENTS.md) : aucun tiret cadratin dans les textes, le code commenté ou la documentation.

---

## Entraînement Q-Learning

```bash
python train_qlearning.py
```

Le script lance `run_curriculum(agent)` qui enchaîne les phases suivantes :

```
Phase 1, vs Random        : 1 000 parties
Phase 2.1, vs AB depth=1  :   500 parties
Phase 2.2, vs AB depth=2  :   500 parties
Phase 2.3, vs AB depth=3  :   500 parties
Phase 2.4, vs AB depth=4  :   500 parties
Phase 2.5, vs AB depth=5  :   500 parties
Phase 3, Self-Play        : 1 000 parties
```

À chaque changement de phase, epsilon remonte de `+0.15` (relance l'exploration).  
Après chaque phase, une évaluation "Champion" sur 100 parties décide si `q_table_best.json` est mis à jour.

Cette évaluation alterne les camps et mélange 52 parties contre random, 24 contre Alpha-Bêta profondeur 2 et 24 contre profondeur 3. Le record enregistré n'est ni une probabilité de gagner la partie courante ni une garantie de supériorité sur `latest`.

**Fichiers produits :**

| Fichier | Contenu |
| --- | --- |
| `models/q_table_latest.json` | Dernier état de la Q-Table |
| `models/q_table_best.json` | Table et paramètres du checkpoint ayant dépassé le record interne |

**Entraîner une table neuve dans un dossier distinct, en conservant les fichiers historiques :**

```python
import random
from awale.ai.qlearning import QLearningAgent, run_curriculum

random.seed(7)
agent = QLearningAgent(model_dir="models/experiment_seed_7", load_models=False)
run_curriculum(agent)
```

Ce code lance les 4 500 épisodes et écrit dans `models/experiment_seed_7/`. Le chargement d'un modèle de ce dossier se fait avec `QLearningAgent(model_dir="models/experiment_seed_7", checkpoint="latest")`.

**Version compacte pour jouer (`awale/ai/qpolicy.py`) :**

Pour jouer, seul le meilleur coup de chaque position est utile. `q_policy_best.bin` (9 Mo) le conserve avec une clé exacte de 64 bits par position, sans collision. Les coups sont identiques à ceux de la table complète ; mesuré sous Windows, le processus occupe environ 25 Mo au lieu de 500 Mo. `train_qlearning.py` recrée ce fichier à la fin de l'entraînement. Pour le recréer à la main :

```powershell
python -m awale.ai.qpolicy
```

---

## Entraînement du Q-Learning évolutif

L'agent `qpairs` (`awale/ai/qpairs.py`) corrige la limite principale de la version tabulaire, qui apprend chaque position par cœur. Il apprend un poids pour chaque **paire de cases** et leurs nombres de graines, soit 12 936 poids (environ 100 Ko). Il peut donc évaluer une position jamais rencontrée :

```text
Q(s,a) = graines capturées - V(position laissée à l'adversaire)
V(s)   = somme des poids des 66 paires de cases
```

`V` estime les graines que le joueur au trait gagnera encore, moins celles de l'adversaire. L'agent s'entraîne uniquement contre lui-même et joue sans recherche en profondeur. Un coup qui atteint 25 graines est toujours joué.

```powershell
python train_qpairs.py --minutes 5
```

La commande continue le dernier modèle (`q_pairs_latest.bin`, non versionné), puis l'oppose au champion (`q_pairs_best.bin`) sur 200 ouvertures jouées des deux côtés. Le champion n'est remplacé que si le nouveau modèle obtient au moins 55 % des points. `--fresh` repart de zéro, `--seed` fixe la graine et `--games` remplace la durée par un nombre de parties. Redémarrer le serveur pour jouer avec un nouveau champion.

Le modèle livré a joué 18 617 parties en 8 minutes. C'est le meilleur de huit entraînements, puis il a été mesuré sur 200 parties par adversaire, avec des ouvertures non utilisées pour ce choix :

| Adversaire | Victoires | Nuls | Défaites |
| --- | ---: | ---: | ---: |
| Random | 200 | 0 | 0 |
| Q-Learning tabulaire | 200 | 0 | 0 |
| Alpha-Bêta prof. 1 | 190 | 1 | 9 |
| Alpha-Bêta prof. 2 | 133 | 9 | 58 |
| Alpha-Bêta prof. 3 | 73 | 5 | 122 |
| Alpha-Bêta prof. 4 | 51 | 8 | 141 |

**Limite mesurée :** ce type de modèle progresse vite, puis plafonne. Huit relances de 5 minutes à partir du champion obtiennent de 46,2 % à 54,5 % des points contre lui, 50,7 % en moyenne : aucune ne l'a remplacé. Pour aller nettement plus loin, il faudrait enrichir le modèle ou lui ajouter une recherche en profondeur.

Cet agent ne fait pas partie du benchmark de présentation v2, dont le protocole reste fixé à quatre agents. Il est mesuré dans le [benchmark v3](benchmark/results/presentation_v3/summary.md).

---

## Règles implémentées

- Le premier joueur est toujours J1 dans le moteur
- Distribution circulaire en sens `+1 % 12` (anti-horaire sur le plateau physique)
- La case de départ est sautée si le nombre de graines est > 11 (**règle Kroo**)
- **Capture** : si la dernière case atteinte contient exactement 2 ou 3 graines dans le camp adverse, ces graines sont capturées ; la capture remonte les cases précédentes tant que la condition est remplie
- **Règle de nourrissage** : un coup n'est valide que s'il ne laisse pas l'adversaire sans graines, sauf si aucun tel coup n'existe
- **Fin de partie** : victoire à 25 graines, blocage, triple répétition d'une même position (plateau, scores et joueur actif) ou limite de demi-coups
- En cas de triple répétition, les graines restantes sur le plateau ne sont pas prises en compte et le joueur ayant capturé le plus de graines gagne (match nul uniquement si les scores sont égaux)
- La limite de 500 demi-coups reste un match nul, même si un joueur mène au score
- En cas de blocage, les graines restantes sur le plateau sont attribuées à l'adversaire du joueur bloqué
- **Égalité** si les deux joueurs finissent avec exactement 24 graines (ou à égalité lors d'une triple répétition)

Ces règles décrivent la variante locale. Le [document de référence](<Les règles d'Awale.md>) mentionne notamment un premier joueur tiré au sort ; le moteur applique les conventions explicites ci-dessus. L'abandon n'est pas une transition du moteur. La conformité à un règlement officiel externe n'a pas été certifiée.

---

## Tests et benchmarks

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
node --test tests/test_web.cjs
```

Les tests couvrent l'affamement dans les deux camps, le Kroo, la conservation des graines, les victoires immédiates, l'équivalence des recherches, les transitions Q-Learning, les sessions concurrentes et l'arrêt des requêtes web. Les tests API utilisent des fichiers SQLite temporaires. Ils comprennent cent parties en parallèle, des clients HTTP distincts, un backend Uvicorn séparé, des processus concurrents, la persistance et les échecs de commit.

Au 25 novembre 2026, la validation locale rapporte **85 tests Python réussis**, dont huit contrôles du protocole de benchmark, et **29 tests JavaScript réussis**. Le frontend est vérifié face aux réponses d'une autre partie, aux versions obsolètes, aux démarrages retardés, aux arrêts pendant l'animation et à la resynchronisation après HTTP 409. Les captures terminales et le contrôle géométrique exhaustif des 0 à 48 graines restent couverts. Les tests unitaires et les expériences de force de jeu sont présentés séparément dans les rapports ; des tests réussis ne prouvent pas la performance des algorithmes.

```bash
python -X utf8 -u benchmark/run_50_v2.py
# Vérifier les résultats existants, sans nouvelles confrontations :
python -X utf8 benchmark/run_50_v2.py --verify-only
# Relancer une nouvelle expérience dans un dossier vide :
python -X utf8 -u benchmark/run_50_v2.py --output benchmark/results/reproduction_50_v2
```

Le [benchmark de présentation v2](benchmark/README.md) joue exactement **50 parties uniques**, réparties en **5 duels de 10 parties** (sans face-à-face direct Minimax vs Alpha-Bêta à profondeur égale, car les deux agents choisissent les mêmes coups à profondeur et graine identiques). Random et Q-Learning disputent 30 parties chacun (15/15), Minimax et Alpha-Bêta 20 parties chacun (10/10), avec ouvertures appariées aller-retour et graines isolées par tour (`turn_rng`). Minimax et Alpha-Bêta utilisent la profondeur 3 ; Q-Learning utilise `models/q_table_best.json` (61 520 épisodes, 1 309 705 états) en exploitation sans apprentissage.

Les [résultats mesurés](benchmark/results/presentation_50_v2/summary.md) donnent :
- Tournoi principal (50 parties) : Random 7 victoires, 0 nul et 23 défaites sur 30 parties (23,3 %) ; Minimax prof. 3 : 20 / 0 / 0 sur 20 (100,0 %) ; Alpha-Bêta prof. 3 : 19 / 0 / 1 sur 20 (95,0 %) ; Q-Learning : 4 / 0 / 26 sur 30 (13,3 %).
- Étude d'efficacité séparée (100 positions distinctes, prof. 3) : accord exact sur 100/100 coups (100,0 %), -51,1 % de nœuds explorés et 2,10x plus rapide pour Alpha-Bêta.
- Étude exploratoire de profondeur (10 parties appariées par niveau) : Minimax prof. 3 vs Alpha-Bêta prof. 4 (2 - 0 - 8) et Minimax prof. 3 vs Alpha-Bêta prof. 5 (1 - 0 - 9).

La défaite d'Alpha-Bêta contre Random (partie `G008`) est un cas rare, conservé tel quel : Random y a accumulé 14 graines dans une case, puis en a capturé 9 en un coup. Une mesure complémentaire à profondeur 3, avec le même protocole et d'autres graines, donne 2 000 victoires sur 2 000 contre Random (1 999 sur 2 000 avec les anciens poids).

Un seul [graphique PNG 16:9 en palette bleue](benchmark/results/presentation_50_v2/benchmark_50.png), de 4800 x 2700 pixels à 300 dpi, représente la répartition en pourcentage (barres empilées normalisées à 100 %) avec les comptes bruts sous chaque barre. Les CSV conservent les identifiants, agents, graines, nœuds, positions, durées et trajectoires vérifiées intégralement avec le moteur sans rappeler les agents.

### Benchmark v3 : cinq agents

La v3 ajoute le Q-Learning évolutif : **1 800 parties**, soit 9 duels de 200. La v2 reste en place pour comparer.

```bash
python -X utf8 benchmark/run_v3.py --verify-only
# Nouvelle expérience, environ 6 minutes :
python -X utf8 -u benchmark/run_v3.py --output benchmark/results/reproduction_v3
```

| Q-Learning évolutif contre | Victoires | Nuls | Défaites |
| --- | ---: | ---: | ---: |
| Random | 200 | 0 | 0 |
| Q-Learning | 200 | 0 | 0 |
| Minimax prof. 3 | 81 | 11 | 108 |
| Alpha-Bêta prof. 3 | 87 | 5 | 108 |

Il domine l'ancien Q-Learning, mais reste un peu en dessous d'une recherche à profondeur 3. Voir les [résultats complets](benchmark/results/presentation_v3/summary.md) et le [graphique](benchmark/results/presentation_v3/benchmark_v3.png).

Les taux de victoire décrivent ce protocole et ces modèles ; ils ne constituent pas une preuve de supériorité générale d'un algorithme.

La [validation de l'interface dans Edge](audit/results/browser_2026-11-21/REPORT.md) couvre **14 scénarios réussis** : humain/humain, humain/IA, les quatre agents sélectionnés, arrêt pendant un semis ou une requête IA, redémarrage, replay, victoire, nul par répétition et blocage, historique des captures et affichage mobile. Le rapport distingue les parcours standard, les parties accélérées et les positions construites. La validation utilise l'API réelle sur un port local isolé ; les icônes du CDN ne sont pas vérifiées.

La [validation UX et rédactionnelle](audit/results/ux_2026-11-21/REPORT.md) complète ce contrôle avec **23 scénarios navigateur réussis**. Elle vérifie le clavier, la gestion du focus, les réglages verrouillés, les erreurs de connexion, les profondeurs décroissantes sans altération des valeurs API et 196 rendus de cases (0 à 48 graines sur des largeurs de 320, 390, 900 et 1 400 pixels). Les fixtures de densité conservent 48 graines au total. À très forte densité sur mobile, les graines deviennent petites ; le compteur numérique donne la quantité exacte.

```bash
# Validation navigateur locale sous Windows avec Edge installé
node audit/browser_validation.cjs
```

Le script utilise les ports locaux 18000, 18080 et 19222, et arrête les processus qu'il a lancés. Le dossier `audit/` entier est ignoré par Git et conservé uniquement en local, avec ses scripts, rapports et résultats. Les modèles historiques dans `models/` restent disponibles pour le suivi Git.

---

## Audit technique des agents

Les liens vers les rapports et résultats ci-dessous concernent les fichiers de l'environnement local ; le dossier `audit/` n'est pas versionné.

Le [rapport détaillé du 21 novembre 2026](audit/results/agents_2026-11-21/REPORT.md) décrit les défauts reproduits, les corrections locales, les protocoles, les limites et les commandes de reproduction. Les expériences Q utilisent des tables initialement vides dans le dossier d'audit ; les modèles historiques sont restés inchangés.

| Agent | Verdict de l'audit | Portée |
| --- | --- | --- |
| Aléatoire, principal et ancien | Correctement implémenté après corrections | Coups légaux, joueur actif et terminaux respectés |
| Minimax | Correct avec réserves | Recherche correcte pour son horizon et son heuristique ; poids réglés empiriquement depuis l'audit |
| Alpha-Bêta | Correct avec réserves | Élagage correct et valeurs cohérentes avec Minimax ; coût dépendant de la position |
| Q-Learning | Incomplet | Bellman et alternance corrects, mais état incomplet et progression générale non démontrée |

- **Cohérence des recherches :** 2 400 comparaisons sur 600 positions aux profondeurs 1 à 4, sans désaccord avec l'oracle indépendant ; 8 000 vérifications supplémentaires sur des arbres synthétiques.
- **Performance Alpha-Bêta :** environ 3× plus rapide et 65,5 % de nœuds en moins sur 100 positions à profondeur 4, avec cinq répétitions. Ce gain est propre au protocole mesuré.
- **Q-Learning :** trois graines après 6 000 épisodes contre random et un curriculum réduit ne montrent pas de progression générale fiable. Un entraînement tactique restreint passe de 0/4 à 4/4 sur les positions répétées et leurs symétries.
- **Curriculum complet :** sur une graine et 4 500 épisodes, `latest` obtient 112 victoires sur 200 contre random sans ouverture, contre 101 pour la table vide ; l'intervalle de variation à 95 % [−4 ; +15 points] contient zéro. Le checkpoint `best` n'en obtient que 77 sur ce même protocole indépendant.

La [synthèse JSON](audit/results/agents_2026-11-21/summary.json) et les [courbes d'apprentissage](audit/results/agents_2026-11-21/learning_curves.png) permettent de consulter les résultats. L'absence de progression démontrée ne signifie pas absence d'apprentissage local. L'état Q omet l'historique et la limite de coups ; l'équivalence entre récompenses actualisées et maximisation des victoires reste à étudier.

---

## Roadmap

| Phase | Objectif | Statut |
| --- | --- | --- |
| **Phase 1** | Moteur de jeu : plateau, règles, captures, scores | Implémenté et vérifié pour la variante locale ; conformité officielle non certifiée |
| **Phase 2** | IA classique + Interface : Aléatoire, Heuristique, Minimax, Alpha-Bêta, API REST, Web UI | Disponibles ; recherches auditées, heuristique et coûts aux grandes profondeurs à étudier |
| **Phase 3** | IA par renforcement : Q-Learning tabulaire + curriculum, Q-Learning évolutif | Tabulaire expérimental, conservé pour comparaison ; version évolutive nettement plus forte, réentraînable |
| **Phase 4** | Tests automatisés, benchmark inter-agents et documentation | ✅ Disponibles ; démo à finaliser |
