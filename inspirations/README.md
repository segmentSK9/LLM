# Inspirations pour la refonte de REWEAR

Trois concepts pour l'interface complète (les 5 onglets de `app.py`). Chacun part d'un objet réel du monde du vêtement et en fait toute l'interface.

| # | Concept | L'idée | Ce qu'on peut faire dans la maquette |
|---|---|---|---|
| 1 | **Portant** (`1-portant/`) | La semaine est une penderie : une tenue par cintre, une étiquette kraft, les chaussures sur l'étagère | Cliquer un cintre pour afficher le jour ; sur téléphone, la tringle défile au doigt |
| 2 | **Étiquette** (`2-etiquette/`) | Chaque tenue est une étiquette cousue avec composition, symboles d'entretien et tampon du validateur | Cliquer une étiquette pour la retourner et voir les vêtements |
| 3 | **Cabine** (`3-cabine/`) | Un mannequin habillé ; la page prend la couleur de la température du jour | Changer de jour (la couleur change) ; habiller le mannequin dans la garde-robe |

La première série (Atelier, Vestiaire, Nocturne), jugée trop proche, est conservée dans `archive-v1/`.

## Ouvrir les maquettes

```bash
cd inspirations
python -m http.server 8765
```

Puis ouvrir <http://localhost:8765/>. Chaque dossier contient aussi `apercu-desktop.jpg` et `apercu-mobile.jpg`.

## Données

- Vraies : la garde-robe (17 pièces), la lessive, l'historique et la ville (`data/user/`).
- Exemples à remplacer : la météo de Lyon du 17 au 24 décembre, les tenues planifiées, la session de l'assistant, les 3 préférences apprises et le taux de paires notées (61 %).
- Les dessins (vêtements, mannequin, cintres, symboles d'entretien) sont générés en SVG depuis les données (`shared/garments.js`, `shared/art.js`) : ils suivent automatiquement la vraie garde-robe.

## Valider

Répondez avec le numéro choisi, et éventuellement une idée d'un autre concept à reprendre.
