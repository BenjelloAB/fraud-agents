# Scénario de démonstration — soutenance (environ 5 min)

Suit `UI_SPEC.md` §7.5, resserré à 5 minutes.

> **À dire dès le début :** « Les cas de cette démo sont rejoués : plans, preuves et scores ont été écrits à la main pour illustrer les parcours. Ce ne sont pas des résultats. Les résultats mesurés sont sur la page Évaluation. »

## Préparation (avant d'entrer en salle)

1. `python scripts/demo_replay.py --mode cached` (API arrêtée) : 60 cas, 14 en attente.
2. Terminal 1 : définir `ANALYST_API_KEY`, puis `uvicorn src.api.app:app --port 8000`.
3. Terminal 2 : `cd frontend && npm run dev`. Ouvrir `http://localhost:3000/eval?demo=1`.
4. Mode projecteur (touche `P`). Ne jamais afficher `.env`.

## Déroulé

| Temps | Écran | Action | Narration |
|---|---|---|---|
| 0:00–0:35 | `/eval`, System | Montrer la barre de provenance, `FAKE LLM`, `SYNTHETIC`, `LEAK` | « Le banc complet tourne avec un LLM simulé, 700 cas par tag. PaySim est synthétique, et ses soldes révèlent le label. La variante avec soldes alerte sur tous les cas : ce n'est pas une performance. » |
| 0:35–1:20 | `/eval`, A1 | IEEE seul | « Sur IEEE, la PR-AUC passe de 0,508 (tabulaire) à 0,637 avec le graphe et le comportement. L'essentiel du gain vient du graphe : 0,631 à lui seul. » |
| 1:20–1:45 | `/cases` `demo-ieee-approve-001`, puis `demo-ieee-velocity-001` | Comparer les routages | « Entité connue : plan court, le graphe n'est pas appelé. Pic de vélocité : CHALLENGE, avec les variables SHAP qui l'expliquent. » |
| 1:45–2:40 | `demo-ieee-ring-001` | Plan, routage, preuves, coûts, garde-fou | « Le LLM ne calcule aucun score. Les outils produisent `p_fraud` et quatre coûts ; la barre la plus courte gagne. Anneau d'appareil partagé : HOLD, donc un humain décide. » |
| 2:40–3:20 | `/queue` | Approuver `demo-ieee-ring-001`, note « anneau confirmé » | « Le graphe s'est arrêté sur un `interrupt`. Son état est dans SQLite : il survit à un redémarrage. Sans réponse, le défaut est CHALLENGE, jamais un blocage automatique. » |
| 3:20–3:50 | `demo-ieee-followup-001` | Carte des cas similaires | « Ce cas partage le composant de l'anneau. La mémoire ne remonte que les cas étiquetés avant sa date. » |
| 3:50–4:30 | `demo-ieee-injection-001` | `DeviceInfo`, puis `OVERRIDDEN` | « Le texte libre est nettoyé et exclu du prompt. La proposition APPROVE affichée ici est **simulée** : elle montre le garde-fou qui la refuse. La robustesse mesurée est dans l'onglet Injection. » |
| 4:30–5:00 | `demo-ieee-outage-001`, `/traces` | Montrer `Degraded` et l'événement `fallback` | « Panne Neo4j simulée : aucun score inventé, une règle déterministe escalade vers un humain. Chaque étape est tracée. » |

En réserve pour les questions : `demo-paysim-mule-001` (`mule_chain` → BLOCK, synthétique), `/graph`, `/drift` (scénario de dérive injecté).

**Test LLM réel (si on demande) :** onglet « Live LLM subset » : Groq `openai/gpt-oss-120b`, 30 cas IEEE, schéma `Plan` seulement, 30/30 valides. « Cela montre qu'un vrai modèle produit un plan valide, pas que ses décisions sont bonnes. »

## Plan B (hors ligne)

| Panne | Repli |
|---|---|
| Pas de réseau / quota Groq | Aucun impact : le mode `cached` ne fait aucun appel. |
| Neo4j ou Docker absent | Aucun impact sur l'API. Le voisinage des cas de démo est **illustratif** (`illustrative: true`) : le dire. |
| Frontend en panne | `http://localhost:8000/docs` : `GET /queue`, `POST /queue/{case_id}/resume`, `GET /traces`. |
| API en panne | `python scripts/demo_replay.py --mode cached`, puis ouvrir `reports/traces/demo_replay.jsonl`, `data/demo/demo_cases.jsonl` et les tableaux de `reports/tables/`. |
| File déjà résolue | Arrêter l'API, relancer le script, redémarrer (environ 1 min). |
