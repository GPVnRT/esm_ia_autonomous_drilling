# Volve – application finale (jauge de fond virtuelle v4 + champ 3D + forage)

Projet ESM IA & Machine Learning, IFP School, 2026.

Ce dossier réunit les deux livrables du projet dans une seule application Streamlit :

- **Volve_Vfinal** (base conservée) : le tableau de bord d'origine (pages 1–2) et la **jauge de fond virtuelle** : estimer la pression de fond (BHP) des producteurs de Volve à partir des seules données de surface. Deux modèles sont comparés : **v1** (gradient boosting, modèle de départ) et **v4** (modèle final : niveau du réservoir − perte de charge en écoulement par superposition + résidu appris, ancrage sur les 14 derniers jours valides, bande d'incertitude conforme).
- **Volve_streamlit_app_share** : le **modèle 3D du champ** (Three.js) et la page **forage sûr** (fenêtre de boue, UCS, MSE, statut de forage mètre par mètre), avec ses données de forage au mètre.

Le rapport complet est dans [docs/rapport_projet_volve_vfinal.docx](docs/rapport_projet_volve_vfinal.docx).

---

## 1. Démarrage rapide

Toutes les commandes se lancent **depuis ce dossier**.

```powershell
python -m venv .venv
.venv\Scripts\activate                # macOS / Linux : source .venv/bin/activate
pip install -r requirements.txt
python -m streamlit run app.py        # ouvre l'application (http://localhost:8501)
```

Avec conda : `conda activate ESM_env` puis `python -m streamlit run app.py`.

Les résultats du run final sont déjà fournis dans `results/` : l'application s'ouvre tout de suite, sans aucun entraînement. La page 3D charge son moteur (three.js) depuis internet : elle a besoin d'une connexion.

## 2. Pages de l'application

| Section | Page | Contenu |
|---|---|---|
| Field dashboard | 1. Field Overview | tableau de bord d'origine (ser-arthur, Apache 2.0), sans modification |
| | 2. Well Diagnostics | tableau de bord d'origine, sans modification |
| Virtual downhole gauge (ML) | 3. Question and approach | du WOR à la jauge virtuelle, démarche, guide des pages |
| | 4. Data and signal quality | disponibilité de la jauge, jours récupérés, filtres (gelée, non physique, Hampel, chute isolée), contrôle de fuite |
| | 5. The model (v4) | superposition, niveau du réservoir, entrées et variables exclues |
| | 6. How the model is chosen | perte, récompense sur pannes simulées, parcimonie, surapprentissage |
| | 7. Results: v1 against v4 | tableau principal, erreur par puits, courbes de test avec bande, zoom F-1 C |
| | 8. Robustness and ablation | horizon depuis la panne, trois découpages, ablation, puits retiré à tour de rôle |
| | 9. Reconstruction F-12 and F-5 | reconstruction des puits sans jauge, série complète interactive |
| | 10. From v1 to v4 | historique des versions sur le même test, rôle de l'analyse visuelle |
| | 11. Conclusion | chiffres clés, ce qui marche, limites, suites |
| Field in 3D and drilling | 12. Volve field in 3D | modèle 3D interactif (trajectoires, logs, géomécanique, tops de formation, production) |
| | 13. Safe drilling (geomechanics) | carte de statut au trépan + log composite du puits |

Les filtres « Date range » et « Resolution » de la barre latérale ne concernent que les pages 1–2 (ils n'y apparaissent que là). Les pages 3–11 lisent uniquement le dossier de résultats le plus récent ; chaque graphique est accompagné de « Why this chart » et « What we see », dont les chiffres sont lus dans les résultats, jamais tapés à la main.

## 3. Commandes

| Commande | Ce qu'elle fait | Durée |
|---|---|---|
| `python -m streamlit run app.py` | Lance l'application (13 pages). | quelques secondes |
| `python run_v4.py` | Tout le calcul de la jauge virtuelle : contrôle de fuite, filtres qualité, sélection des réglages v4 sur pannes simulées, v1 et v4 sur les découpages 60/40, 70/30 et 80/20, surapprentissage, ablation, puits retiré, reconstruction de F-12 et F-5. Écrit un nouveau `results/<date>_<hash>/`, `figures/full_series_v4.html` et `RESULTS.md`. | ≈ 3 min |
| `python run_v4.py --stage A` | Diagnostic seul : points de fermeture et jours marqués par les filtres. | ≈ 10 s |
| `python tests/test_v4.py` | 4 tests : fuite, causalité, build-up physique, reproductibilité. | ≈ 2 min |
| `jupyter lab notebooks/` | Les 13 pages en notebooks (`notebooks/p01_…` à `p13_…`) : même code, mêmes résultats, les widgets deviennent une cellule « Parameters ». Demande `pip install jupyterlab` (hors requirements.txt, réservé à l'application en ligne). | quelques secondes par notebook |
| `python docs/make_report_figures.py` | Regénère les figures du rapport (`docs/figures/`). | < 1 min |
| `python docs/build_report.py` | Regénère le rapport .docx (Windows + Word + pywin32). | ≈ 1 min |

Après toute modification de `config_v4.json` ou du code du modèle, relancez `python run_v4.py`, puis rechargez l'application.

## 4. Résultats du run final

Run `results/2026-12-10_c8d5b582` (reproductible). Test 70/30, 1 603 jours de production propres :

| | MAE (bar) | Biais (bar) | Variation totale (1 = mesure) | Couverture de la bande (cible 80 %) |
|---|---|---|---|---|
| v1 | 10,15 | −6,05 | 2,34 | 14 % |
| v4 | 12,68 | −8,38 | 1,44 | 87 % |

Moyenne sur les trois découpages : v1 12,70, v4 12,98, dernière valeur tenue 13,29 bar. La v4 apporte une bande fiable, une courbe bien plus lisse, des prédictions les jours de fermeture et partiels, de meilleurs redémarrages et moins de surapprentissage. Détail dans `RESULTS.md` et dans le rapport.

## 5. Arborescence

```
Volve_Final/
├── app.py                      point d'entrée Streamlit : style + navigation (st.navigation)
├── common.py                   chemins, chargements et fonctions partagés par les pages
├── app_pages/                  une page par fichier (p01 … p13)
├── notebooks/                  un notebook par page (p01 … p13) + _setup.py (réutilise common.py)
├── run_v4.py                   calcul complet de la jauge virtuelle → results/
├── config_v4.json              tous les paramètres du modèle
├── RESULTS.md                  résumé chiffré du dernier run
├── requirements.txt
├── data/
│   ├── oilwell_production_data.xlsx       production journalière Volve (Equinor)
│   └── drilling/volve_geomechanics_1m.csv données de forage au mètre, 7 puits (page 13)
├── vg_v4/                      code du modèle (données, qualité, réservoir, écoulement, modèle, validation…)
├── results/<date>_<hash>/      sorties d'un run (CSV + meta.json), lues par l'application
├── figures/full_series_v4.html série complète interactive (page 9)
├── history/                    prédictions des versions intermédiaires (page 10)
├── Volve_3D/
│   ├── volve3d_views.py        code de la page 3D
│   └── volve_field_3d.html     visualiseur 3D (s'ouvre aussi seul dans un navigateur)
├── docs/                       rapport .docx, scripts et figures du rapport
├── original_dashboard/         paquets volve/ et dashboard/ du tableau de bord d'origine + LICENSE, NOTICE
├── tests/test_v4.py
├── static/fonts/               polices de l'application
└── .streamlit/config.toml      thème sombre + service des polices
```

Gardez cette structure : tous les chemins sont relatifs au dossier de l'application (aucun chemin absolu).

## 6. Notes

- Les données de forage (`data/drilling/`) sont des logs de forage au mètre (UCS, MSE, fenêtre de boue). Elles ne concernent pas la production : elles alimentent la page 13 et ne servent pas à entraîner la jauge virtuelle v4.
- Le modèle géomécanique est un modèle pédagogique : les valeurs sont indicatives. La MSE utilise le couple de surface et est donc surestimée dans les puits déviés ; l'efficacité est l'indicateur le plus utile.
- Règles suivies par la jauge virtuelle : pas de fuite d'information (BHP, température de fond et `AVG_DP_TUBING` jamais en entrée), le test ne sert jamais à choisir, aucun jour n'est supprimé (les jours suspects sont marqués et exclus du score).

## 7. Données et licences

- Données Volve (production et forage) : Equinor et les partenaires de la licence Volve, Equinor Open Data Licence.
- Pages 1 et 2 et `original_dashboard/` : tableau de bord de ser-arthur (github.com/ser-arthur/volve-field-data-analysis), licence Apache 2.0 (voir `original_dashboard/LICENSE` et `NOTICE`).
- Polices : SIL Open Font License (`static/fonts/licenses/`).
