# Benchmark AwaleAI v2 : 50 parties (5 duels)

> La [v3](results/presentation_v3/summary.md) (`run_v3.py`, `config_v3.json`) ajoute le Q-Learning évolutif : 1 800 parties, 9 duels de 200. Ce document décrit la v2, conservée pour comparer.

Un tournoi local entre Random, Minimax, Alpha-Bêta et Q-Learning, avec **50 parties uniques** réparties en **5 duels** (sans face-à-face direct Minimax vs Alpha-Bêta à profondeur égale), complété par une étude d'efficacité et une étude exploratoire de l'effet de la profondeur. Le script n'entraîne aucun agent et ne modifie aucun algorithme ni modèle.

## Protocole fixé

À profondeur et graine égales, Minimax et Alpha-Bêta choisissent exactement les mêmes coups grâce au mélange homogène à la racine (`turn_rng(seed, game.plies)`). Leur confrontation directe est donc retirée du tournoi principal.

| Duel | Parties |
| --- | ---: |
| Random / Q-Learning | 10 |
| Random / Minimax | 10 |
| Random / Alpha-Bêta | 10 |
| Q-Learning / Minimax | 10 |
| Q-Learning / Alpha-Bêta | 10 |
| Total | **50** |

Random et Q-Learning disputent chacun **30 parties** (15 comme premier joueur, 15 comme second). Minimax et Alpha-Bêta disputent chacun **20 parties** (10 comme premier joueur, 10 comme second). Les 50 parties forment 25 paires aller-retour partageant la même ouverture et la même graine de décisions par tour.

- Graine maîtresse : `20261222`, graines individuelles enregistrées dans `games.csv`.
- Plateau standard : 12 cases de 4 graines, scores à zéro, Joueur 1 au départ.
- Ouverture : 4 demi-coups légaux déterminés par une graine dédiée, comptés dans la longueur totale de la partie.
- Minimax et Alpha-Bêta : profondeur 3 (en demi-coups) pour le tournoi principal.
- Q-Learning : `models/q_table_best.json`, empreinte SHA-256 verrouillée dans `config_50_v2.json`, exploitation avec `greedy=True`, aucun apprentissage.
- Règles moteur : seuil de 25 graines, blocage avec attribution des graines restantes, **triple répétition tranchée au score sans compter les graines restantes** (nul uniquement si égalité), limite de **500 demi-coups déclarée nulle**.
- Étude d'efficacité séparée (`efficiency.json`) : 100 positions distinctes de milieu de partie comparant Minimax et Alpha-Bêta à profondeur 3 avec la même graine par position (accord exact, nœuds explorés, temps moyen et facteur d'accélération).
- Étude exploratoire de profondeur (`depth_study_games.csv`, `depth_study.json`) : 10 parties appariées aller-retour pour `Minimax prof. 3 vs Alpha-Bêta prof. 4` et 10 pour `Minimax prof. 3 vs Alpha-Bêta prof. 5` (`seed=20261223`).

## Exécution

Depuis la racine du projet :

```powershell
python -m pip install -r benchmark/requirements.txt
python -X utf8 -u benchmark/run_50_v2.py
```

Le script mesure les 50 parties du tournoi principal, l'étude d'efficacité et l'étude de profondeur, puis écrit les résultats dans `benchmark/results/presentation_50_v2/`. Il refuse de remplacer des résultats déjà présents. Pour **relancer une nouvelle expérience**, utiliser un dossier vide :

```powershell
python -X utf8 -u benchmark/run_50_v2.py --output benchmark/results/reproduction_50_v2
```

Pour **vérifier les résultats existants sans aucune nouvelle confrontation** :

```powershell
python -X utf8 benchmark/run_50_v2.py --verify-only
```

Pour recréer uniquement le graphique à partir du CSV vérifié :

```powershell
python -X utf8 benchmark/run_50_v2.py --render-only
```

## Fichiers

| Fichier | Contenu |
| --- | --- |
| `run_50_v2.py` | Exécution, rejeu de vérification et rendu Matplotlib |
| `config_50_v2.json` | Paramètres, duels, graines, modèle et palette bleue |
| `requirements.txt` | Version de Matplotlib utilisée |
| `results/presentation_50_v2/games.csv` | 50 parties du tournoi principal, graines, nœuds et trajectoires complètes |
| `results/presentation_50_v2/summary.json` | Bilans individuels, taux normalisés et détail des 5 duels |
| `results/presentation_50_v2/summary.md` | Résultats lisibles, protocole, efficacité, étude de profondeur et limites |
| `results/presentation_50_v2/efficiency.json` | Comparaison Minimax vs Alpha-Bêta à profondeur 3 sur 100 positions |
| `results/presentation_50_v2/depth_study_games.csv` | 20 parties appariées de l'étude exploratoire de profondeur |
| `results/presentation_50_v2/depth_study.json` | Résultats agrégés `MM d=3 vs AB d=4` et `MM d=3 vs AB d=5` |
| `results/presentation_50_v2/run_metadata.json` | Versions, empreintes des sources et des modèles, configuration utilisée |
| `results/presentation_50_v2/verification.json` | Contrôles de cohérence et empreintes des CSV et du PNG |
| `results/presentation_50_v2/benchmark_50.png` | **Graphique unique, 4800 x 2700 pixels, 300 dpi, 16:9** |

## Lecture du graphique

Les barres empilées sont **normalisées à 100 %** afin de comparer équitablement les agents disputant 30 parties (Random, Q-Learning) et ceux disputant 20 parties (Minimax, Alpha-Bêta). Les comptes bruts figurent sous chaque barre (`V • N • D (N p.)`), et le taux de victoire au-dessus inclut les matchs nuls et défaites dans le dénominateur. La palette reste dominée par le bleu : bleu royal pour les victoires, bleu clair pour les nuls et bleu foncé pour les défaites.

## Vérifications et limites

Les 50 parties du tournoi principal et les 20 parties de l'étude de profondeur sont relues depuis leurs CSV et rejouées intégralement avec le moteur (sans rappeler les agents) : légalité de chaque coup, conservation des 48 graines, ouvertures appariées, scores, gagnants, motifs de fin et empreintes de trajectoires sont vérifiés. Les données intégrées au PNG sont contrôlées face au CSV.

Tests unitaires du protocole (fixtures synthétiques séparées des résultats mesurés) :

```powershell
python -X utf8 -m unittest tests.test_benchmark -v
```

10 parties par duel restent un échantillon exploratoire, les paires aller-retour ne sont pas des observations indépendantes, et les durées dépendent de la machine et de sa charge.
