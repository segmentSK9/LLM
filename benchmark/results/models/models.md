# LLMs as constraint compilers

One compile call per request (REWEAR compiler, no planning). F1 over constraint atoms vs gold; bootstrap / Wilson 95% CI. Memory from Ollama /api/ps (vram = part of the model held in GPU memory) and nvidia-smi.

| Run | n | F1 | Exact match | Median s / request | Completion tok/s | Model MB | In VRAM MB | GPU |
|---|---|---|---|---|---|---|---|---|
| qwen2.5-1.5b | 21 | 0.52 [0.41, 0.64] | 0% [0%, 15%] | 18.9 | 14.3 | 1119 | 0 | none |
| qwen2.5-3b | 21 | 0.74 [0.63, 0.84] | 14% [5%, 35%] | 32.6 | 8.0 | 2068 | 0 | none |
| qwen2.5-7b | 21 | 0.92 [0.88, 0.94] | 24% [11%, 45%] | 51.5 | 3.8 | 4835 | 0 | none |
