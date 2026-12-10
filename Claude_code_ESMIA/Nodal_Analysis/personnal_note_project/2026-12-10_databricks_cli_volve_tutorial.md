# Databricks CLI + Volve data: tutorial

Goal: get the Volve files (completion reports, PVT, reservoir model…) from Equinor's Databricks Marketplace listing onto this PC, into `database_drilling/external/volve_village/`.

Commands run in the **WSL terminal** (VS Code terminal, Ubuntu).

---

## 0. Once, in the browser: account + access to Volve

1. Create a Databricks workspace. Try **Databricks Free Edition** first (sign up with your university account). If step 3 fails there, use a free trial workspace instead.
2. Note your **workspace URL** (address bar once logged in), e.g. `https://dbc-1234abcd-5678.cloud.databricks.com`.
3. Open Equinor's listings: https://marketplace.databricks.com/provider/006d1a44-e5d8-4d20-8bd7-e9a311106007/Equinor-ASA
   (or in the workspace: left menu **Marketplace** → filter provider **Equinor**).
4. Open the **Volve** dataset → **Get instant access** (top right) → choose usage options → accept the terms.
5. Wait: the data appears under **Catalog** as a new read-only catalog (up to **1 hour**). **Write down the catalog name.**

Licence: Equinor Open Data Licence. Students may use it without asking. Credit "Equinor ASA and the former Volve licence partners". Don't sell or redistribute it publicly.

---

## 1. Install the CLI (already done on this PC: v1.31.0 in `~/.local/bin`)

Check: `databricks --version`

For a teammate on Linux / WSL:
```bash
curl -fsSL https://raw.githubusercontent.com/databricks/setup-cli/main/install.sh | sh
```
(Mac: `brew tap databricks/tap && brew install databricks`. Windows: `winget install Databricks.DatabricksCLI`.)

---

## 2. Log in (once; the login is saved in `~/.databrickscfg`)

```bash
databricks auth login --host https://<your-workspace-url> --profile volve
```
- It opens the browser → log in → back in the terminal, done.
- If WSL can't open a browser, add `--use-device-code`: it prints a code and a URL, open the URL in Windows, type the code.

Check that it works:
```bash
databricks auth profiles                 # "volve" should show Valid: YES
databricks current-user me -p volve      # your user name / email
```
Every later command takes `-p volve` (or set it once for the terminal: `export DATABRICKS_CONFIG_PROFILE=volve`).

---

## 3. Find the Volve catalog

```bash
databricks catalogs list -p volve                    # the Volve catalog is in this list
databricks consumer-installations list -p volve      # what you installed from the Marketplace
databricks consumer-listings search volve -p volve   # if you haven't clicked "Get access" yet
```

Below, replace `<cat>` with the catalog name.

---

## 4. Explore before downloading (≈ 40,000 files: never copy everything)

```bash
databricks schemas list <cat> -p volve               # sub-folders of the catalog
databricks volumes list <cat> <schema> -p volve      # file folders ("volumes")
databricks tables list  <cat> <schema> -p volve      # tables, if any
```

Files inside a volume (note the `dbfs:` prefix, it's required):
```bash
databricks fs ls dbfs:/Volumes/<cat>/<schema>/<volume>/ -p volve
databricks fs ls dbfs:/Volumes/<cat>/<schema>/<volume>/<folder>/ -p volve
```
Tip: save a listing to read in VS Code:
```bash
databricks fs ls dbfs:/Volumes/<cat>/<schema>/<volume>/ -p volve -o json > /tmp/volve_listing.json
```

---

## 5. Download only what we need

From `A.ESM_IA/` (paths are examples: adapt them to what step 4 shows):
```bash
mkdir -p database_drilling/external/volve_village

# one file
databricks fs cp dbfs:/Volumes/<cat>/<schema>/<volume>/<folder>/<file>.pdf \
    database_drilling/external/volve_village/ -p volve

# a whole folder
databricks fs cp -r dbfs:/Volumes/<cat>/<schema>/<volume>/<folder>/ \
    database_drilling/external/volve_village/<folder>/ -p volve
```
Then add a `SOURCE.txt` in `volve_village/` (date, catalog name, licence), like the other `external/` folders.

### What to look for (nodal analysis), in priority order
Folder names are from memory of the release: check them in step 4.

| Look for | Why |
|---|---|
| **Completion reports / well schematics** (well technical data) for F-1 C, F-11 (B), F-12, F-14, F-15 D | **Gauge depth (TVD) and tubing size**: the missing physics for the hydrostatic and friction terms, and for predicting a well the model has never seen |
| **PVT report** | Bubble point, Bo, Rs, densities → true mixture density, Vogel IPR, voidage in reservoir volumes |
| **Reservoir model (Eclipse)**: search the text files for `VFPPROD` | Volve's own VLP curves (like the Norne ones) |
| Well test reports | Reservoir pressure, PI, skin → IPR |

**Don't download**: seismic (huge), the full WITSML real-time and LAS log folders (several GB, not needed for nodal analysis).

---

## 6. If the data are tables, not files

`fs cp` only copies files. For a table, export it from a **Databricks notebook** (workspace → New → Notebook):
```python
spark.sql("CREATE VOLUME IF NOT EXISTS workspace.default.exports")   # your own writable folder
df = spark.table("<cat>.<schema>.<table>")
df.toPandas().to_csv("/Volumes/workspace/default/exports/<table>.csv", index=False)
```
then download it:
```bash
databricks fs cp dbfs:/Volumes/workspace/default/exports/<table>.csv database_drilling/external/volve_village/ -p volve
```
(Same trick if `fs cp` refuses to read the shared catalog directly: copy the files to your own volume in a notebook with `dbutils.fs.cp(src, dst, recurse=True)`, then download them from there.)

---

## 7. Problems

| Message | Fix |
|---|---|
| `command not found: databricks` | open a new terminal, or use `~/.local/bin/databricks` |
| `default auth: cannot configure default credentials` | you forgot `-p volve`, or run step 2 again |
| token expired / 401 | `databricks auth login -p volve` |
| catalog not in `catalogs list` | wait up to 1 h after "Get access"; check you're in the same workspace |
| `PERMISSION_DENIED` on the shared catalog | Free Edition limitation: use a trial workspace, or the notebook trick (§ 6) |

---

## 8. After downloading

Tell Claude the catalog name and what's in `volve_village/`. Next steps: add a Volve step to `data_prep/download_external.py` (so the team gets the same files) and add gauge depth / tubing / PVT to `data_prep/build_datasets.py`.
