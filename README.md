# REWEAR — LLMs as constraint compilers for verified multi-day outfit planning

> **Current version: V6 (research implementation of the CC1 proposal).** Sections further down describe earlier versions (V1–V5) and are kept as history.
> Gap analysis against the proposal: `docs/ANALYSE_ECARTS.md`. Results: `benchmark/results/comparison.md`, figures in `benchmark/results/figures/`, report in `rapport/`.

## Research question and architecture
Does using the LLM as a **constraint compiler** for a CP-SAT solver, instead of as the planner, give multi-day plans that satisfy more constraints, invent fewer garments and use the wardrobe better, at equal quality?

```
request ─► precheck (rules) ─► LLM compiler (JSON schema v2) ─► horizon / formal-day rules (Python) ─► forecast warmth
                                                                                                   │
  LLM compatibility matrix C (offline, both orders, cached) ─┐                                     ▼
  learned preferences (refusals → soft penalties) ───────────┴──►  CP-SAT over all D days (cpsat_planner.py)
                                                                   │ infeasible → minimal unsat core → tested relaxations
                                                                   │              → LLM explanation (explain.py) → user confirms one
                                                                   ▼
                                                independent validator ─► plan + grounding warnings ─► Streamlit app
```

**Constraint vocabulary (schema v2, `schema.py`)**: per day dress code, minimum warmth, rain (waterproof jacket); excluded garments; forbidden colours; required garments (on a day or anywhere); garments not to repeat; the k least-worn garments; no same trousers on consecutive days; laundry limits and availability. Every hard-constraint group has a CP-SAT assumption literal, so an infeasible request yields a minimal conflicting set and single relaxations that are re-checked by the solver. Nothing is relaxed without the user's explicit confirmation (checkbox + "Replan" in the app).

**Soft objective**: LLM pair compatibility, wear balance (utilisation, history), repetition and repeated-outfit penalties, learned preferences. Weights, time limits and seeds live in `config/rewear.toml` (not in code).

## WARDROBE-PLAN v2 benchmark (`benchmark/`)
- `generate.py`: 5 synthetic wardrobes (30–50 garments: category, colour, formality, season, warmth, waterproof, style, wear history, laundry state) and 150 requests (20% French), **levels as in the proposal**: 1 day / 1–2 constraints, 3 days / 3–4, 7 days / 5–7. 12 requests are infeasible by construction (3 mechanisms). Byte-identical for a fixed seed.
- Gold constraints are **typed records checked by programs** (`checks.py`): one checker per constraint type plus implicit checks (days, complete outfits, availability, laundry, dress code, warmth, no repeated trousers).
- Every request has a **held-out paraphrase** (`text_paraphrase`, same gold constraints, different wording), written after the rule compiler was frozen: it measures language flexibility.
- The v1 benchmark and its results are archived in `benchmark/v1/`.

| System | What it is |
|---|---|
| S0 | gold constraints + backtracking (oracle baseline, no aesthetics) |
| S1 | LLM-only: the LLM picks the days, then one outfit per day |
| S2 | LLM compiles, LLM plans day by day, independent validator's violations sent back (2 repair rounds) |
| S3 | **no LLM**: hand-written rule compiler (`rule_compiler.py`) + CP-SAT + colour-harmony rules |
| S3o | gold constraints + CP-SAT + colour rules (S3 with a perfect parser) |
| S4 | REWEAR: LLM compiler + CP-SAT + LLM compatibility matrix |

Metrics (`metrics.py`, `evaluate.py`): correct outcome, strict hard-constraint satisfaction and per-constraint rate (by type), infeasibility detection, invented garments, compile precision/recall/F1/exact match, wardrobe coverage and Gini (per plan, 7-day plans, across plans), repeated outfits, aesthetic proxies, LLM calls, tokens, seconds — with Wilson / bootstrap 95% CIs, broken down by horizon, number of constraints and language.

Other experiments: `personas.py` (preference adaptation with 4 scripted personas, learning vs control), `model_bench.py` (compile accuracy, latency, tokens/s, model memory and VRAM per model), `human/` (blind outfit rating by ≥5 raters, Krippendorff's alpha, quality per system, Spearman with C vs colour rules), `plots.py` (figures).

## Results (V6, measured 15 Dec 2026)
Qwen2.5-7B (Ollama, Q4_K_M, temperature 0, one run) on a laptop CPU (i5-1135G7, 16 GB, **no NVIDIA GPU**). LLM systems ran on a stratified sample of 21 requests (3 per horizon × number-of-constraints cell); S0/S3/S3o on all 150. Full tables: `benchmark/results/comparison.md`; figures: `benchmark/results/figures/`; report: `rapport/rapport.tex`.

| System (21 requests) | Correct | Invented garments | Compile F1 | 7-day coverage | Repeated outfits | LLM calls | s / request |
|---|---|---|---|---|---|---|---|
| S1 LLM plans alone | 0/21 | 33% | — | 29% | 0.24 | 5.0 | 155 |
| S2 LLM plans + validator feedback | 3/21 | 19% | 0.92 | 31% | 0.33 | 10.5 | 383 |
| S3 rules, no LLM (template wording) | 21/21 | 0% | 1.00 | 53% | 0 | 0 | 4 |
| S3 rules, held-out paraphrases | 8/21 (47/150 overall) | 0% | 0.82 | 50% | 0 | 0 | 4 |
| **S4 REWEAR** | **15/21** | **0%** | 0.92 | 50% | 0 | 1 | 68 |
| **S4 REWEAR, paraphrases** | **14/21** | 0% | 0.86 | 56% | 0 | 1 | 62 |

- **H1 supported (small sample).** S2 compiles as well as S4 but fails once the LLM selects garments (1 day: 3/6; 3 and 7 days: 0/15). Every S4 failure (13 over both wordings) is a compilation error; the solver never violated a compiled constraint.
- **H2 supported for utilisation/repetition, quality only by proxy.** S4 vs S1: 7-day coverage 50% vs 29%, Gini of wear 0.43 vs 0.66, repeated outfits 0 vs 0.24. CP-SAT vs backtracking with gold constraints (150 requests): coverage 29.5% vs 26.9%, repeats 0 vs 0.04, colour proxy 0.84 vs 0.76.
- **H3 not supported, weak evidence** (`benchmark/results/human_summary.md`): on 120 pairs rated blind by 2 authors, mean human rating vs 7B compatibility score ρ = −0.06 [−0.31, 0.20] (n=60), vs colour rules ρ = 0.23 [0.05, 0.39]; but the two raters disagree (ρ = −0.18). The outfit-level protocol with ≥5 raters (`benchmark/human/`) was not run. The 7B ratings are also order-sensitive (67–72% of pairs disagree between orders).
- **Model size** (`benchmark/results/models/models.md`): compile F1 0.52 (1.5B, 19 s), 0.74 (3B, 33 s), 0.92 (7B, 52 s). LoRA was not run: no GPU, and training data from the benchmark generator would inflate the template score.
- **Preference learning** (scripted personas, `benchmark/results/personas/`): rejected outfits in the last two rounds 28% (control) → 4% (learning).

## Install and run
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt      # streamlit, ortools, matplotlib, pytest, python-dotenv
Copy-Item .env.example .env                                   # LLM_BASE_URL, LLM_MODEL (default qwen2.5:7b via Ollama)
ollama pull qwen2.5:7b                                        # + qwen2.5:3b, qwen2.5:1.5b for the model comparison
.venv\Scripts\python -m streamlit run app.py                  # the app
.venv\Scripts\python -m pytest -q                             # tests (LLM mocked; ~4 min, CP-SAT limits from tests/rewear_test.toml)
bash experiments/campaign.sh 3 qwen2.5-7b                     # the whole campaign (3 requests per cell; 0 = all 150)
.venv\Scripts\python -m benchmark.evaluate; .venv\Scripts\python -m benchmark.plots
```
Single steps: `python -m benchmark.run --systems S0,S3,S3o` (no LLM, all 150), `--systems S4 --model qwen2.5-7b --build-compat`, `--text paraphrase`, `--sample N`, `--ids R001,R002`. Runs resume where they stopped; raw outputs go to `benchmark/results/raw/<system>[@model][~para].jsonl`.

**GPU / other models.** `llm.py` talks to Ollama or any OpenAI-compatible server (vLLM, llama.cpp server, an API). Declare models in `config/rewear.toml` (`[[models]]`, optional `base_url` and `api_key_env` for a GPU server or an API model) and select them with `--model`. On a machine with an NVIDIA GPU, Ollama offloads layers automatically; `model_bench.py` records how much of each model sits in VRAM (`ollama ps`) and `nvidia-smi` memory. The development machine has **no NVIDIA GPU** (Intel Iris Xe), so the LLM runs reported here are CPU runs on stratified samples.

**Human ratings.** `python -m benchmark.human.export --runs S1@qwen2.5-7b,S3,S4@qwen2.5-7b --n 100`, then each of ≥5 raters runs `streamlit run benchmark/human/rate.py`; `python -m benchmark.evaluate` adds agreement and correlations. No rating is simulated.

**Reproducibility.** Generator seed, CP-SAT seed and bootstrap seeds are in `config/rewear.toml`; LLM calls use temperature 0. With the default wall-clock limit CP-SAT may return a different plan when it stops before proving optimality (the status is stored with every plan); set `deterministic = true` for bit-for-bit reproducible solves.

---

# History: earlier versions

This version implements the CC3 MVP (18 garments, three days) with a live LLM as the central agent, following Practical 4b. No demo fallback. The LLM chooses tools, compiles constraints and explains results. Python searches and independently verifies the formalized constraints, not the correctness of the natural-language interpretation.

## Windows setup
Install Python 3.10+ and Ollama (https://ollama.com). Start Ollama and run `ollama pull qwen2.5:7b` (choose a smaller tool-capable model if memory is limited). In the project folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python -m streamlit run app.py
```

Ollama must be running. Edit `.env` for another OpenAI-compatible tool-capable model/server. Do not commit keys. Model support for tool calling and structured arguments must be checked locally.

## Architecture
`agent.py`: OpenAI-format tool descriptions, bounded tool loop, safe dispatch, relaxation suggestions (never applied automatically). `llm_parser.py`: standalone JSON compiler for comparison. `outfit_planner.py`: backtracking. `validator.py`: independent check. `app.py`: live interface with tool trace and verified plan. `data/wardrobe.json`: synthetic wardrobe.

Warmth is a simplified maximum of the top/jacket ratings, not a physical temperature prediction. Formality is exact category matching. Unsupported constraints and ambiguous requests are supposed to trigger clarification; the model may fail to do this, so evaluate against gold annotations. No image recognition, fine-tuning, MCP server, LangChain dependency, or learned aesthetic scoring in this version.

## Tests and evaluation
`python -m pytest -q` runs unit tests, including a mocked tool loop. `python evaluation/run.py` evaluates the deterministic engine with gold JSON only. `python evaluation/live.py` compares direct generation and tool calling on the same annotated requests; requires live LLM and can incur API costs. Inspect results before reporting. No live LLM results were obtained in the development environment.

## Small-model compatibility update
Default UI mode: Structured LLM + Python tools. Local Ollama uses /api/chat with a JSON schema to constrain the LLM output. Invalid output is retried once, then rejected. Python calls the planner and validator in order; these are not autonomous LLM tool calls. The experimental native tool-calling mode remains selectable. The default example environment uses qwen2.5:1.5b. No live model was tested in the build environment. Verify the compiled constraints against the original request.

## V2 — real weather, your own wardrobe, 1–7 days
- **This week** tab: enter a city, get the Open-Meteo forecast (free, no key), set the dress code per day and plan 1–7 days from today. Warmth per day comes from the mean feels-like temperature (same 3-level scale) and can be overridden. Press **I wore this today** to record today's outfit.
- **My wardrobe** tab: add, edit, delete garments, and mark them unavailable or washed. Data is stored locally in `data/user/` (git-ignored; override with `REWEAR_DATA_DIR`), seeded from `data/wardrobe.json` on first run.
- **Laundry rules** (sidebar): wears allowed per category before washing (0 = unlimited). The planner treats the remaining wears as a hard limit over the whole plan (it assumes no washing during the period), and the validator re-checks this independently.
- **Rotation**: among valid outfits the planner tries least-worn garments and pieces not yet used in the plan first. This is a preference, not a constraint, and it is not aesthetic scoring.
- **History** tab: worn outfits, most-worn and never-worn garments.
- The **AI assistant** tab keeps the LLM flow for Monday–Wednesday and uses your current wardrobe.

New modules: `store.py` (JSON persistence), `weather.py` (geocoding and forecast). The planner and validator now support 1–7 consecutive weekdays and per-item `remaining_wears`. Backtracking memoizes failed states, prunes on remaining capacity, and has a node budget.

## V3 — the AI assistant uses 1–7 days and the real forecast
- The LLM compiles requests for 1–7 consecutive days with any start day ("Friday only", "five outfits starting tomorrow"); today's date is given to it so relative days resolve.
- The LLM sets `min_warmth` only when the user states a temperature or cold/warm; otherwise it outputs `null` and Python fills it from the Open-Meteo forecast of the city saved in the This week tab (`weather.apply_forecast`). Days outside the forecast fall back to mild (1). The UI shows, per day, whether warmth came from the request, the forecast or the default.
- Native tool-calling mode gets a `get_forecast` tool; `plan_outfits` accepts `null` warmth the same way.
- Local check (qwen2.5:7b, Paris forecast, 2026-12-02): "Friday only", "Tuesday interview, Wednesday 5 degrees" and "five casual outfits starting tomorrow" compiled correctly and verified; the ambiguous "Use my favourite outfit." was **not** refused (the model invented a plan). 50–160 s per request on this machine. Ambiguity detection remains a model weakness.

## V4 — clarification instead of guessing, grounding check, faster first answer
- **Precheck before the LLM** (`guard.py`, English and French keywords): ambiguous references ("my favourite outfit"), unsupported constraints (rain/snow protection, matching colours or style), more than 7 days ("next month", "10 outfits"), one day both casual and formal, and vague requests ("dress appropriately" with no day, occasion or temperature) get a clarification message. The LLM is not called and no plan is shown. All five requests in `evaluation/ambiguous_requests.json` are caught.
- **Grounding check after the LLM**: compiled constraints that the request text does not support are flagged: formal days without a formal occasion, a stated warmth without a temperature, excluded garments the user did not mention, trouser repeats not asked for, an unexpected number of days. The plan is still shown, but the interface says it may not match the request. This addresses the gap where the validator only checks the compiled constraints.
- **Speed**: the app loads the local Ollama model in the background at startup and keeps it in memory (`LLM_KEEP_ALIVE`, default 1h). The cold reload was most of the 30–90 s wait. A warm request with qwen2.5:7b takes about 13 s on the development machine (generation speed is the remaining limit; a smaller model is faster but less accurate).
- `evaluation/live.py` now fixes today to a Monday, compares direct generation, structured mode and native tool calling, and checks that ambiguous requests end in a clarification. Results go to `evaluation/live_results.csv`.

Both checks are keyword heuristics: they catch the common cases, not every possible misreading.

## V5 — CP-SAT optimisation, LLM compatibility, preference learning, WARDROBE-PLAN

### Installation (Windows, CPU only)
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt   # now includes ortools (CPU wheels)
Copy-Item .env.example .env                                 # LLM_MODEL=qwen2.5:7b recommended
ollama pull qwen2.5:7b
.venv\Scripts\python -m streamlit run app.py
```
No GPU library is used: OR-Tools CP-SAT runs on the CPU (8 workers), the LLM runs in Ollama.

### New modules
| Module | Role |
|---|---|
| `cpsat_planner.py` | Joint multi-day planning with OR-Tools CP-SAT. Boolean variable per (day, garment). Hard constraints (dress code, warmth, exclusions, availability, laundry wear limits, no consecutive bottom) are each guarded by an assumption literal; the objective maximises compatibility, distinct-garment use and rotation, and learned preferences, and penalises repetitions and needless jackets. Infeasible requests get a **minimal conflicting set** (CP-SAT unsat core from the assumptions, shrunk by deletion), a natural-language explanation and the single relaxations that would make a plan possible. Nothing is relaxed automatically. |
| `compatibility.py` | `rule_score` (colour-harmony rules, no LLM) and `CompatibilityMatrix`: pair ratings 1–5 from the local LLM, normalised to [0, 1]. Each pair is rated in both orders (A as anchor / B as candidate and the reverse, shuffled candidate lists) and averaged to reduce position bias; `bias_report()` measures what remains. Ratings are cached by garment attributes (not IDs) and reused across requests, wardrobes and restarts. Pairs of different dress codes are skipped (never worn together). |
| `preferences.py` | Feedback (accept / reject + optional reason) → preference updates (garments, colours, neutral vs colourful, colour pairs, garment pairs), clipped weights used as soft objective terms. Keyword rules (EN/FR) first, optional validated LLM extraction. "Never again" creates a *pending* exclusion that becomes a hard constraint only after explicit confirmation. |
| `horizon.py` | Resolves the number of days and the first day from the text when it states a count ("three outfits", "starting tomorrow"); the 7B model applied these rules unreliably (2/5 in a local check). |
| `llm.py` | Single LLM client; `meter()` records calls, prompt/completion tokens (as reported by Ollama) and time. |
| `benchmark/` | WARDROBE-PLAN: generator, systems S0–S4, runner, metrics, evaluation, human-rating export. |

The original backtracking planner (`outfit_planner.py`) is kept as baseline: the sidebar switches between *Optimised · CP-SAT* (default) and *Baseline · backtracking*. On 300 random requests CP-SAT and backtracking agree on feasibility in every case and every CP-SAT plan passes the independent validator.

### In the app
- **This week**: outfits from CP-SAT; a **Feedback** button under each outfit; pending "never again" exclusions ask for confirmation; infeasible plans show the conflicting requirements and the relaxations.
- **My wardrobe**: *Outfit compatibility* (rate pairs with the LLM, progress bar, cached) and *What REWEAR learned* (forget a preference, allow an excluded garment again).
- **AI assistant**: the structured mode uses the same CP-SAT planner, compatibility and preferences.

### WARDROBE-PLAN benchmark
```powershell
.venv\Scripts\python -m benchmark.generate                       # data/: 5 wardrobes (30-50 items), 150 requests, gold constraints
.venv\Scripts\python -m benchmark.run --systems S0,S3            # no LLM, all 150 requests (minutes)
.venv\Scripts\python -m benchmark.run --systems S4 --build-compat --sample 2 --wardrobes W1
.venv\Scripts\python -m benchmark.run --systems S1,S2 --sample 2 --wardrobes W1
.venv\Scripts\python -m benchmark.evaluate                       # results/: per_request.csv, summary.csv/json, comparison.md
.venv\Scripts\python -m benchmark.human_ratings export           # pairs for human rating (then re-run evaluate)
```
Requests: horizons 1/3/7 days (50 each), complexity L1 (dress code only), L2 (two of: formal event, stated temperature, exclusion), L3 (all three, several of each, sometimes repeats allowed), 20% in French, 12 deliberately infeasible. Each request carries its own "today" and a synthetic 7-day forecast (a benchmark input, not a measurement). Fixed seed: the generator is byte-for-byte reproducible (tested).

Systems (same text, wardrobe, today and forecast for all):
- **S0** gold constraints + backtracking (baseline planner)
- **S1** LLM only, day by day (the LLM first lists the days, then picks each day's outfit)
- **S2** LLM compiles constraints, plans day by day, the validator's violations are fed back (2 repair rounds)
- **S3** manually defined (gold) constraints + CP-SAT + colour-harmony rules
- **S4** REWEAR: precheck, LLM compilation, horizon resolution, forecast, CP-SAT + LLM compatibility

Metrics (`benchmark/metrics.py`): correct outcome, hard-constraint satisfaction against the **gold** request, per-constraint satisfaction, invented garments, compilation precision/recall/F1 over atomic constraints, distinct-garment ratio, wardrobe coverage, Gini of wear per wardrobe, repeated outfits, two aesthetic proxies (colour rules, LLM compatibility), LLM calls, prompt/completion tokens, time; Wilson and bootstrap 95% intervals; a head-to-head table on the requests every system ran.

### Results (measured on this machine: 8-core CPU, no GPU, qwen2.5:7b via Ollama)
Full tables: `benchmark/results/comparison.md`, `summary.csv`/`summary.json`, `per_request.csv`. Raw runs: `benchmark/results/raw/*.jsonl`.

What was run: **S0 and S3 on all 150 requests; S1, S2 and S4 on 18 requests (W1, 2 per horizon x complexity cell); S4 also on 18 held-out requests (W2-W5).** S3 and S4 were measured with the final code (after the two fixes below); the earlier runs are kept in `benchmark/results/raw_avant_corrections/`.

| | S0 (n=150) | S1 (n=18) | S2 (n=18) | S3 (n=150) | S4 (n=18, W1) |
|---|---|---|---|---|---|
| Correct outcome | 100% [98, 100] | 27.8% [12, 51] | 61.1% [39, 80] | 100% [98, 100] | 94.4% [74, 99] |
| Hard constraints met (feasible) | 100% | 33.3% | 73.3% | 100% | 93.3% |
| Infeasibility detected | 12/12 | 0/3 | 0/3 | 12/12 | 3/3 |
| Compilation F1 | — | — | 0.97 | — | 0.97 |
| Invented garments | 0% | 0% | 0% | 0% | 0% |
| Gini of wear | 0.499 | 0.549 | 0.484 | 0.468 | 0.416 |
| Repeated outfits / plan | 0.07 | 0.67 | 0.56 | 0.00 | 0.00 |
| Colour-rule proxy | 0.77 | 0.75 | 0.76 | 0.86 | 0.81 |
| LLM calls / prompt tokens | 0 / 0 | 4.3 / 4007 | 7.8 / 9948 | 0 / 0 | 1.0 / 958 |
| Seconds / request | 0.0 | 118 | 266 | 3.6 | 46.9 |

Effect of the two fixes (same requests, before -> after): S4 correct 88.9% -> 94.4%, formality 98.4% -> 100%, repeated outfits 0.67 -> 0.00, Gini 0.441 -> 0.416; S3 repeated outfits 0.09 -> 0.00, Gini 0.465 -> 0.468, time unchanged (3.6 s).
1. `horizon.anchor_formality`: a clause naming exactly one day and a formal event (interview, ceremony, meeting, wedding…, EN/FR) makes that day formal. Never formal -> casual, negated clauses ignored, no days added. Fixes R071. Never contradicts the gold constraints of the 150 requests (optimistic: same templates).
2. CP-SAT `outfit_repeat` term (weight 2.0): penalty for every pair of days with the same top, bottom and shoes. With extreme pair scores (1.0 vs 0.3) it is outweighed.
The fixes were chosen after looking at these 18 requests, so their measured effect on them is optimistic. The remaining S4 error (R121) is a compilation error: one exclusion mapped to the wrong garment.

Held-out check: the fixes were designed while looking at the W1 sample, so S4 was then run, with no code change, on 18 other requests (W2-W5, with LLM compatibility ratings computed for these wardrobes afterwards): correct outcome **88.9% [67, 97]** (W1: 94.4%), compilation F1 0.94 (W1: 0.97), no repeated outfits; S0 and S3 100% on the same requests. All 18 are feasible, so infeasibility detection is not tested there. Both errors are compilation errors the fixes do not cover (R003: "Plan an outfit for Thursday" compiled as 2 days; R109: Friday made formal, one exclusion mapped to the wrong garment); they were deliberately not fixed.
On the same held-out requests, S1 (LLM only) gets 1/18 right (5.6% [1, 26]; 5/18 on W1). S2 (LLM + validator feedback) gets 6/18 = 33.3% [16, 56] (61.1% on W1) although it compiles as well as S4 (F1 0.94 for both): its errors come from LLM outfit selection, which repair rounds do not fix on 7-day plans. It uses 9.8 LLM calls and 15,737 prompt tokens per request (S4: 1.0 and 1,139) and 310 s (S4: 41 s).

Ablation on the same 18 held-out requests, S4 without vs with LLM compatibility ratings: correct outcome unchanged (16/18 both, same errors); colour-rule proxy 0.77 -> 0.83, wardrobe coverage 28% -> 31%, Gini 0.57 -> 0.52, LLM-compatibility proxy 0.64 -> 0.88 (circular: S4 optimises it). No human ratings, so no claim that outfits look better. See `benchmark/results/ablation/ablation.md`.

Live evaluation (`evaluation/live.py`, final code; 10 realistic cases + 5 ambiguous requests): direct LLM 2/5 (52 s), **structured (default) 10/10 (15.5 s; 7/10 before `horizon.py`)**, native tool calling 5/10 (113 s; still experimental). All 5 ambiguous requests get a clarification in both modes. Earlier results kept in `evaluation/live_results_avant_horizon.csv`.

Reading the numbers:
- Separating compilation (LLM) from planning (solver) is what matters. Same model, same 18 requests: S1 5/18, S2 11/18 with 8x the calls and 10x the tokens of S4, S4 17/18 with one call. Only solver-based systems detect infeasible requests (S1, S2: 0/3).
- S2 and S4 compile equally well (F1 0.97): the gap comes from outfit selection, not request understanding.
- CP-SAT vs backtracking (150 requests): same correctness, more even wear, better colour proxy, no repeated outfits; 40-50 item wardrobes hit the 10 s limit (good but not proven-optimal solutions).
- LLM compatibility matrix (W1 only, 284 ratings, 142 pairs rated in both orders): the two orders disagree on 71% of pairs (mean |difference| 1.02 points on 1-5) and ratings fall with list position (r = -0.30). Averaging both orders reduces but does not remove this bias. Cost: 77 calls for W1 (~9 s each); W2-W5 not built (90-147 calls each).
- The "LLM compatibility" aesthetic proxy uses the same matrix S4 optimises, so it is circular for S4. No human ratings were collected.
