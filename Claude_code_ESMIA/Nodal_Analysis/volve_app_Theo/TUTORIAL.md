# Running someone else's Streamlit project

## This app (Theo's virtual gauge)

```bash
cd "/mnt/c/Users/GautierPV/Documents/IFPxTotal/A.ESM_IA/Claude_code_ESMIA/Nodal_Analysis/volve_app_Theo"
.venv/bin/streamlit run app_virtual_gauge.py
```

Open http://localhost:8501. Press `Ctrl+C` to stop. Pages 3–6 are slow the first time, while the models train; after that they are cached.

To edit the code in VS Code: `Ctrl+Shift+P` → *Python: Select Interpreter* → `volve_app_Theo/.venv/bin/python`.

## Doing it by hand for a new project

1. **Copy the folder and read it first.** Look at the `README`, `requirements.txt` and the main file (the one that contains `import streamlit as st`). Check the file paths in the code:
   ```bash
   grep -n "Path\|read_excel\|read_csv\|sys.path" *.py
   ```
2. **Create a venv in the folder:**
   ```bash
   cd path/to/project
   python3 -m venv .venv
   ```
3. **Install the requirements into that venv.** Use `.venv/bin/pip`, never plain `pip`:
   ```bash
   .venv/bin/pip install --upgrade pip
   .venv/bin/pip install -r requirements.txt
   ```
4. **Run the app:**
   ```bash
   .venv/bin/streamlit run main_file.py
   ```
5. **If it crashes:**
   - `ModuleNotFoundError: X`: run `.venv/bin/pip install X`, then add `X` to `requirements.txt`.
   - `FileNotFoundError`: a data file is missing or a path is wrong.
   - Version conflicts: give each project its own venv (step 2).
6. **Optional: use the venv as a Jupyter kernel:**
   ```bash
   .venv/bin/pip install ipykernel
   .venv/bin/python -m ipykernel install --user --name my_project --display-name "Python (my_project)"
   ```

Tip: installing on `/mnt/c/...` (the Windows drive) takes several minutes. Under `~/` (the Linux side) it is much faster.
