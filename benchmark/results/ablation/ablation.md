# Ablation: LLM compatibility ratings in S4

Same 18 held-out requests (W2-W5), same code; only the availability of the cached pair ratings differs. The "LLM compatibility" aesthetic proxy is the quantity S4 optimises in the second condition, so it is circular there; the colour-rule proxy is independent of the LLM ratings.

### S4 with vs without LLM compatibility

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
