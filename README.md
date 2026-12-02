# REWEAR — LLM tool-calling prototype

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
