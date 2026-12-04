# REWEAR — résultats du benchmark WARDROBE-PLAN

Mesures réelles, aucune valeur simulée. Générées à partir des exécutions brutes de `benchmark/results/raw/*.jsonl` par `python -m benchmark.evaluate` (fichiers sources : `benchmark/results/summary.csv`, `summary.json`, `per_request.csv`) et de `evaluation/live_results.csv`. Intervalles de confiance à 95 % entre crochets (Wilson pour les taux, bootstrap pour les moyennes). Machine : processeur 8 cœurs, sans GPU, `qwen2.5:7b` via Ollama.

## Synthèse

Machine : processeur 8 cœurs, sans GPU, `qwen2.5:7b` via Ollama. Tableaux complets : `benchmark/results/comparison.md`, `summary.csv`, `summary.json`, `per_request.csv`.

**Ce qui a été exécuté :** S0 et S3 sur les 150 demandes ; S1, S2 et S4 sur 18 demandes (garde-robe W1, 2 par case horizon × complexité) ; S4 aussi sur 18 demandes **jamais vues** des garde-robes W2 à W5 (voir plus bas). S3 et S4 ont été mesurés avec la version finale du code (après les deux corrections décrites plus bas) ; les mesures d'avant sont gardées dans `benchmark/results/raw_avant_corrections/`.

| Mesure | S0 (n=150) | S1 (n=18) | S2 (n=18) | S3 (n=150) | S4 (n=18, W1) |
|---|---|---|---|---|---|
| Résultat correct | 100 % [98, 100] | 27,8 % [12, 51] | 61,1 % [39, 80] | 100 % [98, 100] | **94,4 % [74, 99]** |
| Contraintes dures respectées (demandes faisables) | 100 % | 33,3 % [15, 58] | 73,3 % [48, 89] | 100 % | 93,3 % [70, 99] |
| Infaisabilité détectée | 12/12 | 0/3 | 0/3 | 12/12 | 3/3 |
| F1 de compilation | — | — | 0,97 | — | 0,97 |
| Vêtements inventés | 0 % | 0 % | 0 % | 0 % | 0 % |
| Gini du port (plus bas = plus équilibré) | 0,499 | 0,549 | 0,484 | 0,468 | 0,416 |
| Tenues répétées par plan | 0,07 | 0,67 | 0,56 | **0,00** | **0,00** |
| Indicateur couleurs | 0,77 | 0,75 | 0,76 | 0,86 | 0,81 |
| Appels LLM par demande | 0 | 4,3 | 7,8 | 0 | 1,0 |
| Tokens de prompt par demande | 0 | 4 007 | 9 948 | 0 | 958 |
| Secondes par demande | 0,0 | 118 | 266 | 3,6 | 46,9 |

(S1, S2 et S4 portent sur les mêmes 18 demandes ; S0 et S3 sur ces mêmes 18 donnent aussi 100 % : voir le tableau « head-to-head » de `results.md`.)

### Effet des deux corrections (mêmes demandes, avant → après)

| | S4 avant | S4 après | S3 avant | S3 après |
|---|---|---|---|---|
| Résultat correct | 88,9 % (16/18) | **94,4 % (17/18)** | 100 % | 100 % |
| Formalité respectée (par vêtement) | 98,4 % | 100 % | 100 % | 100 % |
| Tenues répétées par plan | 0,67 | **0,00** | 0,09 | **0,00** |
| Gini du port | 0,441 | 0,416 | 0,465 | 0,468 |
| Secondes par demande | 55,4 | 46,9 | 3,6 | 3,6 |

1. **Jour formel ancré en Python** (`anchor_formality` dans `horizon.py`) : une phrase qui cite un seul jour et un événement formel (entretien, cérémonie, réunion, mariage…) rend ce jour formel. Jamais l'inverse ; phrases négatives ignorées ; aucun jour ajouté. Corrige R071 (« job interview on Wednesday » compilé en décontracté). Sur les 150 demandes, la règle ne contredit aucune contrainte de référence (résultat optimiste : les demandes viennent des mêmes modèles de phrases).
2. **Pénalité de tenue répétée** dans CP-SAT (`outfit_repeat`, poids 2,0) : chaque paire de jours avec le même haut, bas et chaussures est pénalisée. Avant, seule la réutilisation de chaque vêtement l'était, et les notes LLM rendaient rentable de refaire la meilleure tenue. Limite : avec des notes extrêmes (1,0 contre 0,3), la pénalité ne compense plus.

L'erreur restante de S4 (R121) est une erreur de compilation : une exclusion (« beige bomber jacket ») attribuée au mauvais vêtement.

### Contrôle sur des demandes jamais vues (W2 à W5)
Les deux corrections ont été conçues en regardant les 18 demandes de W1 : leur gain y est optimiste. S4 a donc été mesuré ensuite, sans aucune modification du code, sur 18 autres demandes (garde-robes W2 à W5, 2 par case horizon × complexité). Les notes de compatibilité LLM ont ensuite été calculées pour W2 à W5 et S4 a été relancé avec elles (chiffres ci-dessous) ; l'ablation avec/sans notes est plus bas.

| | S1 (LLM seul) | S2 (LLM + validateur) | S4 sur W1 (vu) | **S4 sur W2-W5 (jamais vu)** | S0, mêmes demandes | S3, mêmes demandes |
|---|---|---|---|---|---|---|
| Demandes | 18 | 18 | 18 | 18 | 18 | 18 |
| Résultat correct | 5,6 % [1, 26] | 33,3 % [16, 56] | 94,4 % [74, 99] | **88,9 % [67, 97]** | 100 % | 100 % |
| F1 de compilation | — | 0,94 | 0,97 | 0,94 [0,89, 0,98] | — | — |
| Tenues répétées par plan | 0,17 | 0,39 | 0,00 | 0,00 | 0,00 | 0,00 |
| Appels LLM par demande | 4,3 | 9,8 | 1,0 | 1,0 | 0 | 0 |
| Secondes par demande | 117 | 310 | 46,9 | 40,6 | 0,0 | 5,0 |

S1 s'effondre sur les garde-robes plus grandes (1 demande correcte sur 18, contre 5 sur 18 sur W1). S2 tombe à 33 % sur les demandes jamais vues (61 % sur W1), alors qu'il compile aussi bien que S4 (F1 0,94 dans les deux cas) : ses erreurs viennent du choix des tenues par le LLM, que les tours de correction ne rattrapent pas sur les plans de 7 jours. Il fait 10 fois plus d'appels LLM et 16 fois plus de tokens de prompt (15 737 contre 1 139) que S4, pour 6 fois plus de temps.

Les 18 demandes jamais vues sont toutes faisables : la détection d'infaisabilité n'y est pas testée. Les 2 erreurs sont encore des erreurs de compilation, que les corrections ne couvrent pas : R003 (« Plan an outfit for Thursday » compilé en 2 jours) ; R109 (vendredi mis en formel sans raison, une exclusion attribuée au mauvais vêtement). Elles n'ont **pas** été corrigées, pour garder ce contrôle honnête.

#### Ablation : S4 avec ou sans notes de compatibilité LLM (18 demandes W2-W5)
| | sans notes | avec notes |
|---|---|---|
| Résultat correct | 16/18 (88,9 % [67, 97]) | 16/18 (88,9 % [67, 97]) |
| Proxy règles de couleur (indépendant) | 0,77 | 0,83 |
| Couverture de la garde-robe par plan | 28,3 % | 31,4 % |
| Gini du port | 0,568 | 0,517 |
| Proxy compatibilité LLM (circulaire : S4 l'optimise) | 0,64 | 0,88 |
| Secondes par demande | 49,9 | 40,6 |

Même exactitude et mêmes erreurs (la compatibilité est un terme souple). Les notes améliorent les proxys et la rotation, mais sans notes humaines on ne peut pas affirmer que les tenues sont plus belles. Les deux ordres de notation divergent sur 67 à 73 % des paires de W2 à W5 (71 % sur W1). Détail : `benchmark/results/ablation/ablation.md`.

### Évaluation en direct (`evaluation/live.py`, code final)
10 cas réalistes + 5 demandes ambiguës, « aujourd'hui » fixé à un lundi. Résultats dans `evaluation/live_results.csv` (ancienne version gardée dans `live_results_avant_horizon.csv`).

| Méthode | Avant `horizon.py` | Code final | Temps moyen |
|---|---|---|---|
| Direct (le LLM écrit les tenues) | 2/5 | 2/5 | 52 s |
| **Structuré (REWEAR, par défaut)** | 7/10 | **10/10** | 15,5 s |
| Appel d'outils natif (expérimental) | 6/10 | 5/10 | 113 s |

Les 5 demandes ambiguës sont interceptées par le précontrôle dans les deux modes (0 s, aucun appel LLM). Le mode d'appel d'outils natif reste peu fiable avec un modèle 7B (plan non vérifié, limite d'appels atteinte) : il reste marqué expérimental.

### À retenir
- **Séparer compilation (LLM) et planification (solveur) est ce qui fait la différence.** Avec le même modèle et les mêmes 18 demandes : S1 (le LLM choisit les tenues) 5/18 ; S2 (le LLM choisit, le validateur lui renvoie ses erreurs) 11/18, avec 8 fois plus d'appels et 10 fois plus de tokens que S4 ; S4 17/18 avec un seul appel. **Seuls les systèmes avec solveur détectent les demandes impossibles** (S1 et S2 : 0 sur 3).
- S2 et S4 compilent aussi bien l'un que l'autre (F1 0,97) : l'écart vient du choix des tenues, pas de la compréhension de la demande.
- **CP-SAT vs retour arrière** (150 demandes) : même exactitude, port plus équilibré (Gini 0,468 contre 0,499), meilleur indicateur couleurs (0,86 contre 0,77), plus aucune tenue répétée, 3,6 s par demande (les garde-robes de 40-50 vêtements atteignent la limite de 10 s : la solution est alors bonne mais pas prouvée optimale).
- **Biais du LLM noteur** (W1, 284 notes, 142 paires notées dans les deux sens) : les deux sens sont en désaccord sur 71 % des paires (écart moyen 1,02 point sur 5), et les notes baissent avec la position dans la liste (r = −0,30). La moyenne des deux sens réduit ce biais sans le supprimer. Coût : 77 appels pour W1 (~9 s chacun) ; W2 à W5 n'ont pas été notées (90 à 147 appels chacune).

## Limites connues (à garder en tête)

- **Pas de notes humaines** : la corrélation entre la compatibilité LLM et le jugement humain n'est pas mesurée (`python -m benchmark.human_ratings export` prépare le fichier à remplir).
- **Échantillons LLM petits** (18 demandes par système, 36 pour S4) à cause de la lenteur du processeur : les intervalles de confiance sont larges. Les corrections ont été décidées après avoir vu les 18 demandes de W1 ; le contrôle sur W2 à W5 (88,9 %) est la mesure à citer.
- S1, S2 et S4 ont 36 demandes chacun (18 sur W1, 18 sur W2 à W5) ; la compatibilité LLM n'a été calculée que pour W1.
- L'esthétique n'est mesurée que par des **indicateurs automatiques** ; l'indicateur « compatibilité LLM » utilise la même matrice que S4 optimise, il est donc circulaire pour S4.
- Les prévisions météo du benchmark sont **synthétiques** (entrée du benchmark, pas une mesure).
- Le précontrôle et le contrôle d'ancrage sont des **heuristiques par mots-clés**.
- « Trois tenues formelles, entretien vendredi » : les jours ajoutés par l'horizon deviennent décontractés.
- Les noms de vêtements restent en anglais dans les demandes en français.
- La chaleur est une échelle simplifiée 1–3 ; la formalité est juste « casual » / « formal » ; pas de pluie, pas d'images.

## Tableaux détaillés (sortie de `benchmark.evaluate`, en anglais)

Note : dans « Every request each system was run on », S1, S2 et S4 comptent 36 demandes chacun (W1 + W2-W5) ; le tableau « Development vs held-out » les sépare.
#### Head-to-head on the 36 requests run by every system

| Metric | S0 | S1 | S2 | S3 | S4 |
|---|---|---|---|---|---|
| Requests | 36 | 36 | 36 | 36 | 36 |
| Correct outcome | 100.0% [90%, 100%] (n=36) | 16.7% [8%, 32%] (n=36) | 47.2% [32%, 63%] (n=36) | 100.0% [90%, 100%] (n=36) | 91.7% [78%, 97%] (n=36) |
| Hard-constraint satisfaction (feasible requests) | 100.0% [90%, 100%] (n=33) | 18.2% [9%, 34%] (n=33) | 51.5% [35%, 67%] (n=33) | 100.0% [90%, 100%] (n=33) | 90.9% [76%, 97%] (n=33) |
| Infeasibility detected (infeasible requests) | 100.0% [44%, 100%] (n=3) | 0.0% [0%, 56%] (n=3) | 0.0% [0%, 56%] (n=3) | 100.0% [44%, 100%] (n=3) | 100.0% [44%, 100%] (n=3) |
| Per-constraint: days | 100.0% [90%, 100%] (n=33) | 77.8% [62%, 88%] (n=36) | 94.4% [82%, 98%] (n=36) | 100.0% [90%, 100%] (n=33) | 97.0% [85%, 99%] (n=33) |
| Per-constraint: complete | 100.0% [97%, 100%] (n=121) | 80.3% [73%, 86%] (n=132) | 78.8% [71%, 85%] (n=132) | 100.0% [97%, 100%] (n=121) | 100.0% [97%, 100%] (n=121) |
| Per-constraint: formality | 100.0% [99%, 100%] (n=390) | 81.5% [77%, 85%] (n=401) | 95.1% [92%, 97%] (n=386) | 100.0% [99%, 100%] (n=417) | 99.1% [98%, 100%] (n=446) |
| Per-constraint: warmth | 100.0% [97%, 100%] (n=121) | 74.2% [66%, 81%] (n=132) | 78.0% [70%, 84%] (n=132) | 100.0% [97%, 100%] (n=121) | 100.0% [97%, 100%] (n=121) |
| Per-constraint: exclusions | 100.0% [99%, 100%] (n=390) | 99.3% [98%, 100%] (n=401) | 100.0% [99%, 100%] (n=386) | 100.0% [99%, 100%] (n=417) | 99.6% [98%, 100%] (n=446) |
| Per-constraint: availability | 100.0% [99%, 100%] (n=390) | 100.0% [99%, 100%] (n=401) | 100.0% [99%, 100%] (n=386) | 100.0% [99%, 100%] (n=417) | 100.0% [99%, 100%] (n=446) |
| Per-constraint: no_repeat | 100.0% [96%, 100%] (n=82) | 53.3% [43%, 63%] (n=90) | 86.7% [78%, 92%] (n=90) | 100.0% [96%, 100%] (n=82) | 100.0% [96%, 100%] (n=82) |
| Per-constraint: wear_limit | 100.0% [94%, 100%] (n=66) | 84.8% [72%, 92%] (n=46) | 91.3% [80%, 97%] (n=46) | 100.0% [95%, 100%] (n=70) | 100.0% [95%, 100%] (n=79) |
| Plans with invented items | 0.0% [0%, 10%] (n=33) | 16.7% [8%, 32%] (n=36) | 22.2% [12%, 38%] (n=36) | 0.0% [0%, 10%] (n=33) | 0.0% [0%, 10%] (n=33) |
| Compilation precision | — | — | 0.95 [0.92, 0.98] | — | 0.96 [0.93, 0.98] |
| Compilation recall | — | — | 0.96 [0.92, 0.98] | — | 0.96 [0.93, 0.98] |
| Compilation F1 | — | — | 0.95 [0.93, 0.98] | — | 0.96 [0.93, 0.98] |
| Distinct garments / slots | 91.6% [86.3%, 96.4%] | 61.7% [50.1%, 72.8%] | 58.8% [45.8%, 71.0%] | 91.9% [87.0%, 96.6%] | 89.3% [83.4%, 94.7%] |
| Wardrobe coverage per plan | 29.2% [23.6%, 34.9%] | 21.2% [16.6%, 25.9%] | 21.5% [16.3%, 26.7%] | 31.5% [25.7%, 37.3%] | 33.0% [26.6%, 39.0%] |
| Gini of wear (per wardrobe, mean) | 0.532 | 0.714 | 0.683 | 0.486 | 0.497 |
| Repeated outfits per plan | 0.12 [0.00, 0.33] | 0.42 [0.14, 0.78] | 0.47 [0.19, 0.78] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| Aesthetic: colour rules (proxy) | 0.79 [0.78, 0.80] | 0.74 [0.73, 0.76] | 0.76 [0.75, 0.78] | 0.85 [0.83, 0.86] | 0.82 [0.80, 0.84] |
| Aesthetic: LLM compatibility (proxy) | 0.66 [0.63, 0.68] | 0.60 [0.56, 0.64] | 0.60 [0.58, 0.63] | 0.68 [0.64, 0.71] | 0.86 [0.84, 0.88] |
| LLM calls per request | 0.0 [0.0, 0.0] | 4.3 [3.6, 5.1] | 8.8 [6.6, 11.1] | 0.0 [0.0, 0.0] | 1.0 [1.0, 1.0] |
| Prompt tokens per request | 0 [0, 0] | 4492 [3433, 5526] | 12843 [9113, 16639] | 0 [0, 0] | 1048 [1012, 1086] |
| Completion tokens per request | 0 [0, 0] | 233 [185, 281] | 632 [466, 802] | 0 [0, 0] | 120 [104, 137] |
| Seconds per request | 0.0 [0.0, 0.0] | 117.5 [97.2, 137.3] | 287.9 [204.9, 380.0] | 3.4 [2.0, 4.8] | 43.8 [38.7, 48.7] |

#### Every request each system was run on

| Metric | S0 | S1 | S2 | S3 | S4 |
|---|---|---|---|---|---|
| Requests | 150 | 36 | 36 | 150 | 36 |
| Correct outcome | 100.0% [98%, 100%] (n=150) | 16.7% [8%, 32%] (n=36) | 47.2% [32%, 63%] (n=36) | 100.0% [98%, 100%] (n=150) | 91.7% [78%, 97%] (n=36) |
| Hard-constraint satisfaction (feasible requests) | 100.0% [97%, 100%] (n=138) | 18.2% [9%, 34%] (n=33) | 51.5% [35%, 67%] (n=33) | 100.0% [97%, 100%] (n=138) | 90.9% [76%, 97%] (n=33) |
| Infeasibility detected (infeasible requests) | 100.0% [76%, 100%] (n=12) | 0.0% [0%, 56%] (n=3) | 0.0% [0%, 56%] (n=3) | 100.0% [76%, 100%] (n=12) | 100.0% [44%, 100%] (n=3) |
| Per-constraint: days | 100.0% [97%, 100%] (n=138) | 77.8% [62%, 88%] (n=36) | 94.4% [82%, 98%] (n=36) | 100.0% [97%, 100%] (n=138) | 97.0% [85%, 99%] (n=33) |
| Per-constraint: complete | 100.0% [99%, 100%] (n=506) | 80.3% [73%, 86%] (n=132) | 78.8% [71%, 85%] (n=132) | 100.0% [99%, 100%] (n=506) | 100.0% [97%, 100%] (n=121) |
| Per-constraint: formality | 100.0% [100%, 100%] (n=1651) | 81.5% [77%, 85%] (n=401) | 95.1% [92%, 97%] (n=386) | 100.0% [100%, 100%] (n=1791) | 99.1% [98%, 100%] (n=446) |
| Per-constraint: warmth | 100.0% [99%, 100%] (n=506) | 74.2% [66%, 81%] (n=132) | 78.0% [70%, 84%] (n=132) | 100.0% [99%, 100%] (n=506) | 100.0% [97%, 100%] (n=121) |
| Per-constraint: exclusions | 100.0% [100%, 100%] (n=1651) | 99.3% [98%, 100%] (n=401) | 100.0% [99%, 100%] (n=386) | 100.0% [100%, 100%] (n=1791) | 99.6% [98%, 100%] (n=446) |
| Per-constraint: availability | 100.0% [100%, 100%] (n=1651) | 100.0% [99%, 100%] (n=401) | 100.0% [99%, 100%] (n=386) | 100.0% [100%, 100%] (n=1791) | 100.0% [99%, 100%] (n=446) |
| Per-constraint: no_repeat | 100.0% [99%, 100%] (n=342) | 53.3% [43%, 63%] (n=90) | 86.7% [78%, 92%] (n=90) | 100.0% [99%, 100%] (n=342) | 100.0% [96%, 100%] (n=82) |
| Per-constraint: wear_limit | 100.0% [99%, 100%] (n=354) | 84.8% [72%, 92%] (n=46) | 91.3% [80%, 97%] (n=46) | 100.0% [99%, 100%] (n=364) | 100.0% [95%, 100%] (n=79) |
| Plans with invented items | 0.0% [0%, 3%] (n=138) | 16.7% [8%, 32%] (n=36) | 22.2% [12%, 38%] (n=36) | 0.0% [0%, 3%] (n=138) | 0.0% [0%, 10%] (n=33) |
| Compilation precision | — | — | 0.95 [0.92, 0.98] | — | 0.96 [0.93, 0.98] |
| Compilation recall | — | — | 0.96 [0.92, 0.98] | — | 0.96 [0.93, 0.98] |
| Compilation F1 | — | — | 0.95 [0.93, 0.98] | — | 0.96 [0.93, 0.98] |
| Distinct garments / slots | 91.3% [88.9%, 93.7%] | 61.7% [50.1%, 72.8%] | 58.8% [45.8%, 71.0%] | 91.6% [89.3%, 93.9%] | 89.3% [83.4%, 94.7%] |
| Wardrobe coverage per plan | 26.7% [24.0%, 29.4%] | 21.2% [16.6%, 25.9%] | 21.5% [16.3%, 26.7%] | 29.3% [26.5%, 32.1%] | 33.0% [26.6%, 39.0%] |
| Gini of wear (per wardrobe, mean) | 0.499 | 0.714 | 0.683 | 0.468 | 0.497 |
| Repeated outfits per plan | 0.07 [0.02, 0.14] | 0.42 [0.14, 0.78] | 0.47 [0.19, 0.78] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| Aesthetic: colour rules (proxy) | 0.77 [0.76, 0.78] | 0.74 [0.73, 0.76] | 0.76 [0.75, 0.78] | 0.86 [0.85, 0.86] | 0.82 [0.80, 0.84] |
| Aesthetic: LLM compatibility (proxy) | 0.65 [0.63, 0.66] | 0.60 [0.56, 0.64] | 0.60 [0.58, 0.63] | 0.70 [0.69, 0.72] | 0.86 [0.84, 0.88] |
| LLM calls per request | 0.0 [0.0, 0.0] | 4.3 [3.6, 5.1] | 8.8 [6.6, 11.1] | 0.0 [0.0, 0.0] | 1.0 [1.0, 1.0] |
| Prompt tokens per request | 0 [0, 0] | 4492 [3433, 5526] | 12843 [9113, 16639] | 0 [0, 0] | 1048 [1012, 1086] |
| Completion tokens per request | 0 [0, 0] | 233 [185, 281] | 632 [466, 802] | 0 [0, 0] | 120 [104, 137] |
| Seconds per request | 0.0 [0.0, 0.0] | 117.5 [97.2, 137.3] | 287.9 [204.9, 380.0] | 3.6 [2.9, 4.3] | 43.8 [38.7, 48.7] |

#### Development requests (W1, seen while fixing) vs held-out requests (W2-W5)

| Metric | S1 W1 (dev) | S1 W2-W5 (held-out) | S0 same held-out | S3 same held-out | S2 W1 (dev) | S2 W2-W5 (held-out) | S4 W1 (dev) | S4 W2-W5 (held-out) |
|---|---|---|---|---|---|---|---|---|
| Requests | 18 | 18 | 18 | 18 | 18 | 18 | 18 | 18 |
| Correct outcome | 27.8% [12%, 51%] (n=18) | 5.6% [1%, 26%] (n=18) | 100.0% [82%, 100%] (n=18) | 100.0% [82%, 100%] (n=18) | 61.1% [39%, 80%] (n=18) | 33.3% [16%, 56%] (n=18) | 94.4% [74%, 99%] (n=18) | 88.9% [67%, 97%] (n=18) |
| Hard-constraint satisfaction (feasible requests) | 33.3% [15%, 58%] (n=15) | 5.6% [1%, 26%] (n=18) | 100.0% [82%, 100%] (n=18) | 100.0% [82%, 100%] (n=18) | 73.3% [48%, 89%] (n=15) | 33.3% [16%, 56%] (n=18) | 93.3% [70%, 99%] (n=15) | 88.9% [67%, 97%] (n=18) |
| Infeasibility detected (infeasible requests) | 0.0% [0%, 56%] (n=3) | — | — | — | 0.0% [0%, 56%] (n=3) | — | 100.0% [44%, 100%] (n=3) | — |
| Per-constraint: days | 72.2% [49%, 88%] (n=18) | 83.3% [61%, 94%] (n=18) | 100.0% [82%, 100%] (n=18) | 100.0% [82%, 100%] (n=18) | 94.4% [74%, 99%] (n=18) | 94.4% [74%, 99%] (n=18) | 100.0% [80%, 100%] (n=15) | 94.4% [74%, 99%] (n=18) |
| Per-constraint: complete | 90.9% [82%, 96%] (n=66) | 69.7% [58%, 79%] (n=66) | 100.0% [94%, 100%] (n=66) | 100.0% [94%, 100%] (n=66) | 100.0% [94%, 100%] (n=66) | 57.6% [46%, 69%] (n=66) | 100.0% [93%, 100%] (n=55) | 100.0% [94%, 100%] (n=66) |
| Per-constraint: formality | 83.7% [78%, 88%] (n=227) | 78.7% [72%, 84%] (n=174) | 100.0% [98%, 100%] (n=215) | 100.0% [98%, 100%] (n=238) | 94.3% [91%, 97%] (n=245) | 96.5% [92%, 98%] (n=141) | 100.0% [98%, 100%] (n=194) | 98.4% [96%, 99%] (n=252) |
| Per-constraint: warmth | 84.8% [74%, 92%] (n=66) | 63.6% [52%, 74%] (n=66) | 100.0% [94%, 100%] (n=66) | 100.0% [94%, 100%] (n=66) | 100.0% [94%, 100%] (n=66) | 56.1% [44%, 67%] (n=66) | 100.0% [93%, 100%] (n=55) | 100.0% [94%, 100%] (n=66) |
| Per-constraint: exclusions | 98.7% [96%, 100%] (n=227) | 100.0% [98%, 100%] (n=174) | 100.0% [98%, 100%] (n=215) | 100.0% [98%, 100%] (n=238) | 100.0% [98%, 100%] (n=245) | 100.0% [97%, 100%] (n=141) | 99.5% [97%, 100%] (n=194) | 99.6% [98%, 100%] (n=252) |
| Per-constraint: availability | 100.0% [98%, 100%] (n=227) | 100.0% [98%, 100%] (n=174) | 100.0% [98%, 100%] (n=215) | 100.0% [98%, 100%] (n=238) | 100.0% [98%, 100%] (n=245) | 100.0% [97%, 100%] (n=141) | 100.0% [98%, 100%] (n=194) | 100.0% [98%, 100%] (n=252) |
| Per-constraint: no_repeat | 52.2% [38%, 66%] (n=46) | 54.5% [40%, 68%] (n=44) | 100.0% [92%, 100%] (n=44) | 100.0% [92%, 100%] (n=44) | 82.6% [69%, 91%] (n=46) | 90.9% [79%, 96%] (n=44) | 100.0% [91%, 100%] (n=38) | 100.0% [92%, 100%] (n=44) |
| Per-constraint: wear_limit | 83.3% [61%, 94%] (n=18) | 85.7% [69%, 94%] (n=28) | 100.0% [93%, 100%] (n=52) | 100.0% [93%, 100%] (n=49) | 85.7% [65%, 95%] (n=21) | 96.0% [80%, 99%] (n=25) | 100.0% [85%, 100%] (n=21) | 100.0% [94%, 100%] (n=58) |
| Plans with invented items | 0.0% [0%, 18%] (n=18) | 33.3% [16%, 56%] (n=18) | 0.0% [0%, 18%] (n=18) | 0.0% [0%, 18%] (n=18) | 0.0% [0%, 18%] (n=18) | 44.4% [25%, 66%] (n=18) | 0.0% [0%, 20%] (n=15) | 0.0% [0%, 18%] (n=18) |
| Compilation precision | — | — | — | — | 0.97 [0.94, 0.99] | 0.94 [0.89, 0.98] | 0.97 [0.94, 0.99] | 0.94 [0.89, 0.99] |
| Compilation recall | — | — | — | — | 0.98 [0.95, 0.99] | 0.93 [0.88, 0.98] | 0.98 [0.95, 0.99] | 0.94 [0.88, 0.99] |
| Compilation F1 | — | — | — | — | 0.97 [0.95, 0.99] | 0.94 [0.88, 0.98] | 0.97 [0.95, 0.99] | 0.94 [0.89, 0.98] |
| Distinct garments / slots | 73.5% [61.3%, 86.0%] | 50.0% [32.2%, 68.2%] | 95.3% [90.5%, 99.0%] | 95.5% [90.8%, 99.1%] | 71.5% [60.8%, 82.6%] | 46.0% [27.6%, 65.6%] | 87.0% [76.5%, 95.8%] | 91.2% [84.2%, 97.2%] |
| Wardrobe coverage per plan | 26.2% [20.0%, 32.7%] | 16.1% [9.7%, 22.7%] | 27.4% [19.0%, 35.3%] | 30.7% [21.9%, 38.8%] | 28.0% [22.0%, 33.9%] | 15.0% [7.6%, 23.3%] | 34.8% [25.7%, 44.5%] | 31.4% [22.5%, 39.8%] |
| Gini of wear (per wardrobe, mean) | 0.549 | 0.755 | 0.561 | 0.497 | 0.484 | 0.733 | 0.416 | 0.517 |
| Repeated outfits per plan | 0.67 [0.11, 1.33] | 0.17 [0.00, 0.33] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.56 [0.17, 1.00] | 0.39 [0.06, 0.83] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| Aesthetic: colour rules (proxy) | 0.75 [0.74, 0.76] | 0.74 [0.71, 0.76] | 0.79 [0.77, 0.80] | 0.87 [0.86, 0.88] | 0.76 [0.74, 0.78] | 0.76 [0.73, 0.80] | 0.81 [0.78, 0.84] | 0.83 [0.81, 0.85] |
| Aesthetic: LLM compatibility (proxy) | 0.56 [0.54, 0.58] | 0.66 [0.58, 0.73] | 0.65 [0.60, 0.69] | 0.68 [0.65, 0.72] | 0.58 [0.55, 0.61] | 0.63 [0.59, 0.68] | 0.84 [0.81, 0.87] | 0.88 [0.86, 0.90] |
| LLM calls per request | 4.3 [3.3, 5.3] | 4.3 [3.3, 5.4] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 7.8 [4.7, 11.0] | 9.8 [6.6, 13.0] | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| Prompt tokens per request | 4007 [2708, 5269] | 4977 [3400, 6567] | 0 [0, 0] | 0 [0, 0] | 9948 [5624, 14520] | 15737 [9988, 21647] | 958 [948, 967] | 1139 [1094, 1181] |
| Completion tokens per request | 225 [159, 289] | 241 [172, 308] | 0 [0, 0] | 0 [0, 0] | 528 [325, 739] | 736 [489, 984] | 123 [99, 146] | 118 [93, 142] |
| Seconds per request | 118.1 [89.4, 146.4] | 116.9 [90.7, 144.1] | 0.0 [0.0, 0.1] | 5.0 [2.8, 7.2] | 265.9 [142.8, 400.5] | 309.8 [195.0, 430.1] | 46.9 [38.5, 55.0] | 40.6 [34.5, 46.5] |

#### Compatibility vs human ratings
No human ratings collected yet (see `python -m benchmark.human_ratings export`).

#### LLM compatibility matrix

- W1: coverage 100%, pairs rated in both orders 142, order disagreement 71%, mean |difference| 1.02 points, position-rating correlation -0.301
- W2: coverage 100%, pairs rated in both orders 196, order disagreement 73%, mean |difference| 1.03 points, position-rating correlation -0.161
- W3: coverage 100%, pairs rated in both orders 259, order disagreement 73%, mean |difference| 0.98 points, position-rating correlation -0.166
- W4: coverage 100%, pairs rated in both orders 335, order disagreement 71%, mean |difference| 1.06 points, position-rating correlation -0.220
- W5: coverage 100%, pairs rated in both orders 411, order disagreement 67%, mean |difference| 1.01 points, position-rating correlation -0.180

# Ablation: LLM compatibility ratings in S4

Same 18 held-out requests (W2-W5), same code; only the availability of the cached pair ratings differs. The "LLM compatibility" aesthetic proxy is the quantity S4 optimises in the second condition, so it is circular there; the colour-rule proxy is independent of the LLM ratings.

#### S4 with vs without LLM compatibility

| Metric | S4 without LLM compatibility | S4 with LLM compatibility |
|---|---|---|
| Requests | 18 | 18 |
| Correct outcome | 88.9% [67%, 97%] (n=18) | 88.9% [67%, 97%] (n=18) |
| Hard-constraint satisfaction (feasible requests) | 88.9% [67%, 97%] (n=18) | 88.9% [67%, 97%] (n=18) |
| Infeasibility detected (infeasible requests) | — | — |
| Per-constraint: days | 94.4% [74%, 99%] (n=18) | 94.4% [74%, 99%] (n=18) |
| Per-constraint: complete | 100.0% [94%, 100%] (n=66) | 100.0% [94%, 100%] (n=66) |
| Per-constraint: formality | 98.6% [96%, 100%] (n=222) | 98.4% [96%, 99%] (n=252) |
| Per-constraint: warmth | 100.0% [94%, 100%] (n=66) | 100.0% [94%, 100%] (n=66) |
| Per-constraint: exclusions | 99.5% [97%, 100%] (n=222) | 99.6% [98%, 100%] (n=252) |
| Per-constraint: availability | 100.0% [98%, 100%] (n=222) | 100.0% [98%, 100%] (n=252) |
| Per-constraint: no_repeat | 100.0% [92%, 100%] (n=44) | 100.0% [92%, 100%] (n=44) |
| Per-constraint: wear_limit | 100.0% [93%, 100%] (n=52) | 100.0% [94%, 100%] (n=58) |
| Plans with invented items | 0.0% [0%, 18%] (n=18) | 0.0% [0%, 18%] (n=18) |
| Compilation precision | 0.94 [0.89, 0.99] | 0.94 [0.89, 0.99] |
| Compilation recall | 0.94 [0.88, 0.99] | 0.94 [0.88, 0.99] |
| Compilation F1 | 0.94 [0.89, 0.98] | 0.94 [0.89, 0.98] |
| Distinct garments / slots | 92.5% [85.9%, 98.1%] | 91.2% [84.2%, 97.2%] |
| Wardrobe coverage per plan | 28.3% [20.0%, 36.1%] | 31.4% [22.5%, 39.8%] |
| Gini of wear (per wardrobe, mean) | 0.568 | 0.517 |
| Repeated outfits per plan | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| Aesthetic: colour rules (proxy) | 0.77 [0.74, 0.80] | 0.83 [0.81, 0.85] |
| Aesthetic: LLM compatibility (proxy) | 0.64 [0.61, 0.66] | 0.88 [0.86, 0.90] |
| LLM calls per request | 1.0 [1.0, 1.0] | 1.0 [1.0, 1.0] |
| Prompt tokens per request | 1139 [1094, 1181] | 1139 [1094, 1181] |
| Completion tokens per request | 118 [93, 142] | 118 [93, 142] |
| Seconds per request | 49.9 [41.6, 57.5] | 40.6 [34.5, 46.5] |

## Reproduire

```powershell
.venv\Scripts\python -m benchmark.generate
.venv\Scripts\python -m benchmark.run --systems S0,S3
.venv\Scripts\python -m benchmark.run --systems S4 --build-compat --sample 2 --wardrobes W1
.venv\Scripts\python -m benchmark.run --systems S1,S2 --sample 2 --wardrobes W1
.venv\Scripts\python -m benchmark.run --systems S4 --sample 2 --wardrobes W2,W3,W4,W5
.venv\Scripts\python -m benchmark.run --systems S1,S2 --sample 2 --wardrobes W2,W3,W4,W5
.venv\Scripts\python -m benchmark.evaluate
.venv\Scripts\python evaluation\live.py
```
