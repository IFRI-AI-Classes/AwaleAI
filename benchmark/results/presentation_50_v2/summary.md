# Benchmark des agents IA : 50 parties (5 duels)

Résultats mesurés localement avec le moteur actualisé (triple répétition tranchée au score, limite de 500 demi-coups en nul, départage aléatoire isolé à la racine par graine de tour).

## 1. Tournoi principal (50 parties, sans Minimax vs Alpha-Bêta)

À profondeur et graine égales, Minimax et Alpha-Bêta choisissent les mêmes coups. Le tournoi principal retire donc leur face-à-face direct et compare Random et Q-Learning entre eux puis face à Minimax et Alpha-Bêta (10 parties par duel, 5 ouvertures aller-retour).

| Agent | Victoires | Matchs nuls | Défaites | Parties | Taux de victoire | Premier / second joueur | Temps moy. / coup | Nœuds moy. / coup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Random | 7 | 0 | 23 | 30 | 23.3 % | 15 / 15 | 0.14 ms | n/a |
| Minimax | 20 | 0 | 0 | 20 | 100.0 % | 10 / 10 | 15.82 ms | 119.5 |
| Alpha-Bêta | 19 | 0 | 1 | 20 | 95.0 % | 10 / 10 | 7.75 ms | 57.3 |
| Q-Learning | 4 | 0 | 26 | 30 | 13.3 % | 15 / 15 | 0.22 ms | n/a |

Le taux de victoire utilise le nombre total de parties disputées par chaque agent (30 pour Random et Q-Learning, 20 pour Minimax et Alpha-Bêta), matchs nuls et défaites inclus.

### Détail des 5 duels

| Duel | Victoires A | Nuls | Victoires B | Coups moy. | Motifs de fin |
| --- | ---: | ---: | ---: | ---: | --- |
| Random vs Q-Learning | 6 | 0 | 4 | 142.1 | `{"blocage":3,"score":7}` |
| Random vs Minimax | 0 | 0 | 10 | 34.5 | `{"score":10}` |
| Random vs Alpha-Bêta | 1 | 0 | 9 | 39.6 | `{"score":10}` |
| Q-Learning vs Minimax | 0 | 0 | 10 | 42.5 | `{"score":10}` |
| Q-Learning vs Alpha-Bêta | 0 | 0 | 10 | 53.1 | `{"score":10}` |

Durée cumulée mesurée des 50 parties : 9.912 s. Motifs de fin : `{"blocage":3,"score":47}`.

## 2. Efficacité : Minimax vs Alpha-Bêta à profondeur égale

Comparaison séparée sur **100 positions** distinctes de milieu de partie, à profondeur **3** avec la même graine par position (`seed=20261222`).

| Mesure | Minimax | Alpha-Bêta | Écart |
| --- | ---: | ---: | ---: |
| Nœuds moyens par coup | 138.1 | 67.6 | -51.1 % |
| Temps moyen par coup | 16.03 ms | 7.51 ms | 2.13x plus rapide |
| Accord exact sur le coup choisi | 100 / 100 | 100.0 % | identiques |

## 3. Étude exploratoire de l'effet de la profondeur (Minimax vs Alpha-Bêta)

Confrontations séparées hors tournoi principal (10 parties appariées aller-retour par niveau, `seed=20261223`), pour mesurer l'apport des profondeurs supplémentaires rendues accessibles par l'élagage Alpha-Bêta.

| Confrontation | Victoires Minimax | Nuls | Victoires Alpha-Bêta | Temps moy. MM / AB | Nœuds moy. MM / AB | Motifs de fin |
| --- | ---: | ---: | ---: | --- | --- | --- |
| Minimax prof. 3 vs Alpha-Bêta prof. 4 | 2 | 0 | 8 | 10.79 ms / 14.87 ms | 65.7 / 98.2 | `{"blocage":1,"repetition":1,"score":8}` |
| Minimax prof. 3 vs Alpha-Bêta prof. 5 | 1 | 0 | 9 | 9.75 ms / 34.31 ms | 58.8 / 231.0 | `{"repetition":3,"score":7}` |

## 4. Protocole et Q-Learning

Graine maîtresse du tournoi : `20261222`. Ouvertures : 4 demi-coups légaux tirés avec une graine fixe. Chaque paire aller-retour partage la même ouverture et la même graine de décisions par tour (`turn_rng(seed, game.plies)`), en inversant premier et second joueur.
Règles moteur : seuil de 25 graines, blocage avec attribution des graines restantes, triple répétition tranchée au score sans compter les graines restantes, limite de 500 demi-coups déclarée nulle.
Checkpoint Q-Learning chargé exactement : `models/q_table_best.json` (SHA-256 : `549d0b34ea75aa6030648ed46957c30497aa3dbefdb657cb392c8b65568549e9`).
États de la table : 1309705 ; épisodes dans le checkpoint : 61520. Politique d'exploitation (`greedy=True`), aucune mise à jour de la Q-table.

## 5. Vérifications et limites

Les 50 parties du tournoi principal et les 20 parties de l'étude de profondeur sont relues depuis leurs CSV et rejouées intégralement avec le moteur (sans rappeler les agents) : légalité de chaque coup, conservation des 48 graines, ouvertures appariées, scores, gagnants, motifs de fin et empreintes de trajectoires sont vérifiés. Les données intégrées au PNG 4800 x 2700 sont contrôlées face au CSV (`verification.json`).
Limites : 10 parties par duel restent un échantillon exploratoire ; les paires aller-retour ne sont pas des observations indépendantes ; Random et Q-Learning disputent 30 parties contre 20 pour Minimax et Alpha-Bêta (d'où la normalisation en pourcentage sur le graphique). Les temps dépendent de la machine et de la charge système.

## Artefacts

`games.csv`, `summary.json`, `efficiency.json`, `depth_study_games.csv`, `depth_study.json`, `run_metadata.json`, `verification.json`, `summary.md` et `benchmark_50.png` (4800 x 2700, 16:9, 300 dpi).
