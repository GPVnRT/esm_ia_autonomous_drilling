# Cheat sheet: load a Streamlit project and deploy it for the team

*2026-12-07: Theo's Volve virtual gauge app, deployed on Streamlit Community Cloud.*

## Back to the original conversation (Claude Code)
- Session ID: `37bece1e-c7cb-4022-879b-665c1477167c` (continues session `ba9d32d1-be1d-4f80-9950-f801fd42a963`)
- **VS Code:** in the Claude Code panel, open the past-conversations list (clock icon / "Past conversations") and pick the 2026-12-07 conversation about Nodal Analysis / Streamlit.
- **Terminal (WSL):**
  ```bash
  cd /mnt/c/Users/GautierPV/Documents/IFPxTotal/A.ESM_IA
  claude --resume 37bece1e-c7cb-4022-879b-665c1477167c
  ```
  (`claude --resume` with no ID shows a list to choose from.)
- Raw transcript: `~/.claude/projects/-mnt-c-Users-GautierPV-Documents-IFPxTotal-A-ESM-IA/37bece1e-c7cb-4022-879b-665c1477167c.jsonl`

## 1. Bring in a Streamlit project (yours or a friend's)
```bash
cd path/to/project                       # folder containing app.py + requirements.txt
python3 -m venv .venv                    # one environment per project
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py           # opens on http://localhost:8501, Ctrl+C to stop
```
- VS Code: `Ctrl+Shift+P` → *Python: Select Interpreter* → `.venv/bin/python`.
- If it crashes: install the missing package, or fix the data path in the code.
- Keep the project on the Linux side (`~/`) if you can: installs on `/mnt/c` are slow.

Theo's app (in this repo):
```bash
cd /mnt/c/Users/GautierPV/Documents/IFPxTotal/A.ESM_IA/Claude_code_ESMIA/Nodal_Analysis/volve_app_Theo
.venv/bin/streamlit run app_virtual_gauge.py
```

## 2. Push it to GitHub
```bash
git add <project folder>                 # .venv/ is already git-ignored
git commit -m "Add <app>"
git push
```
Include the code, `requirements.txt` (next to the main file), the data files, and `.streamlit/config.toml`.

## 3. Deploy on Streamlit Community Cloud
On share.streamlit.io: **Create app** → **Deploy a public app from GitHub**.
- Repo `GPVnRT/esm_ia_autonomous_drilling`, branch `main`, main file = path to the `.py` file
  (Theo's app: `Claude_code_ESMIA/Nodal_Analysis/volve_app_Theo/app_virtual_gauge.py`).
- **App URL**: choose it now (lowercase letters, digits, hyphens), otherwise you get a random one.
- **Advanced settings → Python 3.12**. The version can't be changed later: delete and redeploy.

## 4. Manage it for the team
- **Share:** the "Share" button, or send the `https://<name>.streamlit.app` link.
- **Update:** `git push` redeploys automatically.
- **Problems:** "Manage app" (bottom right of the app) shows the logs and lets you reboot.
- **Rename the URL:** share.streamlit.io → ⋮ → Settings → General → App URL.
- **Toolbar ⋮ menu:** Rerun, Clear cache (reload the data and models), Print, Record screen (for demos).
- **Ignore the ✏️ pencil:** it opens a GitHub Codespace (cloud VS Code). Delete unused ones at github.com/codespaces.
