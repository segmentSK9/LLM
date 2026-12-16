# Compatibility scores vs a reference LLM judge (claude-opus-5-5)

Not human ratings. Spearman rho with bootstrap 95% CI (2000 resamples).

| Pairs | Score | rho | 95% CI |
|---|---|---|---|
| all 60 | llm_score | 0.29 | [0.05, 0.51] |
| all 60 | rule_score | 0.40 | [0.18, 0.58] |
| P005-P060 (56) | llm_score | 0.31 | [0.07, 0.52] |
| P005-P060 (56) | rule_score | 0.41 | [0.18, 0.60] |

llm_score vs rule_score (all 60): rho 0.37 [0.09, 0.61]
