# ADR 007 — Mémoire des cas, rétroaction et ré-entraînement (D-11, D-12)

## Contexte
Le LLM est sans état : la mémoire vit hors du modèle, dans SQLite (`data/memory/cases.sqlite`).
Les labels de fraude arrivent avec retard (`label_delay`, hypothèse explicite : 604 800 s pour IEEE-CIS,
72 steps pour PaySim, avec sensibilité 3 j / 14 j et 24 / 168 steps).

## CaseStore (Agent 8A)
Chaque cas porte trois horodatages : `event_time`, `decision_time`, `label_time`.
Requête anti-fuite : `decision_time < as_of AND label_time IS NOT NULL AND label_time <= as_of`.
Les écritures de labels exigent un appel authentifié, et les notes d'analyste sont assainies (200 caractères,
citées comme données non fiables).

## Biais de sélection des labels
Un cas APPROVE n'est étiqueté qu'après le délai (rétrofacturation) ; HOLD/BLOCK reçoivent un résultat d'analyste rapide.
Pour le ré-entraînement, on garde : tous les HOLD/BLOCK, tous les positifs APPROVE/CHALLENGE (rétrofacturations)
et un échantillon d'audit aléatoire de 1 % des négatifs (hachage déterministe du `case_id`).
Limite : les négatifs ne sont pas repondérés.

## Récupération (D-11)
- `feature_knn` : similarité cosinus sur le vecteur standardisé comportement + graphe.
- `graph_neighborhood` : cas partageant `entity_id`, `counterparty_id` ou `component_id`.
- `hybrid` : combinaison des deux. La carte `SimilarCasesCard` informe l'Arbiter ; `is_within_guard_band`
  reste appliqué par le code et empêche toute action hors bande.

## Ré-entraînement hebdomadaire (D-12)
À chaque `T_week` (168 steps PaySim, 604 800 s IEEE) :
1. données = jeu d'origine + cas du CaseStore avec `label_time <= T_week` ;
2. entraînement sur `time < T_week - 1 période` ;
3. recalibration isotonique sur la première moitié de la dernière période, évaluation sur la seconde moitié
   (aucun recouvrement) ;
4. promotion seulement si `delta_pr_auc >= -0.005` et `expected_cost <= 1.02 x champion` ;
5. sinon le champion est conservé ; `rollback()` restaure la version précédente.
Chaque cycle est journalisé dans `reports/metrics/m8_retrain_log.json`.

## Protocole de dérive (jeux SYNTHÉTIQUES)
Trois systèmes comparés sur les blocs T0 (avant dérive), T1 (début), T2 (après rétroaction) :
`frozen`, `memory_only`, `memory_plus_retrain`. Mesures : pr_auc, recall@90 % de précision, fpr_legit,
expected_cost, `time_to_detect`. Les coûts d'évaluation (FN = montant + 15, FP = 5) sont des hypothèses provisoires.
Les résultats sont un test de résistance, pas une performance réelle.
