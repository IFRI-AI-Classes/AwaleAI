# Benchmark v3 : cinq agents, 1800 parties

9 duels de 200 parties, ouvertures de 4 demi-coups jouées des deux côtés, graine maîtresse `20261231`. Minimax et Alpha-Bêta cherchent à profondeur 3. Leur face-à-face est exclu, car ils choisissent les mêmes coups à profondeur et graine égales.

## Bilan de chaque agent

| Agent | Victoires | Nuls | Défaites | Parties | Taux de victoire | Temps moyen par coup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Random | 108 | 5 | 687 | 800 | 13.5 % | 0.07 ms |
| Q-Learning | 87 | 5 | 708 | 800 | 10.9 % | 0.05 ms |
| Q-Learning évolutif | 568 | 16 | 216 | 800 | 71.0 % | 0.25 ms |
| Minimax | 508 | 11 | 81 | 600 | 84.7 % | 10.23 ms |
| Alpha-Bêta | 508 | 5 | 87 | 600 | 84.7 % | 5.18 ms |

Minimax et Alpha-Bêta ont trois adversaires, les autres en ont quatre : ces taux ne se comparent pas directement.

## Détail des duels

| Duel | Victoires du premier | Nuls | Victoires du second |
| --- | ---: | ---: | ---: |
| Random vs Q-Learning | 108 | 5 | 87 |
| Random vs Q-Learning évolutif | 0 | 0 | 200 |
| Random vs Minimax | 0 | 0 | 200 |
| Random vs Alpha-Bêta | 0 | 0 | 200 |
| Q-Learning vs Q-Learning évolutif | 0 | 0 | 200 |
| Q-Learning vs Minimax | 0 | 0 | 200 |
| Q-Learning vs Alpha-Bêta | 0 | 0 | 200 |
| Q-Learning évolutif vs Minimax | 81 | 11 | 108 |
| Q-Learning évolutif vs Alpha-Bêta | 87 | 5 | 108 |

Motifs de fin : `{"blocage":62,"limite":2,"repetition":108,"score":1628}`.

## Vérifications et limites

Toutes les parties sont relues depuis `games.csv` et rejouées par le moteur : coups légaux, 48 graines conservées, ouvertures appariées, scores et gagnants. Les données intégrées au PNG sont comparées au CSV, et les empreintes du code et des modèles sont contrôlées.

Un premier essai à 20 parties par duel donnait le Q-Learning évolutif à égalité ou mieux contre la profondeur 3 ; 600 parties sur d'autres graines ont montré que c'était dû au hasard. Le protocole est donc passé à 200 parties par duel, avec la même graine maîtresse. Il reste une marge d'environ 7 points sur les duels serrés, et les deux parties d'une même ouverture ne sont pas indépendantes. Les temps dépendent de la machine. Le Q-Learning évolutif a appris sur 18617 parties contre lui-même.

Les études d'efficacité et de profondeur restent dans le benchmark v2.
