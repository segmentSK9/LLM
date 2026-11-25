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
