# REWEAR : analyse d'écarts entre la proposition (CC1, Y. Hachguer) et le code

Date : 2026-12-14. Point de départ : commit `2e9c533` (branche `AmineV1`), 120 tests verts.

## 1. Architecture existante (flux d'exécution)

```
texte ─► guard.precheck (mots-clés, sans LLM) ─► LLM compile en JSON (agent.run_structured, schéma JSON)
      ─► horizon.normalize_horizon / anchor_formality (Python) ─► weather.apply_forecast
      ─► schema.check_request ─► planificateur (cpsat_planner.plan_cpsat | outfit_planner.plan_outfits)
      ─► validator.validate_plan (indépendant) ─► guard.grounding_warnings ─► app.py (Streamlit)
matrice de compatibilité : compatibility.CompatibilityMatrix (LLM, deux ordres, cache disque)
préférences : preferences.Preferences (règles + LLM optionnel, poids bornés, exclusions en attente)
benchmark : benchmark/generate.py → systems.py (S0–S4) → run.py → metrics.py / evaluate.py
```

## 2. Tableau d'écarts

| Exigence (proposition / cahier des charges) | État | Écart |
|---|---|---|
| Garde-robes synthétiques 30–50 vêtements, attributs catégorie, couleur, formalité, **saison**, chaleur, historique | Partiel | pas d'attribut saison ; pas d'attribut imperméable (la pluie de l'exemple de la proposition n'est pas modélisable) |
| 150 demandes, horizons 1/3/7 | Fait | — |
| Niveaux « 1, 3, 7 jours avec 1–2, 3–4, 5–7 contraintes dures » | **Divergent** | le code croise horizon × L1/L2/L3 ; le nombre de contraintes par demande n'est ni contrôlé ni annoté |
| Types de contraintes de la proposition : code vestimentaire, météo, « pas le même pantalon deux jours de suite », « porter les 3 vêtements les moins portés », « ne pas répéter le blazer », pluie | **Partiel** | seuls formalité, chaleur, exclusion d'un vêtement, pas de bas répété existent. Manquent : vêtements les moins portés, vêtement à porter une seule fois, vêtement imposé, couleur interdite, pluie |
| Contraintes de référence « annotées comme programmes » | Partiel | la référence est une requête JSON ; il n'y a pas de liste typée de contraintes vérifiables une par une |
| CP-SAT conjoint sur D jours, compatibilité, équilibre, répétitions | Fait | poids en dur dans le code (pas de configuration séparée) |
| Noyau insatisfiable + relaxations | Fait | explication par gabarit uniquement ; **pas d'explication rédigée par le LLM** ; pas de confirmation explicite avant d'appliquer une relaxation dans l'interface |
| Matrice de compatibilité LLM, deux ordres, cache | Fait | — |
| S1 LLM jour par jour | Fait | — |
| S2 LLM + retour du vérificateur | Fait | — |
| S3 « solveur avec contraintes écrites à la main, sans LLM » | **Divergent** | S3 reçoit les contraintes de **référence** (analyseur parfait) : il ne montre donc pas « ce que le LLM apporte en souplesse de langage ». Il faut un compilateur à règles (regex) sans LLM ; l'actuel devient l'oracle S3-gold |
| S4 REWEAR | Fait | — |
| Deux LLM (un ouvert, un par API), prompts identiques | **Manquant** | un seul modèle (`qwen2.5:7b`) ; pas de comparaison de modèles |
| Systèmes LLM sur les 150 demandes | **Manquant** | S1/S2/S4 tournés sur 36 demandes (processeur seul, ~1–5 min par demande) |
| Préférences : refus stockés, extraction, pénalités, réutilisation | Fait | **pas d'évaluation** : la proposition prévoit des personas scriptés pour mesurer l'adaptation |
| Métriques : succès strict et par contrainte, inventés, F1, utilisation, Gini, répétitions, coût | Fait | « utilisation sur 7 jours » non isolée ; pas de figures |
| Qualité humaine : 5 évaluateurs, 100 tenues, accord inter-évaluateurs, corrélation de rang avec C | **Manquant** | l'outil note 60 **paires** (pas des tenues), un seul évaluateur, 1 note sur 60 remplie ; pas d'accord inter-évaluateurs |
| GPU / modèles locaux, latence, mémoire GPU | **Manquant** | machine actuelle : Intel Iris Xe, **pas de GPU NVIDIA** ; rien ne mesure la latence ou la VRAM par modèle |
| Configuration séparée du code | Manquant | poids, limites de temps, graines dans le code |
| Graphiques de comparaison | Manquant | tableaux Markdown seulement |
| Rapport : H1, H2, H3 | Partiel | rapport ECAI existant, mais construit sur 18–36 demandes LLM et sans notes humaines |

## 3. Incohérences scientifiques relevées

1. **S3 utilise les contraintes de référence.** La comparaison S3 vs S4 mesure alors la qualité esthétique et le coût, pas l'apport du LLM pour comprendre la langue, contrairement à la proposition (« shows what the LLM adds: language flexibility and taste »).
2. **Niveaux de complexité** non conformes (horizon et complexité croisés au lieu des paliers 1–2 / 3–4 / 5–7 contraintes) : H1 (« se dégrade avec le nombre de contraintes et de jours ») ne peut pas être testée proprement sur le nombre de contraintes.
3. **Vocabulaire de contraintes trop étroit** : les contraintes dépendantes de l'historique (« les 3 vêtements les moins portés », « ne pas répéter le blazer »), centrales dans la proposition (point (ii) de « Our difference »), n'existent pas.
4. **H3 ne peut pas être testée** sans notes humaines ; la référence LLM (Claude) ne remplace pas des humains (déjà signalé, à garder).

## 4. Plan priorisé

| Phase | Contenu | Pourquoi d'abord |
|---|---|---|
| 1 | Configuration séparée ; schéma de contraintes v2 (pluie, couleur interdite, vêtement imposé, une seule fois, k moins portés) dans schéma, validateur, retour arrière, CP-SAT, diagnostic | tout le reste en dépend |
| 2 | Benchmark v2 : saison, imperméable, paliers 1–2 / 3–4 / 5–7, contraintes de référence typées (programmes), infaisabilités variées ; métriques par type ; archivage du v1 | conformité à l'objectif 1 |
| 3 | S3 à règles (sans LLM) + S3-gold oracle ; prompts S1/S2/S4 mis à jour ; plusieurs modèles par configuration ; résultats par modèle | conformité à l'objectif 3 |
| 4 | Explication LLM des infaisabilités (ancrée sur le noyau) + confirmation dans l'interface ; expérience d'adaptation par personas | P4, P5 |
| 5 | Protocole humain (100 tenues, 5 évaluateurs, accord, corrélation) ; graphiques ; banc de modèles (latence, VRAM, F1 de compilation) | H2, H3, objectif GPU |
| 6 | Exécutions, README, rapport H1/H2/H3 | livrables |

LoRA : seulement si le banc de modèles montre que la compilation (F1) est le goulot ; ce sera décidé sur les mesures de la phase 5.
