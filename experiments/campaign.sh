#!/usr/bin/env bash
# Full WARDROBE-PLAN v2 campaign. Every step resumes where it stopped (results are appended per request).
# SAMPLE = requests per (horizon, #constraints) cell (7 cells); 0 = all 150 requests (use a GPU server for that).
# MODEL  = label from config/rewear.toml.   Usage: bash experiments/campaign.sh [SAMPLE] [MODEL]
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/Scripts/python}; [ -x "$PY" ] || PY=python
SAMPLE=${1:-3}; MODEL=${2:-qwen2.5-7b}
$PY -m benchmark.generate                                           # deterministic (seed in config/rewear.toml)
$PY -m benchmark.run --systems S0,S3,S3o                            # no LLM, all requests
$PY -m benchmark.run --systems S3 --text paraphrase
$PY -m benchmark.run --systems S4 --model "$MODEL" --sample "$SAMPLE" --build-compat
$PY -m benchmark.run --systems S4 --model "$MODEL" --sample "$SAMPLE" --text paraphrase
$PY -m benchmark.run --systems S1 --model "$MODEL" --sample "$SAMPLE"
$PY -m benchmark.run --systems S2 --model "$MODEL" --sample "$SAMPLE"
$PY -m benchmark.model_bench --models qwen2.5-1.5b,qwen2.5-3b,"$MODEL" --sample "$SAMPLE"
$PY -m benchmark.personas --rounds 8
$PY -m benchmark.evaluate > /dev/null
$PY -m benchmark.plots
