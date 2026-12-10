"""Builds docs/rapport_projet_volve_vfinal.docx with Microsoft Word (COM automation, pywin32).

    python docs/make_report_figures.py      (figures first)
    python docs/build_report.py

A separate, invisible Word instance is used: an already open Word window is not touched. The numbers of the
tables are read from the latest results/<date>_<hash>/ folder; the text quotes the same run.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import win32com.client as win32

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "docs" / "figures"
OUT = ROOT / "docs" / "rapport_projet_volve_vfinal.docx"
RES = max([d for d in (ROOT / "results").glob("*_*") if (d / "meta.json").exists()],
          key=lambda d: (d / "meta.json").stat().st_mtime)
META = json.loads((RES / "meta.json").read_text(encoding="utf-8"))
S = META["settings"]

# Word constants (built-in style ids work whatever the language of Word)
NORMAL, H1, H2, H3, TITLE, SUBTITLE, BULLET, CAPTION = -1, -2, -3, -4, -63, -75, -49, -35
FIG_N = [0]
TAB_N = [0]


def r(name, index_col=0):
    return pd.read_csv(RES / name, index_col=index_col)


def N(x):
    """Integer with a French thousands separator (non-breaking space)."""
    return f"{int(x):,}".replace(",", " ")


def fr(x, d=1):
    """French number format."""
    if isinstance(x, str):
        return x
    if pd.isna(x):
        return "–"
    s = f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
    return s


class Doc:
    def __init__(self):
        self.word = win32.DispatchEx("Word.Application")
        self.word.Visible = False
        self.word.DisplayAlerts = 0
        self.doc = self.word.Documents.Add()
        self.sel = self.word.Selection
        ps = self.doc.PageSetup
        ps.TopMargin = ps.BottomMargin = ps.LeftMargin = ps.RightMargin = 70.9   # 2.5 cm
        self.doc.Content.LanguageID = 1036
        normal = self.doc.Styles(NORMAL)
        normal.Font.Size = 10.5
        normal.ParagraphFormat.SpaceAfter = 6
        normal.ParagraphFormat.LineSpacingRule = 0
        for sid in (H1, H2, H3):
            self.doc.Styles(sid).ParagraphFormat.KeepWithNext = True
        self.doc.Styles(H1).ParagraphFormat.PageBreakBefore = False
        self.doc.Styles(CAPTION).Font.Size = 9

    def _style(self, sid):
        self.sel.Style = self.doc.Styles(sid)

    def _rich(self, text):
        """Type text with **bold** and _italic_ markers."""
        bold = False
        for i, part in enumerate(text.split("**")):
            if i > 0:
                bold = not bold
            self.sel.Font.Bold = bold
            self.sel.TypeText(part)
        self.sel.Font.Bold = False

    def p(self, text, style=NORMAL):
        self._style(style)
        self._rich(text)
        self.sel.TypeParagraph()

    def h1(self, t):
        self.p(t, H1)

    def h2(self, t):
        self.p(t, H2)

    def h3(self, t):
        self.p(t, H3)

    def bullets(self, items):
        for it in items:
            self.p(it, BULLET)

    def eq(self, unicodemath):
        self._style(NORMAL)
        start = self.sel.Start
        self.sel.TypeText(unicodemath)
        rng = self.doc.Range(start, self.sel.End)
        om = self.doc.OMaths.Add(rng)
        om.OMaths(1).BuildUp()
        self.sel.EndKey(6)
        self.sel.TypeParagraph()

    def figure(self, name, caption, width_cm=16.0):
        self._style(NORMAL)
        self.sel.ParagraphFormat.Alignment = 1
        self.sel.ParagraphFormat.KeepWithNext = True
        shape = self.sel.InlineShapes.AddPicture(str(FIG / name))
        ratio = shape.Height / shape.Width
        shape.Width = width_cm * 28.35
        shape.Height = shape.Width * ratio
        self.sel.TypeParagraph()
        self.sel.ParagraphFormat.KeepWithNext = False
        FIG_N[0] += 1
        self._style(CAPTION)
        self.sel.ParagraphFormat.Alignment = 1
        self._rich(f"Figure {FIG_N[0]} – {caption}")
        self.sel.TypeParagraph()
        self.sel.ParagraphFormat.Alignment = 0

    def table(self, rows, caption=None, widths=None, size=8.5):
        if caption:
            TAB_N[0] += 1
            self._style(CAPTION)
            self.sel.ParagraphFormat.KeepWithNext = True
            self._rich(f"Tableau {TAB_N[0]} – {caption}")
            self.sel.TypeParagraph()
        self._style(NORMAL)
        n, m = len(rows), len(rows[0])
        t = self.doc.Tables.Add(self.sel.Range, n, m)
        t.Borders.Enable = True
        t.Range.Font.Size = size
        t.Range.Font.Bold = False
        t.Range.Font.Italic = False
        t.Range.ParagraphFormat.SpaceAfter = 0
        t.Range.ParagraphFormat.KeepWithNext = True
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                cell = t.Cell(i + 1, j + 1)
                cell.Range.Text = str(v)
                if i == 0:
                    cell.Range.Font.Bold = True
                    cell.Shading.BackgroundPatternColor = 0xEFEFEF
        t.Rows(1).HeadingFormat = True
        t.AutoFitBehavior(1)
        t.AutoFitBehavior(2)
        if widths:
            for j, w in enumerate(widths):
                t.Columns(j + 1).PreferredWidthType = 3
                t.Columns(j + 1).PreferredWidth = w * 28.35
        self.sel.EndKey(6)
        self.sel.TypeParagraph()

    def page_break(self):
        self.sel.InsertBreak(7)

    def toc(self):
        self.p("Sommaire", H1 if False else NORMAL)
        rng = self.sel.Range
        self.doc.TablesOfContents.Add(rng, True, 1, 2)
        self.sel.EndKey(6)
        self.sel.TypeParagraph()

    def finish(self):
        last = self.doc.Paragraphs(self.doc.Paragraphs.Count)
        last.Style = self.doc.Styles(NORMAL)
        footer = self.doc.Sections(1).Footers(1)
        footer.PageNumbers.Add(1, True)
        for t in self.doc.TablesOfContents:
            t.Update()
        OUT.parent.mkdir(parents=True, exist_ok=True)
        if OUT.exists():
            OUT.unlink()
        self.doc.SaveAs2(str(OUT), FileFormat=16)
        self.doc.Close(False)
        self.word.Quit()


def build():
    mc, m16, hist = r("metrics_clean.csv"), r("metrics_1606.csv"), r("history.csv")
    rob, ov, ovs = r("robustness.csv"), r("overfitting.csv"), r("overfitting_splits.csv", None)
    ab, lowo, coef = r("ablation.csv"), r("leave_one_well_out.csv"), r("coefficients.csv")
    flags, hz, pw = r("flags.csv"), r("error_by_horizon.csv"), r("metrics_per_well.csv", None)
    rec_days, summ = r("recovered_days.csv"), r("gauge_summary.csv")
    rc = pd.read_csv(RES / "reconstruction.csv")
    ba = pd.read_csv(ROOT / "history" / "v4_correction_before_after.csv", index_col=0)
    tau4 = r("validation_step4_tau.csv")
    folds = pd.read_csv(RES / "validation_final_folds.csv")
    piv = pw.pivot(index="well", columns="method", values="MAE (bar)")
    pts = pd.read_csv(RES / "shutin_points_raw.csv")
    v1, v4 = mc.loc["v1"], mc.loc["v4"]
    whp = META["whp_medians"]
    extra = int(rec_days["shut-in days with BHP"].sum() + rec_days["partial days with BHP"].sum())
    f12 = rc[rc["well"] == "F-12"]
    f5 = rc[rc["well"] == "F-5"]
    o70 = ovs[ovs["split"] == "70%/30%"].set_index("model")

    d = Doc()
    # ---------------------------------------------------------------- title page
    d.p("Jauge de fond virtuelle sur le champ Volve", TITLE)
    d.p("Estimer la pression de fond des puits producteurs à partir des seules mesures de surface – rapport de "
        "projet, version finale (v4)", SUBTITLE)
    d.p("ESM 2026 – IA & Machine Learning – IFP School")
    d.p(f"Résultats : run du {META['created']} (configuration {META['config_hash']}, empreinte des prédictions "
        f"{META['prediction_checksum']}). Code, données et application : dossier Volve_Vfinal.")
    d.toc()
    d.page_break()

    # ---------------------------------------------------------------- 1. summary
    d.h1("1. Résumé")
    d.p("Sur Volve, la jauge de fond du principal producteur (F-12) est tombée en panne en octobre 2010 et n'a jamais "
        "été remplacée, et F-5 n'en a jamais eu. Sans pression de fond (BHP), impossible de suivre le drawdown et la "
        "productivité. Nous avons construit une **jauge virtuelle** : un modèle qui estime la BHP de chaque jour à "
        "partir des seules mesures de surface (débits, pression et température en tête, duse), sans jamais lire les "
        "grandeurs issues de la jauge elle-même.")
    d.p("Le projet a avancé en quatre versions. La **v1** est un gradient boosting sur les jours de pleine production. "
        "La **v4**, retenue comme version finale, décompose la pression en un niveau réservoir (calé sur les fermetures "
        "longues), moins un drawdown calculé par superposition des débits horaires, plus un petit résidu appris. Elle "
        "est recalée (« ancrée ») sur les derniers jours valides avant la panne. Tous ses réglages sont choisis par une "
        "règle fixée à l'avance, sur des pannes simulées dans la période d'entraînement : le test n'a jamais servi à "
        "choisir.")
    d.bullets([
        f"Sur les {N(META['n_clean'])} jours de production propres du test 70/30, la v4 se trompe de "
        f"**{fr(v4['MAE (bar)'])} bar** en moyenne, contre **{fr(v1['MAE (bar)'])} bar** pour la v1. Sur la moyenne "
        f"des trois découpages, les deux sont équivalentes ({fr(rob.loc['v4', 'mean'])} contre "
        f"{fr(rob.loc['v1', 'mean'])} bar).",
        f"La v4 apporte ce que la v1 ne sait pas faire. Elle prédit aussi les jours de fermeture "
        f"({fr(v4['MAE shut-in days'])} bar), les jours partiels et les reprises. Ses courbes sont bien plus "
        f"proches de la mesure (ratio de variation totale {fr(v4['Total-variation ratio'], 2)} contre "
        f"{fr(v1['Total-variation ratio'], 2)}). Sa bande d'incertitude tient : elle couvre "
        f"{v4['Band coverage (target 80 %)']:.0%} des jours, contre {v1['Band coverage (target 80 %)']:.0%} pour la "
        "v1.",
        f"La v4 surapprend beaucoup moins. Elle passe de {fr(o70.loc['v4', 'in-sample (train)'])} bar sur "
        f"l'entraînement à {fr(o70.loc['v4', 'test'])} bar sur le test. La v1 passe de "
        f"{fr(o70.loc['v1', 'in-sample (train)'])} à {fr(o70.loc['v1', 'test'])} bar : elle apprend ses jours "
        "d'entraînement par cœur.",
        "Limites : F-11 reste mal prédit, car ses entrées du test sortent de sa plage d'entraînement. Sans jauge "
        "propre (F-5), la reconstruction n'est qu'un ordre de grandeur. Enfin, la meilleure précision brute reste "
        f"celle de la v3 ({fr(hist.loc['v3 Splines + Ridge', 'MAE (bar)'])} bar), que nous n'avons pas retenue "
        "pour les raisons expliquées en section 5.",
    ])

    # ---------------------------------------------------------------- 2. context
    d.h1("2. Contexte et question")
    d.p("Volve (mer du Nord, Equinor) est l'un des rares champs dont tout l'historique de production journalier est "
        "public : huit ans, sept puits, pressions, températures, duses et volumes. Notre première cible, le rapport "
        "eau-huile (WOR) à 6 mois, n'a pas donné de résultat exploitable : au mieux une erreur de 0,30 sur log10(WOR), "
        "soit un WOR juste à un facteur 2 près, et l'injection ajoutée comme variable dégradait le modèle. Le WOR futur "
        "dépend d'une physique absente du fichier (front d'eau, perméabilités, failles), et une valeur par puits et par "
        "mois ne donne qu'environ 120 lignes d'apprentissage.")
    d.p("Nous avons donc changé de cible : la pression de fond, liée aux mesures de surface par la physique de "
        "l'écoulement dans le puits et dans le réservoir, avec des milliers de jours mesurés pour apprendre.")
    d.eq("BHP=WHP+ρ_mix g h+Δp_friction")
    d.p("**Protocole commun à toutes les versions.** Pour chaque puits, les 70 % premiers jours de jauge valide (ordre "
        "chronologique) sont connus et les 30 % suivants sont cachés : c'est une panne de jauge simulée. Les mêmes "
        f"{N(META['n_v1'])} jours de production de test servent à toutes les versions, avec le même code de métriques. "
        "La pression de fond, la température de fond et AVG_DP_TUBING (= BHP − WHP) ne sont jamais des entrées.")

    # ---------------------------------------------------------------- 3. data and signal processing
    d.h1("3. Données et traitement du signal")
    d.h2("3.1 Disponibilité de la jauge")
    d.figure("f01_disponibilite_jauge.png", "Jours de pleine production avec (bleu) et sans (rouge) lecture valide "
             "de la jauge de fond (BHP > 50 bar).")
    d.p(f"Sur {N(int(summ['producing_days'].sum()))} jours de pleine production, {N(int(summ['valid_days'].sum()))} ont "
        f"une lecture valide. Après sa dernière lecture valide (11 octobre 2010), F-12 compte "
        f"{N(int(summ.loc['F-12', 'missing_days']))} jours de production sans pression de fond. F-5 a produit "
        f"{int(summ.loc['F-5', 'producing_days'])} jours sans aucune lecture. Ce sont les jours à reconstruire.")
    d.h2("3.2 Jours de fermeture et jours partiels récupérés")
    d.p(f"La v1 ne gardait que les jours d'au moins 23 h de production. Or la jauge continue d'enregistrer pendant les "
        f"fermetures et les jours partiels : {N(extra)} jours supplémentaires portent une pression mesurée "
        f"(+{extra / rec_days['full days (v1)'].sum():.0%} de données). En fermeture, la pression médiane vaut "
        f"{rec_days['median BHP shut-in days (bar)'].median():.0f} bar, contre "
        f"{rec_days['median BHP full days (bar)'].median():.0f} bar en production : la remontée de pression "
        f"(build-up) est enregistrée. La pression en tête, elle, lit {whp['median WHP shut-in days (bar)']:.0f} bar en "
        f"fermeture contre {whp['median WHP full days (bar)']:.0f} bar en production : le capteur est en aval de la "
        "duse et ne donne pas la pression du tubing fermé. Une fermeture demande donc un terme de build-up dans le "
        "modèle.")
    d.h2("3.3 Le signal de la jauge et ses défauts")
    d.p("Une jauge de fond est un capteur. Son enregistrement journalier est un signal échantillonné qui peut contenir "
        "quatre types de défauts. Chacun est traité par un détecteur fondé sur une idée de traitement du signal. Les "
        "seuils sont fixés dans config_v4.json, et les jours marqués sont exclus de l'apprentissage et du score, mais "
        "jamais supprimés.")
    d.h3("Jauge gelée : un signal constant sous excitation")
    d.p("Un signal qui reste constant alors que l'entrée varie ne porte aucune information. Est marquée toute BHP "
        "identique pendant au moins 3 jours, mais seulement quand une variation est attendue : pendant une fermeture, "
        "ou quand le débit varie de plus de 5 %. Un palier stable en production stable n'est pas marqué.")
    d.h3("Valeur non physique")
    d.p(f"Une pression supérieure à la pression initiale du réservoir est impossible. Le seuil vaut "
        f"max(estimation de la pression initiale, 99,9e centile d'entraînement) + 10 bar, soit "
        f"{META['thresholds']['unphysical_above']:.0f} bar.")
    d.h3("Pic isolé : le filtre de Hampel")
    d.p("La moyenne et l'écart-type d'une fenêtre sont eux-mêmes déformés par les valeurs aberrantes qu'on cherche. Le "
        "filtre de Hampel les remplace par la médiane et la déviation absolue médiane (MAD), qui ont un point de "
        "rupture de 50 % : la moitié des points d'une fenêtre peut être aberrante sans fausser l'estimation. Le facteur "
        "1,4826 rend la MAD comparable à un écart-type pour un bruit gaussien.")
    d.eq("|x_t-med_15j (x)|>max(3×1,4826×MAD_15j (x), 5 bar)")
    d.p("Seul un point au-dessus ou en dessous de ses deux voisins est marqué. Un nouveau palier persistant est un vrai "
        "changement de régime et ne l'est jamais.")
    d.h3("Chute isolée : un artefact de la moyenne journalière")
    d.p("La valeur journalière du fichier est une moyenne des lectures. Si la jauge renvoie 0 pendant k heures, la "
        "moyenne chute mécaniquement, sans aucun phénomène physique. Le défaut est grand : 4 heures à zéro font perdre "
        "42 bar à 250 bar (figure 2).")
    d.eq("x̅_jour=1/24 ∑_(h=1)^24▒x_h  ⇒  x̅_jour=(1-k/24) p,   chute=k/24 p")
    d.figure("f03_chute_isolee_principe.png", "Principe de la chute isolée (valeurs simulées) : 4 heures de zéros "
             "dans la journée font chuter la moyenne journalière d'environ 42 bar.")
    d.p("Règle : 1 à 2 jours à plus de 25 bar de leurs deux voisins valides, non expliqués par un changement de débit "
        "ou d'état allant dans le même sens. Une baisse n'est excusée que par un débit plus élevé, une reprise ou un "
        "voisin plus fermé. La détection est itérative : l'écart le plus grand est traité en premier, pour qu'un mauvais "
        "point ne fasse pas marquer ses voisins.")
    d.figure("f02_flags_F14.png", "F-14 : mesures conservées et jours marqués (chutes isolées, pics de Hampel, jauge "
             "gelée) ; à droite, zoom sur mai–septembre 2014.")
    rows = [["Puits", "Jours de jauge valides", "Gelée", "Non physique", "Chute isolée", "Pic (Hampel)",
             "Gardés pour l'entraînement"]]
    for w, f in flags.iterrows():
        rows.append([w, f"{int(f['valid gauge days']):,}".replace(",", " "), int(f["frozen"]), int(f["unphysical"]),
                     int(f["isolated drop"]), int(f["Hampel (train)"]), f"{int(f['kept for training']):,}".replace(",", " ")])
    d.table(rows, "Jours marqués par détecteur (découpage 70/30 ; Hampel appliqué au seul entraînement).")
    d.p(f"Sur les {N(META['n_v1'])} jours de production de test, {len(META['flagged_main_days'])} sont marqués : "
        + ", ".join(META["flagged_main_days"]) + f". Les scores sont donc donnés sur les {N(META['n_v1'])} jours et sur "
        f"les {N(META['n_clean'])} jours propres.")
    d.h2("3.4 Absence de fuite d'information")
    lk = META["leakage"]
    d.p(f"Un test remplace la BHP, AVG_DP_TUBING et la température de fond par des nombres aléatoires, puis recalcule "
        f"toutes les entrées. Les {len(lk['features'])} entrées des {N(lk['rows'])} jours calendaires restent identiques "
        "(test réussi) : aucune entrée ne lit la jauge. D'autres tests vérifient la causalité (une entrée du jour J "
        "n'utilise aucune donnée postérieure à J), la forme du build-up et la répétabilité (deux runs donnent "
        "exactement les mêmes prédictions).")

    # ---------------------------------------------------------------- 4. physics
    d.h1("4. Théorie : superposition, stockage de puits et Horner")
    d.h2("4.1 La superposition est une convolution")
    d.p("L'équation de diffusion de la pression dans le réservoir est linéaire. Chaque changement de débit Δq_i à "
        "l'instant t_i déclenche sa propre réponse de pression F(t − t_i), et ces réponses s'additionnent : c'est le "
        "principe de superposition (Duhamel). En traitement du signal, le puits et le réservoir forment un système "
        "linéaire invariant dans le temps, F est sa réponse indicielle, et la pression est la convolution de "
        "l'historique de débit par F.")
    d.eq("ΔP_flow (t)=m∑_i▒〖Δq_i F(t-t_i)〗,   F(Δt)=ln(1+min(Δt,t_pss)/τ)")
    d.p("Une ouverture crée un drawdown qui se creuse comme le logarithme du temps (écoulement radial). Une fermeture "
        "est un changement de −q : sa réponse annule le drawdown, et la pression remonte vite puis lentement, exactement "
        "comme un essai de remontée (figure 3).")
    d.h2("4.2 Le temps de stockage τ")
    d.p("Juste après un changement de débit, c'est le volume du puits qui se comprime ou se détend (stockage de puits), "
        "et pas encore le réservoir. Le noyau ln(1 + Δt/τ) traduit ces deux régimes. Pour Δt ≪ τ, il vaut environ "
        "Δt/τ : la réponse est linéaire, c'est le stockage. Pour Δt ≫ τ, il vaut environ ln Δt − ln τ : c'est "
        "l'écoulement radial. τ agit comme la constante de temps d'un filtre passe-bas : un petit τ donne une plongée "
        "et une remontée presque instantanées, un grand τ les lisse. Le plafond t_pss arrête la croissance après "
        "l'atteinte du régime pseudo-permanent ; la validation a choisi de ne pas en mettre.")
    d.figure("f04_superposition_tau.png", "Réponse de la superposition à 100 jours de débit constant suivis d'une "
             "fermeture, pour plusieurs τ (illustration).")
    d.h2("4.3 Débits horaires et moyenne journalière exacte")
    d.p("Un jour partiel produit pendant ses heures d'ouverture au débit volume / (heures/24), puis est fermé (ou "
        "l'inverse un jour de reprise). Comme la jauge, le modèle utilise la moyenne exacte du noyau sur chaque jour. "
        "Elle se calcule avec la primitive G de F :")
    d.eq("F̅_(jour i)=∑_k▒〖Δq_k [G(i+1-t_k )-G(i-t_k )]〗,   G(u)=(u+τ)ln(1+u/τ)-u")
    d.h2("4.4 Pression réservoir après une fermeture : Horner")
    d.p("Pendant une fermeture longue, la pression tend vers la pression moyenne de la zone drainée. La méthode de "
        "Horner extrapole cette valeur p* à partir de la droite de remontée :")
    d.eq("p_ws=p^*-m log((t_p+Δt)/Δt)")
    d.p(f"Sur l'entraînement, {len(pts)} fermetures longues donnent un point de pression : "
        f"{int((pts['method'] == 'last day').sum())} par le dernier jour de fermeture et "
        f"{int((pts['method'] == 'Horner').sum())} par Horner quand la remontée est assez longue. Trois manières de "
        "corriger ces points ont été comparées sur les pannes simulées : dernier jour, Horner, ou correction cohérente "
        "avec le modèle (le build-up encore manquant selon le terme B). C'est la dernière qui a été retenue.")

    # ---------------------------------------------------------------- 5. v1 -> v4
    d.h1("5. De la v1 à la v4 : une démarche itérative")
    d.p("Chaque version est partie de l'observation des courbes de test, puits par puits, et non du seul score "
        "moyen. Ce qu'on y voyait (cycles en dents de scie, fermetures absentes, jauge gelée, décalages de niveau) a "
        "dicté la version suivante. Les choix de modèle, eux, ont toujours été faits par des règles fixées à l'avance.")
    d.table([["Version", "Idée clé", "Ce que montraient les courbes → étape suivante"],
             ["v1", "Gradient boosting sur les mesures de surface du jour, jours ≥ 23 h seulement",
              "Courbes en dents de scie, pas de jours de fermeture, décalage de niveau après la panne"],
             ["v2", "Variables de régime (jours depuis la reprise, durée de fermeture) + ancrage",
              "L'ancrage supprime les décalages ; toujours pas de physique du build-up"],
             ["v3", "Terme de superposition Σ Δq·log(t − tᵢ) + splines + Ridge",
              "Build-ups proportionnels à la durée de fermeture ; reprises sous-estimées"],
             ["Final (médiane)", "Débits horaires, flags qualité, médiane de 3 modèles, bande empirique",
              "Robuste, mais moins précis que la v3 sur les jours de production"],
             ["v4", "BHP = niveau réservoir − drawdown (τ) + résidu ; ancrage ; sélection avec parcimonie",
              "Décomposition physique vérifiable, tous les types de jours, bande qui tient"]],
            "Les versions successives.", widths=[2.4, 6.0, 7.6])
    d.figure("f10_historique_versions.png", "Erreur moyenne de chaque version sur les mêmes jours de production "
             "propres du test 70/30 (gris : références simples).")
    d.p(f"La meilleure précision brute est celle de la v3 ({fr(hist.loc['v3 Splines + Ridge', 'MAE (bar)'])} bar). "
        f"La v4 ({fr(hist.loc['v4 (final)', 'MAE (bar)'])} bar) est moins bonne sur ce seul chiffre, mais meilleure "
        f"que la référence « dernière valeur tenue » ({fr(hist.loc['Last value held', 'MAE (bar)'])} bar). Nous "
        "l'avons retenue comme version finale pour ce qu'elle apporte au-delà de ce chiffre :")
    d.bullets(["tous les types de jours : production, partiels, reprises et fermetures ;",
               "des composantes physiques contrôlables : le niveau réservoir, τ, la forme du build-up ;",
               f"une bande d'incertitude calibrée ({v4['Band coverage (target 80 %)']:.0%} de couverture pour "
               "80 % visés) ;",
               "un surapprentissage mesuré et réduit (section 7)."])

    # ---------------------------------------------------------------- 6. v4 model
    d.h1("6. Le modèle final v4")
    d.eq("BHP_w (t)=P_(res,w) (t)-ΔP_(flow,w) (t)+r(t)")
    d.figure("f05_architecture_v4.png", "Architecture de la v4 : niveau réservoir (A), drawdown (B), résidu (C), "
             "ancrage et bande d'incertitude.")
    d.h2("6.1 A – Niveau réservoir")
    d.p("Le niveau réservoir est la pression qu'atteindrait le puits après une fermeture très longue. Il est modélisé "
        "comme une droite en production cumulée du puits et en voidage net du champ (injection de F-4 et F-5 moins "
        "production). Un puits qui a peu de fermetures emprunte la pente du champ.")
    d.eq("P_(res,w) (t)=p_(0,w)+a_w cum_w (t)+b V(t),   a_w=a_champ+δ_w")
    d.figure("f06_niveau_reservoir.png", "Niveau réservoir ajusté (tirets), points de fermeture corrigés (losanges "
             "pleins) et bruts (losanges vides), pour F-1 C et F-14. La ligne rouge marque la panne simulée.")
    rows = [["Puits", "Points de fermeture", "τ (jours)", "Pente a (bar / 10⁶ Sm³)", "Décalage d'ancrage (bar)"]]
    for w, c in coef.iterrows():
        rows.append([w, int(c["shut-in points used"]), fr(c["tau (days)"], 2).rstrip("0").rstrip(","),
                     fr(c["a (bar per 1e6 Sm3)"], 2), fr(c["anchor offset (bar)"], 1)])
    d.table(rows, "Paramètres par puits de la v4 (découpage 70/30).")
    d.h2("6.2 B – Drawdown")
    d.p(f"Le drawdown combine trois termes. Le premier est la superposition S(t ; τ) des débits horaires, avec une "
        f"pente m par puits. Le deuxième est un terme de débit c·q (perte de charge et skin). Le troisième est un terme "
        f"lisse en splines de la pression en tête en production, du water cut et du log GOR, qui portent la colonne "
        f"hydrostatique et les frottements. La forme linéaire du terme B échouait, et les pannes simulées ont préféré "
        f"les splines ({fr(r('validation_step1_flow_form.csv', None)['MAE'].min())} contre "
        f"{fr(r('validation_step1_flow_form.csv', None)['MAE'].max())} bar). Sur F-11, le débit double pendant que la "
        "pression monte : la productivité liquide augmente avec le water cut, ce qu'un c·q constant ne peut pas "
        "représenter.")
    d.h2("6.3 C – Résidu, ancrage et bande d'incertitude")
    d.p(f"Un petit gradient boosting apprend ce que A et B laissent ; il est contraint à être monotone croissant en "
        f"pression de tête. En mode panne, le niveau de chaque puits est recalé sur la médiane des résidus de ses "
        f"{S['anchor days']} derniers jours valides (la médiane est robuste à un jour aberrant). Un puits jamais équipé "
        "utilise le niveau du champ, sans ancrage.")
    d.figure("f07_ablation.png", "Ablation : ce qu'apporte chaque bloc (MAE sur les jours de production propres du "
             "test 70/30).")
    abl = ab["MAE clean production days"]
    d.p(f"Le niveau réservoir seul se trompe de {fr(abl.iloc[0])} bar. Ajouter le drawdown fait tomber l'erreur à "
        f"{fr(abl.iloc[1])} bar avec τ = 0,5 j, puis à {fr(abl.iloc[2])} bar avec le τ choisi. L'ancrage la ramène à "
        f"{fr(abl.iloc[3])} bar, et le résidu à {fr(abl.iloc[4])} bar. Le gain du résidu est faible en moyenne, mais "
        f"grand sur F-1 C ({fr(ab.loc['+ anchor (failure mode)', 'MAE F-1 C'])} → "
        f"{fr(ab.loc['+ residual GB', 'MAE F-1 C'])} bar) et F-15 D. Il dégrade en revanche F-12 et F-14.")

    # ---------------------------------------------------------------- 7. reward
    d.h1("7. Le système de récompense : fonctions de perte et règle de sélection")
    d.p("Deux niveaux de « récompense » coexistent. À l'intérieur de chaque modèle, une **fonction de perte** "
        "mesure l'écart aux données ; les paramètres sont ceux qui la minimisent. Entre les modèles et les réglages, "
        "une **règle de sélection** désigne le gagnant à partir d'un score calculé sur des pannes simulées.")
    d.h2("7.1 Les fonctions de perte")
    d.p("**A et B : moindres carrés pénalisés (Ridge généralisée).** Chaque coefficient propre à un puits est écrit "
        "comme un écart δ à la valeur du champ, et cet écart est pénalisé : un puits peu informé reste proche du champ. "
        "La solution est explicite :")
    d.eq("β̂=arg min┬β (‖y-Xβ‖^2+∑_j▒〖λ_j β_j^2 〗)=(X^T X+Λ)^(-1) X^T y")
    d.p(f"Pour A, y regroupe les points de fermeture et la pénalité des pentes propres vaut α_A × l'énergie moyenne des "
        f"colonnes. Pour B, y est le drawdown z = P_res − BHP de tous les jours valides et la pénalité vaut α_B × "
        f"l'énergie de la colonne propre à chaque puits. Retenus : α_A = {S['alpha A']:g}, α_B = {S['alpha B']:g}. "
        "Des contraintes de signe sont vérifiées ensuite : m > 0 et coefficient de débit ≥ 0. Un coefficient qui les "
        "viole est remplacé par la valeur du champ.")
    gb = S["residual GB params"]
    d.p(f"**C : gradient boosting en moindres carrés** sur le résidu de A + B. Les arbres sont ajoutés un à un, chacun "
        f"corrigeant le gradient de la perte. La régularisation retenue : profondeur {gb.get('max_depth')}, au moins "
        f"{gb.get('min_samples_leaf')} jours par feuille, pénalité L2 de {gb.get('l2_regularization')}, "
        f"{gb.get('max_iter')} arbres avec un taux de 0,05.")
    d.p("**v1 : gradient boosting en moindres carrés** sur la BHP des jours pleins. Sa bande utilise deux modèles "
        "quantiles (10 % et 90 %) entraînés avec la perte « pinball » :")
    d.eq("ρ_q (u)=u(q-1_(u<0)),   u=y-ŷ")
    d.h2("7.2 La règle de sélection : pannes simulées et parcimonie")
    d.p("Le test doit rester intact, donc les choix passent leur propre examen. Chaque puits « tombe en panne » "
        "après 40 %, 50 % ou 60 % de ses jours d'entraînement. Le modèle est entraîné sur ce qui précède, ancré, puis "
        "prédit tout le reste de la période d'entraînement.")
    d.figure("f08_plis_validation.png", "Les trois pannes simulées à l'intérieur de la période d'entraînement ; le "
             "test (30 % finaux) n'est jamais utilisé pour choisir.")
    d.eq("R(θ)=-1/3 ∑_(f∈{40,50,60%})▒〖MAE_f (θ)〗")
    d.p(f"**Parcimonie.** Une option plus complexe n'est gardée que si elle améliore la récompense d'au moins "
        f"{S['parsimony bar']:g} bar ; sinon, l'option la plus simple dans cette marge l'emporte. Sont considérées "
        "comme plus complexes : moins de rétrécissement, un plafond t_pss, un τ propre au puits, un résidu plus "
        "profond, une autre fenêtre d'ancrage (C(θ) ci-dessous mesure cette complexité). Cette règle évite de surapprendre la validation elle-même : des écarts "
        "de quelques dixièmes de bar sur trois plis relèvent du bruit.")
    d.eq("θ^*=arg min┬(R(θ)≥R_max-0,3) C(θ)")
    d.table([["Étape", "Choix", "Retenu"],
             ["1", "Forme du terme de débit", f"{S['flow form']}, débit liquide, sans terme linéaire en WHP"],
             ["2", "Correction des points × plafond t_pss", f"correction « modèle », sans plafond"],
             ["3", "Pénalités Ridge", f"α_A = {S['alpha A']:g}, α_B = {S['alpha B']:g}"],
             ["4a", "τ commun", f"{S['tau never-equipped']:g} j"],
             ["4b", "τ propre (si gain ≥ 0,3 bar)",
              ", ".join(f"{w} {t:g} j" for w, t in S["tau per well"].items() if t != S["tau never-equipped"])
              + f" (gains {fr(tau4.loc['F-11', 'gain vs shared (bar)'], 2)} et "
                f"{fr(tau4.loc['F-15 D', 'gain vs shared (bar)'], 2)} bar)"],
             ["5", "Résidu GB (grille de 16)", "gardé ; le plus régularisé dans la marge"],
             ["6", "Ancrage (7, 14, 30 j ; tous jours ou production)", f"{S['anchor days']} j, tous types de jours"]],
            "Les six étapes de la sélection (découpage 70/30).", widths=[1.2, 6.0, 8.8])
    d.p(f"Récompense finale : {fr(META['validation_mae'], 2)} bar d'erreur moyenne sur les pannes simulées (plis "
        f"40/50/60 % : " + " / ".join(fr(v, 1) for v in folds["MAE"]) + " bar).")
    d.h2("7.3 La bande d'incertitude : une bande conforme")
    d.p("Les résidus des pannes simulées sont regroupés par horizon depuis la panne (0–30, 30–90, 90–180, > 180 jours) "
        "et par type de jour (production, fermeture, partiel/reprise). La bande d'un jour de test est [ŷ + q₁₀ ; "
        "ŷ + q₉₀], avec q₁₀ et q₉₀ les quantiles empiriques de sa cellule ; une cellule de moins de 30 résidus se replie "
        f"sur son horizon. Sur le test, elle couvre {v4['Band coverage (target 80 %)']:.0%} des jours, pour 80 % visés. "
        "Elle est légèrement prudente, parce que les pannes simulées sont plus difficiles que le test.")

    # ---------------------------------------------------------------- 8. overfitting
    d.h1("8. Surapprentissage et hyperparamètres")
    d.h2("8.1 Diagnostic")
    d.p("Un modèle qui apprend le bruit de ses jours d'entraînement se trompe peu sur eux et beaucoup sur des jours "
        "nouveaux. Pour chaque modèle, nous comparons l'erreur sur l'entraînement, sur les pannes simulées et sur le "
        "test.")
    d.figure("f09_surapprentissage.png", "Erreur sur l'entraînement, sur les pannes simulées et sur le test, par "
             "puits, pour la v1 et la v4 (découpage 70/30).")
    rows = [["Découpage", "Modèle", "Entraînement", "Pannes simulées", "Test", "Test / entraînement"]]
    for _, o in ovs.iterrows():
        rows.append([o["split"], o["model"], fr(o["in-sample (train)"], 2), fr(o["simulated failures (validation)"], 1),
                     fr(o["test"], 2), fr(o["test / in-sample"], 1)])
    d.table(rows, "Erreur moyenne (bar) sur les jours de production, pour les trois découpages.")
    v1r, v4r = ovs[ovs["model"] == "v1"]["test / in-sample"], ovs[ovs["model"] == "v4"]["test / in-sample"]
    d.p(f"**La v1 apprend par cœur** : {fr(o70.loc['v1', 'in-sample (train)'], 2)} bar sur l'entraînement, "
        f"{fr(o70.loc['v1', 'test'], 2)} sur le test, soit un rapport de {fr(v1r.min(), 0)} à {fr(v1r.max(), 0)} selon "
        f"le découpage. Ses hyperparamètres (300 arbres de 31 feuilles, sans arrêt précoce) n'ont jamais été réglés. "
        f"**La v4 surapprend beaucoup moins** : rapport de {fr(v4r.min(), 1)} à {fr(v4r.max(), 1)}. L'écart vient "
        f"surtout de F-11 ({fr(ov.loc['F-11', 'v4 in-sample (train)'])} → {fr(ov.loc['F-11', 'v4 test'])} bar), "
        "dont les entrées du test sortent de la plage d'entraînement : c'est de l'extrapolation plus que du "
        f"surapprentissage. Enfin, les pannes simulées sont plus dures que le test "
        f"({fr(ov.loc['all wells', 'v4 simulated failures (validation)'])} bar). Elles commencent tôt dans la vie de "
        "chaque puits, avec peu de points de fermeture, et ne représentent pas assez le test pour départager des "
        "réglages à moins d'environ 1 bar près.")
    d.h2("8.2 La passe anti-surapprentissage")
    d.p("Avant de figer la v4, nous avons fait une dernière passe. Nous avons ajouté la règle de parcimonie, élargi la "
        "grille de τ (de 0,02 à 10 jours), mis une grille sur le résidu (profondeur, taille de feuille, L2, nombre "
        "d'arbres) et sur l'ancrage. La règle, fixée avant de lancer le calcul, était de garder la version corrigée si "
        "son erreur de validation baissait.")
    b0, b1 = ba.iloc[0], ba.iloc[1]
    d.table([["", "Validation", "Entraînement", "Test 60/40", "Test 70/30", "Test 80/20", "Moyenne 3 découpages"],
             ["v4 avant correction", fr(b0["validation MAE (simulated failures)"], 2), fr(b0["in-sample MAE (train)"], 2),
              fr(b0["test MAE 60/40"], 2), fr(b0["test MAE 70/30"], 2), fr(b0["test MAE 80/20"], 2),
              fr(b0["mean of the 3 splits"], 2)],
             ["v4 après correction (finale)", fr(b1["validation MAE (simulated failures)"], 2),
              fr(b1["in-sample MAE (train)"], 2), fr(b1["test MAE 60/40"], 2), fr(b1["test MAE 70/30"], 2),
              fr(b1["test MAE 80/20"], 2), fr(b1["mean of the 3 splits"], 2)]],
            "Effet de la passe anti-surapprentissage (MAE en bar, jours de production propres).")
    d.p(f"L'erreur de validation baisse ({fr(b0['validation MAE (simulated failures)'], 2)} → "
        f"{fr(b1['validation MAE (simulated failures)'], 2)} bar) : la version corrigée est gardée, comme décidé. Sur "
        f"le test, elle recule sur 70/30 ({fr(b0['test MAE 70/30'], 2)} → {fr(b1['test MAE 70/30'], 2)}), progresse sur "
        f"80/20 ({fr(b0['test MAE 80/20'], 2)} → {fr(b1['test MAE 80/20'], 2)}) et reste égale en moyenne. Nous ne "
        "sommes pas revenus en arrière : choisir en regardant le test rendrait le score optimiste. Le résidu GB est "
        "désormais plus régularisé (au moins 200 jours par feuille, L2 = 1). En revanche, τ retombe sur le bord de la "
        "grille (10 jours) pour trois puits : au-delà de quelques jours, τ ne décrit plus le stockage de puits et sert "
        "surtout de lissage.")
    d.p("**Correction d'un biais de comparaison.** En recodant la v1 de façon autonome, nous avons découvert que les "
        "anciens chiffres de robustesse de la v1 (découpages 60/40 et 80/20) réutilisaient des modèles entraînés sur "
        "le découpage 70/30, à cause d'un cache. À 60/40, la v1 avait donc vu une partie de son test. Tous les chiffres "
        "de ce rapport sont recalculés sans ce biais ; à 70/30, la v1 recodée est identique à l'originale (écart < 10⁻¹³ "
        "bar).")

    # ---------------------------------------------------------------- 9. results
    d.h1("9. Résultats")
    d.h2("9.1 Tableau principal (test 70/30)")
    rows = [["Jours notés", "Modèle", "MAE", "RMSE", "Biais", "Ratio de variation totale", "MAE fermetures",
             "MAE reprises", "Couverture bande"]]
    for lab, m in [(f"{N(META['n_v1'])} production".replace(",", " "), m16), (f"{N(META['n_clean'])} propres".replace(",", " "), mc)]:
        for k in ["v1", "v4"]:
            x = m.loc[k]
            rows.append([lab, k, fr(x["MAE (bar)"], 2), fr(x["RMSE (bar)"], 2), fr(x["bias (bar)"], 2),
                         fr(x["Total-variation ratio"], 2), fr(x["MAE shut-in days"], 1), fr(x["MAE restart days"], 1),
                         f"{x['Band coverage (target 80 %)']:.0%}"])
    d.table(rows, "v1 contre v4 sur le test 70/30 (bar). La v1 ne prédit pas les jours de fermeture.", size=8)
    d.p(f"Sur les jours de production, la v1 est plus précise ({fr(v1['MAE (bar)'], 2)} contre "
        f"{fr(v4['MAE (bar)'], 2)} bar). La v4 couvre en plus les fermetures, les jours partiels et les reprises : "
        f"{fr(v4['MAE restart days'])} bar sur les reprises, contre {fr(v1['MAE restart days'])} pour la v1 sur les "
        f"quelques reprises de 23 h ou plus. Ses courbes ont une nervosité bien plus réaliste "
        f"({fr(v4['Total-variation ratio'], 2)} contre {fr(v1['Total-variation ratio'], 2)}, 1 étant l'idéal) et sa "
        "bande est honnête.")
    d.h2("9.2 Puits par puits")
    d.figure("f13_mae_par_puits.png", "Erreur par puits sur les jours de production propres du test : dernière "
             "valeur tenue, v1 et v4.")
    best = piv[["v1", "v4"]].idxmin(axis=1)
    d.p(f"La v4 est meilleure sur {int((best == 'v4').sum())} puits sur {len(best)}. Les écarts sont nets sur F-12 "
        f"({fr(piv.loc['F-12', 'v4'])} contre {fr(piv.loc['F-12', 'v1'])} bar) et sur F-15 D "
        f"({fr(piv.loc['F-15 D', 'v4'])} contre {fr(piv.loc['F-15 D', 'v1'])}). Elle perd lourdement sur F-11 "
        f"({fr(piv.loc['F-11', 'v4'])} contre {fr(piv.loc['F-11', 'v1'])}), et cet unique puits explique l'essentiel de "
        "l'écart moyen. Sur F-11, la pression mesurée monte d'environ 40 bar en un an à débit constant, alors que le "
        "niveau réservoir, calé sur 2 fermetures seulement, reste plat.")
    d.figure("f11_series_test.png", "Période de test de F-1 C et F-14 : mesure, v1 (jours pleins seulement), v4 et sa "
             "bande 10–90 % ; en gris, les vraies fermetures.")
    d.figure("f12_zoom_F1C.png", "Zoom sur deux cycles de F-1 C : la v4 suit le build-up pendant la fermeture, où la "
             "v1 n'a aucune prédiction.")
    d.h2("9.3 Horizon et robustesse")
    d.figure("f14_horizon_robustesse.png", "À gauche, erreur selon le temps écoulé depuis la panne. À droite, erreur "
             "sur les trois découpages (60/40 et 80/20 n'ont servi à aucun choix).")
    d.p(f"Juste après la panne, la v1 est meilleure ({fr(hz.loc['0-30 d', 'v1'])} contre "
        f"{fr(hz.loc['0-30 d', 'v4'])} bar le premier mois). Au-delà d'un an, la v4 l'emporte "
        f"({fr(hz.loc['> 365 d', 'v4'])} contre {fr(hz.loc['> 365 d', 'v1'])} bar). Sur les trois découpages, aucun "
        f"modèle ne gagne partout : moyenne {fr(rob.loc['v1', 'mean'])} bar pour la v1, "
        f"{fr(rob.loc['v4', 'mean'])} pour la v4 et {fr(rob.loc['Last value held', 'mean'])} pour la dernière valeur "
        f"tenue. La v4 est la meilleure à 80/20 ({fr(rob.loc['v4', '80%/20%'])} bar) et la moins bonne à 60/40 "
        f"({fr(rob.loc['v4', '60%/40%'])}). Avec un champ et cinq puits équipés, des écarts de 1 à 2 bar restent dans "
        "la dispersion d'un découpage à l'autre.")
    d.h2("9.4 Reconstruction de F-12 et F-5")
    d.figure("f15_reconstruction.png", "Reconstruction de F-12 après sa panne (mode panne, ancré) et de F-5 (jamais "
             "équipé, niveau du champ).")
    d.p(f"F-12 : {N(len(f12))} jours reconstruits, de {f12['pred'].min():.0f} à {f12['pred'].max():.0f} bar (médiane "
        f"{f12['pred'].median():.0f}). Pour {f12['out_of_range'].mean():.0%} de ces jours, les entrées sortent de la "
        f"plage d'entraînement du puits. F-5 : {len(f5)} jours, de {f5['pred'].min():.0f} à {f5['pred'].max():.0f} bar.")
    d.p(f"Pour savoir si un puits jamais équipé est prévisible, chaque puits équipé est retiré à tour de rôle. Prédit "
        f"sans ancrage à partir des autres, il donne {lowo['MAE v4 (bar)'].min():.0f} à "
        f"{lowo['MAE v4 (bar)'].max():.0f} bar d'erreur, plus que la simple médiane des autres puits "
        f"({lowo['MAE baseline: median BHP of the other wells'].min():.0f} à "
        f"{lowo['MAE baseline: median BHP of the other wells'].max():.0f} bar). Le niveau d'un puits ne se transfère "
        "pas d'un puits à l'autre : la reconstruction de F-5 n'est qu'un ordre de grandeur.")

    # ---------------------------------------------------------------- 10. discussion
    d.h1("10. Discussion")
    d.h2("Ce qui marche")
    d.bullets(["Une jauge virtuelle sans fuite d'information, qui suit tous les types de jours, avec une décomposition "
               "physique contrôlable (niveau réservoir, τ, build-up).",
               "Le traitement du signal en amont : les jours défectueux sont repérés, comptés et exclus, jamais "
               "supprimés. La règle des chutes isolées retrouve les artefacts de moyenne journalière de F-14.",
               "L'ancrage, le bloc le plus utile après le drawdown, et une bande d'incertitude calibrée sur les pannes "
               "simulées.",
               "Une sélection reproductible et honnête : règle fixée à l'avance, parcimonie, test jamais utilisé pour "
               "choisir, deux runs identiques."])
    d.h2("Ce qui ne marche pas")
    d.bullets([f"En moyenne sur trois découpages, la v4 ({fr(rob.loc['v4', 'mean'])} bar) n'est pas plus précise que "
               f"la v1 ({fr(rob.loc['v1', 'mean'])}), ni que la v3 sur le découpage 70/30.",
               "F-11 : ses entrées du test sortent de sa plage d'entraînement et son niveau réservoir est mal contraint.",
               "Les pannes simulées ne ressemblent pas assez au test pour départager des réglages proches.",
               "Sans jauge propre, la v4 fait moins bien que la médiane des autres puits."])
    d.h2("Limites et pistes")
    d.bullets(["Un seul champ et cinq puits équipés ; 33 points de fermeture en tout, dont 2 pour F-11 et 0 pour F-5.",
               "Moyennes journalières (les premières heures d'un build-up sont lissées), pas de facteurs de volume de "
               "fond, voidage du champ comme approximation de la pression de support.",
               "Pistes : des mesures de pression (surveys) ou des données horaires pour contraindre le niveau "
               "réservoir ; des pannes simulées plus tardives, qui ressemblent davantage au test ; d'autres puits et "
               "d'autres champs."])

    # ---------------------------------------------------------------- 11. reproducibility
    d.h1("11. Reproductibilité et livrables")
    d.p("Le dossier Volve_Vfinal contient tout le nécessaire. Le code n'utilise que pandas, numpy, scikit-learn, "
        "plotly et streamlit (et matplotlib pour les figures de ce rapport).")
    d.table([["Commande", "Rôle"],
             ["python run_v4.py", "Entraîne, sélectionne et évalue tout (3 découpages, v1, robustesse, "
              "surapprentissage, reconstruction) ; écrit results/<date>_<hash>/ (environ 3 minutes)"],
             ["python tests/test_v4.py", "Tests : fuite, causalité, forme du build-up, répétabilité"],
             ["python -m streamlit run app.py", "Application : pages 1–2 tableau de bord d'origine, pages 3–9 jauge "
              "virtuelle (v1 et v4)"],
             ["python docs/make_report_figures.py", "Figures de ce rapport"],
             ["python docs/build_report.py", "Ce document (Word)"]],
            "Commandes.", widths=[5.5, 10.5])
    d.p(f"Tous les paramètres sont dans config_v4.json. Le dossier de résultats porte la date et l'empreinte de la "
        f"configuration ({META['config_hash']}), et meta.json contient l'empreinte des prédictions "
        f"({META['prediction_checksum']}) : mêmes paramètres, mêmes résultats.")
    d.h2("Annexe – réglages retenus")
    d.p(json.dumps({k: v for k, v in S.items() if k not in ("sign corrections",)}, ensure_ascii=False, default=str))
    d.h2("Sources")
    d.bullets(["Données de production Volve : Equinor et les partenaires de la licence Volve, Equinor Open Data Licence.",
               "Pages 1 et 2 de l'application : tableau de bord d'origine de ser-arthur "
               "(github.com/ser-arthur/volve-field-data-analysis), licence Apache 2.0."])
    d.finish()
    print(f"written {OUT} ({FIG_N[0]} figures, {TAB_N[0]} tables) from {RES.name}")


if __name__ == "__main__":
    build()
