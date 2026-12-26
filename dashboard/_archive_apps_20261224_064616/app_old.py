import io
import json
import os
from pathlib import Path
from urllib.parse import quote, quote_plus
from urllib.request import Request, urlopen

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(
    page_title="Priorisation PND 2026â€“2030 | Aide Ã  la dÃ©cision",
    page_icon="ðŸ‡§ðŸ‡«",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Racine du projet (remonte depuis dashboard/app.py vers la racine)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)


def _load_env_file() -> None:
    """Charge le fichier .env Ã  la racine du projet sans dÃ©pendre de python-dotenv."""
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


HEADERS = {"User-Agent": "PriorisationPND-Dashboard/1.0 (academic-project)"}

# RequÃªtes Wikimedia Commons (titres de fichiers) pour rÃ©cupÃ©ration automatique en cache local
WIKIMEDIA_QUERIES = {
    "embleme_burkina.png": [
        "Coat of arms of Burkina Faso.svg",
        "Emblem of Burkina Faso.svg",
    ],
    "logo_uemoa.png": [
        "UEMOA logo.svg",
        "WAEMU logo.svg",
        "Flag of WAEMU.svg",
    ],
    "logo_uvbf.png": [
        "UniversitÃ© Virtuelle du Burkina Faso.png",
        "UV-BF logo.png",
    ],
    "logo_citadel.png": [
        "CITADEL logo.png",
    ],
}


def _http_get_json(url: str) -> dict:
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_get_bytes(url: str) -> bytes:
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=20) as resp:
        return resp.read()


def resoudre_url_commons(file_title: str, width: int = 240) -> str | None:
    """Interroge l'API Commons pour obtenir l'URL d'une miniature PNG (ou l'original)."""
    encoded = quote(file_title)
    api_url = (
        "https://commons.wikimedia.org/w/api.php"
        f"?action=query&titles=File:{encoded}&prop=imageinfo&iiprop=url"
        f"&iiurlwidth={width}&format=json"
    )
    data = _http_get_json(api_url)
    pages = data.get("query", {}).get("pages", {})
    for page in pages.values():
        if int(page.get("pageid", -1)) < 0:
            continue
        infos = page.get("imageinfo", [])
        if infos:
            return infos[0].get("thumburl") or infos[0].get("url")
    return None


def synchroniser_logos(force: bool = False) -> dict[str, str]:
    """TÃ©lÃ©charge et met en cache les logos dans assets/. Retourne un statut par fichier."""
    statuts: dict[str, str] = {}
    for filename, candidats in WIKIMEDIA_QUERIES.items():
        dest = ASSETS_DIR / filename
        if dest.exists() and dest.stat().st_size > 0 and not force:
            statuts[filename] = "cache"
            continue

        telecharge = False
        for titre in candidats:
            try:
                url = resoudre_url_commons(titre, width=260)
                if not url:
                    continue
                content = _http_get_bytes(url)
                if len(content) > 200:
                    dest.write_bytes(content)
                    statuts[filename] = f"ok ({titre})"
                    telecharge = True
                    break
            except Exception:
                continue

        if not telecharge:
            statuts[filename] = "indisponible"
    return statuts


def trouver_logo(filename: str, motifs: list[str]) -> Path | None:
    direct = ASSETS_DIR / filename
    if direct.exists() and direct.stat().st_size > 0:
        return direct
    dossiers = [ASSETS_DIR, PROJECT_ROOT / "img", PROJECT_ROOT / "logos", PROJECT_ROOT]
    exts = (".png", ".jpg", ".jpeg", ".webp", ".svg")
    for d in dossiers:
        if not d.exists():
            continue
        for p in sorted(d.iterdir()):
            if p.suffix.lower() in exts and any(m in p.stem.lower() for m in motifs):
                return p
    return None


def afficher_logo_ou_badge(path: Path | None, label: str, accent: str) -> None:
    if path is not None and path.exists() and path.stat().st_size > 0:
        st.image(str(path), width="stretch")
        st.caption(label)
    else:
        st.markdown(
            f"""
            <div style="
                background:#FFFFFF; color:#12263A; border-radius:8px; padding:8px 10px;
                text-align:center; border-top:3px solid {accent}; font-weight:700; font-size:0.78rem;
                box-shadow:0 1px 4px rgba(18,38,58,0.08);
            ">{label}</div>
            """,
            unsafe_allow_html=True,
        )


# --- CSS institutionnel harmonisÃ© ---
st.markdown(
    """
    <style>
        .stApp {
            background: linear-gradient(180deg, #F6F8FB 0%, #FFFFFF 45%);
        }
        .header-banner {
            background: linear-gradient(90deg, #12263A 0%, #1E3A5F 65%, #244B73 100%);
            border-bottom: 4px solid #FCD116;
            border-radius: 12px;
            padding: 16px 22px;
            color: #FFFFFF;
            margin-bottom: 16px;
            box-shadow: 0 4px 14px rgba(18, 38, 58, 0.12);
        }
        .header-title {
            font-size: 1.45rem;
            font-weight: 700;
            margin: 0;
            letter-spacing: 0.2px;
        }
        .header-sub {
            font-size: 0.92rem;
            color: #DCE6F2;
            margin: 4px 0 0 0;
        }
        .tricolor-bar {
            display: flex;
            height: 5px;
            border-radius: 999px;
            overflow: hidden;
            margin-top: 10px;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E3E9F0;
            border-left: 5px solid #1E3A5F;
            border-radius: 10px;
            padding: 14px 16px;
            box-shadow: 0 2px 6px rgba(18, 38, 58, 0.05);
        }
        .kpi-label {
            font-size: 0.78rem;
            text-transform: uppercase;
            color: #5A6B7C;
            font-weight: 600;
        }
        .kpi-value {
            font-size: 1.55rem;
            font-weight: 700;
            color: #12263A;
            margin-top: 2px;
        }
        .badge-rouge {
            background: #FDECEA; color: #A93226; border: 1px solid #E6B0AA;
            padding: 3px 9px; border-radius: 999px; font-weight: 600; font-size: 0.8rem;
        }
        .badge-orange {
            background: #FEF5E7; color: #B9770E; border: 1px solid #F5CBA7;
            padding: 3px 9px; border-radius: 999px; font-weight: 600; font-size: 0.8rem;
        }
        .badge-verte {
            background: #EAFAF1; color: #1E8449; border: 1px solid #A9DFBF;
            padding: 3px 9px; border-radius: 999px; font-weight: 600; font-size: 0.8rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# Synchronisation automatique au premier lancement (sans bloquer si hors ligne)
if "logos_synced" not in st.session_state:
    st.session_state["logos_status"] = synchroniser_logos(force=False)
    st.session_state["logos_synced"] = True

# --- En-tÃªte institutionnel (4 logos + banniÃ¨re) ---
logo_bf = trouver_logo("embleme_burkina.png", ["armoirie", "embleme", "burkina", "bf", "faso"])
logo_uemoa = trouver_logo("logo_uemoa.png", ["uemoa", "waemu"])
logo_uv = trouver_logo("logo_uvbf.png", ["uv", "virtuelle", "universite", "uvbf"])
logo_citadel = trouver_logo("logo_citadel.png", ["citadel"])

c_bf, c_uemoa, c_banner, c_uv, c_cit = st.columns(
    [1.0, 1.0, 5.4, 1.2, 1.2], vertical_alignment="center"
)
with c_bf:
    afficher_logo_ou_badge(logo_bf, "Burkina Faso", "#CE1126")
with c_uemoa:
    afficher_logo_ou_badge(logo_uemoa, "UEMOA", "#009E49")
with c_banner:
    st.markdown(
        """
        <div class="header-banner">
            <div class="header-title">Priorisation Gouvernementale â€” RÃ©fÃ©rentiel PND 2026â€“2030</div>
            <div class="header-sub">
                Analyse de sentiment binaire â€¢ Lissage Empirical Bayes â€¢ Entropie de Shannon â€¢ SAW &amp; TOPSIS â€¢ FiabilitÃ© &amp; Ruptures
            </div>
            <div class="tricolor-bar">
                <div style="flex:1; background:#CE1126;"></div>
                <div style="flex:1; background:#009E49;"></div>
                <div style="flex:1; background:#FCD116;"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c_uv:
    afficher_logo_ou_badge(logo_uv, "UniversitÃ© Virtuelle", "#009E49")
with c_cit:
    afficher_logo_ou_badge(logo_citadel, "CITADEL", "#FCD116")


# --- Chargement des donnÃ©es (PostgreSQL via .env -> Parquet/CSV) ---
@st.cache_data(ttl=60)
def charger_donnees():
    _load_env_file()
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    db = os.getenv("POSTGRES_DB", "priorisation_pnd")
    user = os.getenv("POSTGRES_USER", "postgres")
    pw = quote_plus(os.getenv("POSTGRES_PASSWORD", ""))

    db_url = (
        os.getenv("DATABASE_URL")
        or f"postgresql+psycopg2://{user}:{pw}@{host}:{port}/{db}"
    )

    df_main = None
    df_tend = pd.DataFrame()
    source_used = ""

    try:
        engine = create_engine(db_url, pool_pre_ping=True)
        with engine.connect() as conn:
            df_main = pd.read_sql(
                text("SELECT * FROM public.priorisation_pnd_final ORDER BY rang ASC"),
                conn,
            )
            try:
                df_tend = pd.read_sql(
                    text("SELECT * FROM public.tendances_top25_mensuel"),
                    conn,
                )
            except Exception:
                df_tend = pd.DataFrame()
        source_used = "PostgreSQL (priorisation_pnd_final)"
    except Exception as e:
        st.warning(f"Connexion PostgreSQL indisponible ({e}). Bascule vers les fichiers locaux.")
        pq = PROCESSED_DIR / "priorisation_pnd_final.parquet"
        csv = PROCESSED_DIR / "priorisation_pnd_final.csv"
        if pq.exists():
            df_main = pd.read_parquet(pq)
            source_used = f"Parquet ({pq.name})"
        elif csv.exists():
            df_main = pd.read_csv(csv)
            source_used = f"CSV ({csv.name})"

    if df_main is None or df_main.empty:
        return pd.DataFrame(), pd.DataFrame(), "Aucune source trouvÃ©e"

    cols_interdites = [
        c for c in df_main.columns
        if "plf" in c.lower() or "code_ie" in c.lower() or c.lower() == "ie"
    ]
    if cols_interdites:
        df_main = df_main.drop(columns=cols_interdites)

    for col, default in [
        ("programme", "NON_RENSEIGNE"),
        ("pilier", "NON_RENSEIGNE"),
        ("fiabilite", "FAIBLE"),
        ("niveau_alerte", "VEILLE_VERTE"),
        ("nb_ruptures", 0),
    ]:
        if col not in df_main.columns:
            df_main[col] = default

    if df_tend.empty:
        pq_t = PROCESSED_DIR / "tendances_top25_mensuel.parquet"
        csv_t = PROCESSED_DIR / "tendances_top25_mensuel.csv"
        if pq_t.exists():
            df_tend = pd.read_parquet(pq_t)
        elif csv_t.exists():
            df_tend = pd.read_csv(csv_t)

    return df_main, df_tend, source_used


df_pnd, df_tend, source_info = charger_donnees()

with st.sidebar:
    st.markdown("### Filtres d?cisionnels")
    st.caption(f"Source : {source_info}")

    if not df_pnd.empty:
        piliers = sorted(df_pnd["pilier"].dropna().astype(str).unique().tolist())
        sel_piliers = st.multiselect("Piliers PND", piliers, default=piliers)

        df_p_sub = df_pnd[df_pnd["pilier"].astype(str).isin(sel_piliers)] if sel_piliers else df_pnd
        programmes = sorted(df_p_sub["programme"].dropna().astype(str).unique().tolist())
        sel_progs = st.multiselect("Programmes", programmes, default=programmes)

        alertes_opts = ["ALERTE_ROUGE", "VIGILANCE_ORANGE", "VEILLE_VERTE"]
        present_alertes = [a for a in alertes_opts if a in df_pnd["niveau_alerte"].astype(str).unique()] or alertes_opts
        sel_alertes = st.multiselect("Niveaux d'alerte", present_alertes, default=present_alertes)

        fiab_opts = [f for f in ["BONNE", "MOYENNE", "FAIBLE"] if f in df_pnd["fiabilite"].astype(str).unique()] or ["BONNE", "MOYENNE", "FAIBLE"]
        sel_fiab = st.multiselect("Fiabilit? statistique", fiab_opts, default=fiab_opts)

        score_min = st.slider("Score final minimum", 0.0, 1.0, 0.0, 0.02)
        recherche = st.text_input("Recherche (code EA ou intitul?)", placeholder="Ex. EA 3.5.1, eau...")

    with st.expander("Logos institutionnels (auto / manuel)"):
        st.json(st.session_state.get("logos_status", {}))
        if st.button("Re-t?l?charger depuis Wikimedia", width="stretch"):
            st.session_state["logos_status"] = synchroniser_logos(force=True)
            st.rerun()

        up_bf = st.file_uploader("Embl?me Burkina Faso", type=["png", "jpg", "jpeg", "webp", "svg"], key="up_bf")
        up_uemoa = st.file_uploader("Logo UEMOA", type=["png", "jpg", "jpeg", "webp", "svg"], key="up_uemoa")
        up_uv = st.file_uploader("Logo UV-BF", type=["png", "jpg", "jpeg", "webp", "svg"], key="up_uv")
        up_cit = st.file_uploader("Logo CITADEL", type=["png", "jpg", "jpeg", "webp", "svg"], key="up_cit")

        uploads = [
            (up_bf, "embleme_burkina.png"),
            (up_uemoa, "logo_uemoa.png"),
            (up_uv, "logo_uvbf.png"),
            (up_cit, "logo_citadel.png"),
        ]
        saved_any = False
        for up, fname in uploads:
            if up is not None:
                (ASSETS_DIR / fname).write_bytes(up.getvalue())
                saved_any = True
        if saved_any:
            st.success("Logos enregistr?s dans assets/.")
            st.rerun()

if df_pnd.empty:
    st.error("Aucune donn?e trouv?e pour `priorisation_pnd_final`. Ex?cute d'abord le pipeline.")
    st.stop()

df_f = df_pnd.copy()
if sel_piliers:
    df_f = df_f[df_f["pilier"].astype(str).isin(sel_piliers)]
if sel_progs:
    df_f = df_f[df_f["programme"].astype(str).isin(sel_progs)]
if sel_alertes:
    df_f = df_f[df_f["niveau_alerte"].astype(str).isin(sel_alertes)]
if sel_fiab:
    df_f = df_f[df_f["fiabilite"].astype(str).isin(sel_fiab)]
if "score_final" in df_f.columns:
    df_f = df_f[df_f["score_final"].astype(float) >= score_min]
if recherche.strip():
    q = recherche.strip().lower()
    mask = (
        df_f["ea_code"].astype(str).str.lower().str.contains(q, na=False)
        | df_f["ea_intitule"].astype(str).str.lower().str.contains(q, na=False)
    )
    df_f = df_f[mask]

k1, k2, k3, k4, k5 = st.columns(5)
nb_rouge = int((df_f["niveau_alerte"] == "ALERTE_ROUGE").sum())
nb_orange = int((df_f["niveau_alerte"] == "VIGILANCE_ORANGE").sum())
nb_fiab_ok = int(df_f["fiabilite"].isin(["BONNE", "MOYENNE"]).sum())
score_moy = float(df_f["score_final"].mean()) if len(df_f) and "score_final" in df_f.columns else 0.0

for col, lbl, val, accent in [
    (k1, "EA affich?s", f"{len(df_f)}", "#1E3A5F"),
    (k2, "Alertes rouges", f"{nb_rouge}", "#C0392B"),
    (k3, "Vigilance orange", f"{nb_orange}", "#E67E22"),
    (k4, "Fiabilit? ? moyenne", f"{nb_fiab_ok}", "#009E49"),
    (k5, "Score final moyen", f"{score_moy:.3f}", "#FCD116"),
]:
    with col:
        st.markdown(
            f'<div class="kpi-card" style="border-left-color:{accent};">'
            f'<div class="kpi-label">{lbl}</div><div class="kpi-value">{val}</div></div>',
            unsafe_allow_html=True,
        )

st.markdown("")

tab_vue, tab_table, tab_fiche, tab_export = st.tabs([
    "Graphiques harmonis?s",
    "Tableau complet & alertes",
    "Interaction & fiche EA",
    "Exportation finale",
])

palette_alerte = {
    "ALERTE_ROUGE": "#C0392B",
    "VIGILANCE_ORANGE": "#E67E22",
    "VEILLE_VERTE": "#27AE60",
}

with tab_vue:
    if df_f.empty:
        st.warning("Aucun EA ne correspond aux filtres s?lectionn?s.")
    else:
        g1, g2 = st.columns([1.45, 1.0])
        with g1:
            top_g = df_f.sort_values("score_final", ascending=True).tail(15)
            fig_bar = px.bar(
                top_g, x="score_final", y="ea_code", color="niveau_alerte",
                color_discrete_map=palette_alerte, orientation="h",
                hover_data=["ea_intitule", "fiabilite", "taux_negativite_ajuste"],
                title="Scores finaux (SAW + TOPSIS ? fiabilit?) ? Top 15 filtr?",
            )
            fig_bar.update_layout(template="plotly_white", height=430, margin=dict(l=10, r=10, t=45, b=10))
            st.plotly_chart(fig_bar, width="stretch")
        with g2:
            vc_a = df_f["niveau_alerte"].value_counts().reset_index()
            vc_a.columns = ["niveau_alerte", "count"]
            fig_pie = px.pie(
                vc_a, names="niveau_alerte", values="count", color="niveau_alerte",
                color_discrete_map=palette_alerte, hole=0.45,
                title="R?partition des niveaux d'alerte",
            )
            fig_pie.update_layout(template="plotly_white", height=430, margin=dict(l=10, r=10, t=45, b=10))
            st.plotly_chart(fig_pie, width="stretch")

        g3, g4 = st.columns(2)
        with g3:
            if {"taux_negativite_ajuste", "score_final"}.issubset(df_f.columns):
                fig_sc = px.scatter(
                    df_f, x="taux_negativite_ajuste", y="score_final",
                    size="nb_comm_analyses" if "nb_comm_analyses" in df_f.columns else None,
                    color="niveau_alerte", color_discrete_map=palette_alerte,
                    hover_name="ea_code", hover_data=["ea_intitule", "fiabilite"],
                    title="N?gativit? ajust?e (Empirical Bayes) vs Score final",
                )
                fig_sc.update_layout(template="plotly_white", height=370)
                st.plotly_chart(fig_sc, width="stretch")
        with g4:
            if {"score_saw_entropie_0_1", "score_topsis_0_1"}.issubset(df_f.columns):
                fig_mc = px.scatter(
                    df_f, x="score_saw_entropie_0_1", y="score_topsis_0_1",
                    color="fiabilite",
                    color_discrete_map={"BONNE": "#1E3A5F", "MOYENNE": "#2E86C1", "FAIBLE": "#95A5A6"},
                    hover_name="ea_code", hover_data=["ea_intitule", "score_final"],
                    title="Convergence multicrit?res : SAW (Entropie) vs TOPSIS",
                )
                fig_mc.update_layout(template="plotly_white", height=370)
                st.plotly_chart(fig_mc, width="stretch")

with tab_table:
    st.dataframe(df_f, width="stretch", hide_index=True)

with tab_fiche:
    if df_f.empty:
        st.info("S?lectionne au moins un EA dans les filtres.")
    else:
        options_ea = [f"{r.ea_code} ? {str(r.ea_intitule)[:80]}" for r in df_f.itertuples()]
        choix = st.selectbox("Choisir un EA pour inspection d?taill?e", options_ea)
        code_choisi = choix.split(" ? ")[0].strip()
        row = df_f[df_f["ea_code"] == code_choisi].iloc[0]
        alerte_val = str(row.get("niveau_alerte", "VEILLE_VERTE"))
        badge_cls = (
            "badge-rouge" if alerte_val == "ALERTE_ROUGE"
            else ("badge-orange" if alerte_val == "VIGILANCE_ORANGE" else "badge-verte")
        )
        st.markdown(f"### {row['ea_code']} ? {row['ea_intitule']}")
        st.markdown(
            f"**Programme :** {row.get('programme', 'N/A')} &nbsp;|&nbsp; "
            f"**Pilier :** {row.get('pilier', 'N/A')} &nbsp;|&nbsp; "
            f"**Fiabilit? :** `{row.get('fiabilite', 'N/A')}` &nbsp;|&nbsp; "
            f'<span class="{badge_cls}">{alerte_val}</span>',
            unsafe_allow_html=True,
        )
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Rang", int(row.get("rang", 0)))
        m2.metric("Score final", f"{float(row.get('score_final', 0.0)):.4f}")
        m3.metric("N?gativit? ajust?e", f"{float(row.get('taux_negativite_ajuste', 0.0)):.4f}")
        m4.metric("Ruptures d?tect?es", int(row.get("nb_ruptures", 0)))

        crit_cols = [
            c for c in [
                "likes_norm", "partages_norm", "commentaires_norm",
                "taux_negativite_norm", "score_saw_entropie_0_1", "score_topsis_0_1",
            ]
            if c in df_f.columns
        ]
        if crit_cols:
            df_radar = pd.DataFrame({"Crit?re": crit_cols, "Valeur (0?1)": [float(row[c]) for c in crit_cols]})
            fig_c = px.bar(df_radar, x="Crit?re", y="Valeur (0?1)", title="Profil multicrit?res de l'EA", range_y=[0, 1.05])
            fig_c.update_layout(template="plotly_white", height=320)
            st.plotly_chart(fig_c, width="stretch")

        if not df_tend.empty and "ea_code" in df_tend.columns:
            df_t_ea = df_tend[df_tend["ea_code"] == code_choisi].sort_values("mois")
            if not df_t_ea.empty and "neg_adj_mois" in df_t_ea.columns:
                fig_t = px.line(
                    df_t_ea, x="mois", y="neg_adj_mois", markers=True,
                    title=f"?volution mensuelle de la n?gativit? ajust?e ? {code_choisi}",
                )
                fig_t.update_layout(template="plotly_white", height=320)
                st.plotly_chart(fig_t, width="stretch")

with tab_export:
    st.markdown("T?l?charge le fichier final filtr? ou l'int?gralit? du Top 25 PND.")
    c_dl1, c_dl2, c_dl3 = st.columns(3)
    c_dl1.download_button(
        "T?l?charger CSV (p?rim?tre filtr?)",
        data=df_f.to_csv(index=False).encode("utf-8-sig"),
        file_name="priorisation_pnd_filtre.csv", mime="text/csv", width="stretch",
    )
    c_dl2.download_button(
        "T?l?charger CSV (complet final)",
        data=df_pnd.to_csv(index=False).encode("utf-8-sig"),
        file_name="priorisation_pnd_final.csv", mime="text/csv", width="stretch",
    )
    try:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df_f.to_excel(writer, sheet_name="Priorisation_Filtree", index=False)
            if not df_tend.empty:
                df_tend.to_excel(writer, sheet_name="Tendances_Mensuelles", index=False)
        c_dl3.download_button(
            "T?l?charger Excel (.xlsx)",
            data=buf.getvalue(), file_name="priorisation_pnd_final.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )
    except Exception:
        c_dl3.info("Installe `openpyxl` pour activer l'export Excel.")

