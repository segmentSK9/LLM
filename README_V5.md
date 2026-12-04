# REWEAR — version actuelle (V5) : contexte pour l'équipe

Ce document résume où en est le projet, ce qui a changé en V4 et en V5 et pourquoi, les résultats mesurés, et ce qui reste fragile. Le `README.md` principal (en anglais) garde le détail technique de chaque version.

> **État git :** la V4 et la V5 sont dans le dossier de travail (branche `AmineV1`) mais **ne sont pas encore commitées**. Le dernier commit (`67f90eb`) correspond à la V3 + l'interface.

## Le projet en deux phrases

REWEAR planifie des tenues pour 1 à 7 jours à partir d'une garde-robe, de la météo réelle et d'une demande en langage naturel (« entretien mardi, mercredi froid »). Un LLM local (Ollama, `qwen2.5:7b`) traduit la demande en contraintes ; c'est **Python** qui cherche les tenues (solveur CP-SAT depuis la V5) et qui les **vérifie indépendamment**. Le LLM ne choisit jamais lui-même les vêtements.

```
demande ─► précontrôle (V4) ─► LLM : contraintes JSON ─► horizon Python (V5) ─► météo
                                                                               │
                         notes de compatibilité LLM (V5, en cache) ─┐          ▼
 retours utilisateur ─► préférences apprises (V5) ─────────────────►  CP-SAT (V5)
                                                                     │  infaisable ? → conflit minimal + relaxations
                                                                     ▼
              affichage ◄── contrôle d'ancrage (V4) ◄── validateur indépendant
```

## Historique des versions

| Version | Apport |
|---|---|
| V1 | Prototype : 18 vêtements, 3 jours (lundi–mercredi), LLM + outils Python, validateur indépendant |
| V2 | Garde-robe persistante modifiable, météo réelle Open-Meteo, planification 1–7 jours, règles de lessive, rotation des vêtements, historique |
| V3 | L'assistant IA gère aussi 1–7 jours et utilise la vraie prévision quand l'utilisateur ne donne pas de température |
| Interface | Refonte de l'interface Streamlit + tests de l'interface avec `AppTest` (météo simulée) |
| V4 | Précontrôle des demandes ambiguës, contrôle d'ancrage, vitesse, évaluation réelle (détails plus bas) |
| **V5** | Optimisation CP-SAT, compatibilité des vêtements notée par le LLM, apprentissage des préférences, diagnostic d'infaisabilité, benchmark WARDROBE-PLAN et comparaison de 4 systèmes |

## V5 : ce qui a été ajouté

### V5.1 Optimisation CP-SAT (`cpsat_planner.py`)
Le retour arrière trouvait *une* solution valide ; CP-SAT (Google OR-Tools, processeur seulement) cherche la **meilleure** selon un objectif pondéré : compatibilité des paires de vêtements, pénalité de répétition, utilisation équilibrée de la garde-robe, historique de port, préférences apprises, pénalité pour les vestes inutiles. Les contraintes dures (formalité, chaleur, exclusions, disponibilité, pas le même pantalon deux jours de suite, limites de port) restent dures. Le retour arrière est gardé comme référence (choix dans la barre latérale). Vérification : même décision faisable / infaisable que le retour arrière sur 300 cas aléatoires, et tous les plans passent le validateur.

### V5.2 Diagnostic d'infaisabilité
Chaque groupe de contraintes est relié à un littéral d'hypothèse. Si le problème est infaisable, CP-SAT donne les hypothèses en cause, réduites ensuite à un **ensemble conflictuel minimal** (ex. « jeudi formel + froid, mais le seul manteau formel est exclu »). L'application l'explique en clair et propose des relaxations testées (« autoriser le manteau noir », « mettre jeudi en décontracté »…) : seules celles qui rendent vraiment le plan faisable sont affichées.

### V5.3 Compatibilité notée par le LLM (`compatibility.py`)
Le LLM note de 1 à 5 chaque paire de vêtements pouvant être portés ensemble (haut/bas, haut/chaussures, etc., même formalité). Réduction du biais de position : chaque paire est notée **dans les deux sens** (A comme référence avec B dans la liste, puis l'inverse), les listes sont mélangées avec une graine fixe, et le score final est la moyenne. Les notes sont **en cache** sur disque (clé = modèle + version du prompt + attributs du vêtement), donc réutilisées entre les demandes et les redémarrages. Sans notes, des règles d'harmonie de couleurs servent de repli. Activable dans la barre latérale ; bouton « noter » dans l'onglet garde-robe.

### V5.4 Apprentissage des préférences (`preferences.py`)
Sous chaque tenue, un bouton **Feedback** (j'aime / je n'aime pas + raison facultative). Des règles par mots-clés (anglais et français), et en option une extraction par le LLM validée contre la garde-robe, mettent à jour des poids bornés : vêtement, couleur, neutre vs coloré, paires de couleurs. Ces poids entrent dans l'objectif comme **préférences souples**. Une phrase comme « je ne veux plus ce pull » crée une exclusion **en attente** : elle ne devient une contrainte dure qu'après confirmation explicite de l'utilisateur. Tout est visible et réversible (« Forget », « Allow again »).

### V5.5 Benchmark WARDROBE-PLAN (`benchmark/`)
5 garde-robes synthétiques de 30 à 50 vêtements, 150 demandes (horizons 1 / 3 / 7 jours, 50 chacun ; complexité L1 / L2 / L3 ; 20 % en français ; 12 volontairement infaisables), contraintes de référence annotées, graine fixe (génération reproductible à l'octet, testée), évaluation automatique. Systèmes comparés (même texte, garde-robe, date et prévision) :

| Système | Description |
|---|---|
| S0 | Contraintes de référence + retour arrière (base de comparaison) |
| S1 | LLM seul : il liste les jours puis choisit chaque tenue |
| S2 | LLM qui compile, planifie jour par jour, puis corrige avec les erreurs du validateur (2 tours) |
| S3 | Contraintes de référence + CP-SAT + règles de couleurs |
| S4 | REWEAR complet : précontrôle, compilation LLM, horizon, météo, CP-SAT + compatibilité LLM |

Métriques : satisfaction des contraintes dures et par contrainte, vêtements inventés, précision / rappel / F1 de la compilation, couverture de la garde-robe, Gini du port, tenues répétées, deux indicateurs esthétiques, appels LLM, tokens, temps, avec intervalles de confiance à 95 % (Wilson, bootstrap).

## V4 : ce qui ne marchait pas en V3 et ce qui a été corrigé

### V4.1. Les demandes ambiguës n'étaient pas refusées
**Avant :** « Use my favourite outfit. » → le LLM inventait un plan de 3 jours en tenue formelle, et le validateur le déclarait valide.
**Maintenant :** un précontrôle Python (`guard.py`) intercepte la demande **avant** d'appeler le LLM et demande une précision. Aucune tenue n'est affichée. Cas détectés (mots-clés anglais et français) :

| Cas | Exemple |
|---|---|
| Référence ambiguë | « ma tenue préférée », « comme d'habitude » |
| Contrainte non gérée | pluie / neige / imperméable, couleurs assorties, « stylé » |
| Trop de jours | « le mois prochain », « 10 tenues », « deux semaines » |
| Contradiction | « lundi à la fois décontracté et formel » |
| Trop vague | « Habille-moi correctement. » sans jour, occasion ni température |

Les 5 demandes ambiguës de `evaluation/ambiguous_requests.json` sont toutes interceptées.

### V4.2. Le validateur ne vérifiait que ce que le LLM avait compris
**Avant :** si le LLM comprenait mal, la tenue était quand même « vérifiée ».
**Maintenant :** après le LLM, un contrôle d'ancrage compare les contraintes compilées au texte de la demande et signale ce que l'utilisateur n'a pas demandé :
- un jour mis en **formel** sans occasion formelle (entretien, réunion, mariage…) ;
- une **chaleur imposée** sans température ni « froid / chaud » dans la demande ;
- un **vêtement exclu** que la demande ne mentionne pas ;
- des **pantalons répétés** autorisés sans que ce soit demandé ;
- un **nombre de jours** inattendu.

Le plan reste affiché, mais l'interface prévient en rouge : « The outfits pass verification, but the model may have misread your request ».

### V4.3. C'était lent (30 à 90 s par demande)
Deux causes mesurées :
- **Chargement à froid :** Ollama décharge le modèle après 5 minutes d'inactivité. L'application le précharge maintenant en arrière-plan au démarrage et le garde en mémoire 1 h (`LLM_KEEP_ALIVE` dans `.env`).
- **Prompt trop long :** toute la garde-robe était envoyée en JSON (~1 300 tokens), relus à chaque demande, ce qui est lent sur processeur. Le prompt ne contient plus que `id: nom (couleur catégorie)`, et la partie fixe est placée en tête pour profiter du cache d'Ollama.

Il reste la vitesse de génération (environ 4 tokens/s sur notre machine sans GPU).

### V4.4. L'évaluation avec le vrai LLM n'avait jamais été lancée
`evaluation/live.py` était obsolète depuis la V3 : la date du jour n'était pas fixée, donc la référence lundi–mercredi ne pouvait jamais correspondre. Il fixe maintenant « aujourd'hui » à un lundi, compare trois méthodes (génération directe par le LLM, mode structuré, appel d'outils natif) et vérifie que les demandes ambiguës se terminent par une demande de précision. Résultats : `evaluation/live_results.csv`.

## Résultats mesurés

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

## Ce qui marche (vérifié)

- Tous les tests automatiques passent (`python -m pytest -q`), dont l'interface (`AppTest`), le garde-fou, CP-SAT, la compatibilité, les préférences et le benchmark (LLM simulé dans les tests uniquement).
- Évaluation du moteur seul (sans LLM) : 15/15 (`python evaluation/run.py`).
- Météo Open-Meteo réelle : géocodage et prévision OK.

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

## Lancer le projet (Windows, processeur seulement)

```powershell
# Prérequis : Python 3.10+, Ollama lancé, puis : ollama pull qwen2.5:7b
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt   # inclut ortools
Copy-Item .env.example .env      # mettre LLM_MODEL=qwen2.5:7b
.venv\Scripts\python -m streamlit run app.py
```

Tests : `.venv\Scripts\python -m pytest -q`
Benchmark : voir la section « WARDROBE-PLAN benchmark » du `README.md` (S0/S3 en quelques minutes ; les systèmes avec LLM prennent environ 1 min par demande).

## Où regarder dans le code

| Fichier | Rôle |
|---|---|
| `cpsat_planner.py` | **V5.** Optimisation CP-SAT, diagnostic d'infaisabilité, relaxations |
| `compatibility.py` | **V5.** Notes de compatibilité LLM (cache, deux sens) et règles de couleurs |
| `preferences.py` | **V5.** Apprentissage des préférences à partir des retours |
| `horizon.py` | **V5.** Nombre de jours et premier jour calculés en Python à partir du texte |
| `llm.py` | **V5.** Appels Ollama, comptage des tokens et des appels |
| `benchmark/` | **V5.** Génération, systèmes S0–S4, métriques, évaluation |
| `guard.py` | **V4.** Précontrôle des demandes et contrôle d'ancrage |
| `agent.py` | Orchestration : mode structuré (par défaut) et appel d'outils natif |
| `llm_parser.py` | Prompt du compilateur, garde-robe résumée pour le LLM |
| `outfit_planner.py` / `validator.py` | Retour arrière (référence) / vérification indépendante |
| `weather.py` | Géocodage et prévision Open-Meteo |
| `store.py` | Garde-robe, historique et préférences dans `data/user/` |
| `app.py` | Interface Streamlit |
