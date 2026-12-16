# Évaluation humaine, évaluateurs A1 à A3 (provisoire, B1 à B3 à ajouter)

99 tenues (33 de S0, 33 de S3, 33 de S4@qwen2.5-7b), notées de 1 à 5 à l'aveugle par A1, A2 et A3.
Résultats calculés avec `python -m benchmark.human.analysis`, rien n'est modifié ni simulé.

## Résultats

| | A1+A2+A3 | A1+A2 (sans A3) |
|---|---|---|
| Alpha de Krippendorff | 0.31 | 0.51 |
| Spearman moyen entre évaluateurs | 0.31 | 0.51 |
| Qualité S0 (moyenne [IC 95 %]) | 2.89 [2.54, 3.25] | 2.89 [2.50, 3.29] |
| Qualité S3 | 2.96 [2.64, 3.29] | 2.89 [2.48, 3.30] |
| Qualité S4 (REWEAR) | 2.91 [2.55, 3.27] | 2.74 [2.32, 3.17] |
| rho avec score LLM 7B (n=99) | 0.01 [-0.20, 0.22] | 0.02 [-0.19, 0.24] |
| rho avec règles de couleur (n=99) | 0.05 [-0.15, 0.24] | 0.01 [-0.19, 0.21] |
| rho(LLM) moins rho(règles), IC 95 % | [-0.25, 0.17] | [-0.21, 0.23] |

Accord par paire : A1-A2 0.51, A1-A3 0.19, A2-A3 0.23.

## Ce qu'on peut dire

- **H2 (qualité égale) :** les trois systèmes ont des moyennes proches (autour de 2.9 sur 5) et leurs intervalles se chevauchent largement. On ne voit pas de différence de qualité entre S4 et les autres, mais avec 33 tenues par système on ne détecterait qu'un gros écart.
- **H3 non supportée :** ni le score du LLM 7B ni les règles de couleur ne corrèlent avec les notes humaines (rho proche de 0, intervalles qui contiennent 0), et leur différence n'est pas significative. Le résultat est le même avec ou sans A3.
- **Accord faible :** alpha 0.31 avec les 3 évaluateurs. Il faut le dire dans le rapport.

## Problèmes à signaler

- **A3 :** 45 % de ses notes successives suivent un motif « +1 puis retour à 1 » (A1 : 23 %, A2 : 17 %, hasard : environ 20 %). Ça ressemble à une notation peu attentive. On le garde dans l'analyse principale et on montre aussi le résultat sans lui, on ne le supprime pas en silence.
- **Tenues en double :** 87 tenues distinctes sur 99. Sur les 9 groupes de tenues identiques, l'écart moyen entre deux notes d'un même évaluateur est de 2.5 (A1), 2.1 (A2) et 1.1 (A3) points. Les notes sont donc bruitées.
- **Systèmes :** l'échantillon contient S0, S3 et S4. Le protocole prévoyait S1, S3 et S4, mais S1 n'a aucune tenue valide (0 sur 84).
- **Nombre d'évaluateurs :** 3 pour l'instant, le protocole demande au moins 5. B1 à B3 doivent noter les 99 mêmes tenues.

