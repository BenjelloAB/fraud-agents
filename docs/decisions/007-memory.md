## Limites
- Fichiers de dérive synthétiques (stress-test) ; PaySim est un jeu de données synthétique.
- Le champion est évalué sans variables de graphe ni de comportement sur ces fichiers (NaN) : les gains IEEE sont une borne haute.
- Colonnes qui fuient le label exclues du challenger : is_injected, chain_id, isFlaggedFraud et, pour PaySim, les 4 soldes.
- PaySim : les deux cycles de réentraînement sont rejetés (delta PR-AUC négatif) ; le champion est conservé.
- Le bloc T0 de PaySim est vide (l'injection commence au début du test) ; le seuil de repli est le 99e percentile.
- time_to_detect indique None quand le rappel glissant n'atteint jamais 0,50.