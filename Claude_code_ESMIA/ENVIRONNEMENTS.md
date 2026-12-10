# Environnements Python : quoi lancer dans un nouveau terminal

Le projet utilise **deux environnements**. Il faut savoir lequel est actif.

| Environnement | Type | Emplacement | Sert à |
|---|---|---|---|
| `.venv` | venv Python 3.12 | `Claude_code_ESMIA/.venv` | **Notre code** : notebooks 01/02 et `app.py` |
| `ESM_env` | conda (miniforge) Python 3.13 | `~/miniforge3/envs/ESM_env` | **Les fichiers du cours** (`E_Verkinderen_Course/python_V2/`, ex. `ESM-3-1_S_intro_streamlit.py`) |

Le nom entre parenthèses au début de l'invite indique l'environnement actif :
- `(.venv) gautierpvznrt@...$` → venv du projet
- `(ESM_env) gautierpvznrt@...$` → environnement conda du cours
- rien → Python système (à éviter)

---

## Ce qui se passe à l'ouverture d'un terminal

VS Code active **automatiquement** `.venv` (réglé dans `.vscode/settings.json`). Il lance tout seul :

```bash
source .../Claude_code_ESMIA/.venv/bin/activate
```

Conda est déjà initialisé dans `~/.bashrc` (`conda init` fait). Il ne s'active pas tout seul (`auto_activate: false`), donc la commande `conda` est disponible mais tu n'es dans aucun env conda.

---

## Cas 1 : travailler sur les fichiers du cours (ESM_env)

À taper **à chaque nouveau terminal** :

```bash
deactivate                 # quitte le .venv que VS Code a activé
conda activate ESM_env     # active l'environnement du cours
cd "/mnt/c/Users/GautierPV/Documents/IFPxTotal/A.ESM_IA/E_Verkinderen_Course/python_V2"
```

L'invite doit maintenant commencer par `(ESM_env)`.

Ensuite, pour lancer une app Streamlit du cours :

```bash
streamlit run ESM-3-1_S_intro_streamlit.py
```

- Ouvre **http://localhost:8501** dans le navigateur Windows.
- Quand tu enregistres le `.py`, la page se recharge (ou clique sur *Rerun* en haut à droite).
- **Ctrl+C** dans le terminal pour arrêter le serveur.

Pour les notebooks du cours (`.ipynb`) : dans VS Code, en haut à droite du notebook, choisis *Select Kernel* → **ESM_env**.

## Cas 2 : travailler sur notre code (.venv)

Rien à faire : VS Code l'active déjà. Sinon :

```bash
cd "/mnt/c/Users/GautierPV/Documents/IFPxTotal/A.ESM_IA/Claude_code_ESMIA"
source .venv/bin/activate
streamlit run app.py        # l'app du projet
jupyter lab                 # ou les notebooks
```

## Passer d'un environnement à l'autre

| Je suis dans… | Je veux… | Commande |
|---|---|---|
| `(.venv)` | `ESM_env` | `deactivate` puis `conda activate ESM_env` |
| `(ESM_env)` | `.venv` | `conda deactivate` puis `source Claude_code_ESMIA/.venv/bin/activate` |

Ne pas avoir les deux actifs en même temps (ex. `(ESM_env) (.venv)`) : on ne sait plus quel Python est utilisé.

---

## Vérifier qu'on est dans le bon environnement

```bash
which python       # doit finir par miniforge3/envs/ESM_env/bin/python (cours) ou .venv/bin/python (projet)
which streamlit
python --version   # 3.13.x = ESM_env, 3.12.x = .venv
```

## Dépannage

- **`conda: command not found`** : lancer une fois `~/miniforge3/bin/conda init bash`, puis ouvrir un nouveau terminal.
- **`ModuleNotFoundError`** : tu es dans le mauvais environnement. Vérifier avec `which python`.
- **Le port 8501 est déjà pris** (un autre Streamlit tourne) : Streamlit prend 8502 tout seul, regarder l'URL affichée dans le terminal. Ou arrêter l'autre avec Ctrl+C.
- **Mettre à jour ESM_env** si le prof modifie `environment.yml` :
  ```bash
  conda env update -f "/mnt/c/Users/GautierPV/Documents/IFPxTotal/A.ESM_IA/E_Verkinderen_Course/python_V2/input_3_environment/environment.yml" --prune
  ```
- **Lister les environnements conda** : `conda env list`.

## Option : un raccourci pour gagner du temps

Ajouter cette ligne à la fin de `~/.bashrc` (une seule fois) :

```bash
alias esm='deactivate 2>/dev/null; conda activate ESM_env && cd "/mnt/c/Users/GautierPV/Documents/IFPxTotal/A.ESM_IA/E_Verkinderen_Course/python_V2"'
```

Puis `source ~/.bashrc`. Ensuite, dans tout nouveau terminal, taper simplement :

```bash
esm
```
