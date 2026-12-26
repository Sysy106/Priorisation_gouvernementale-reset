import os
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parent.parent
env_path = ROOT / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

st.set_page_config(
    page_title="PND 2026-2030 / Analyse de sentiments e t priorisation",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .block-container {padding-top: 1.1rem; padding-bottom: 2rem;}
      [data-testid="stMetricValue"] {font-size: 1.45rem; font-weight: 700;}
      .hero {
        background: linear-gradient(135deg, #0F2C59 0%, #1B4F72 100%);
        color: #FFFFFF; padding: 1.15rem 1.4rem; border-radius: 10px; margin-bottom: 0.9rem;
      }
      .hero h1 {margin: 0 0 0.25rem 0; font-size: 1.42rem; color: #FFFFFF;}
      .hero p {margin: 0; font-size: 0.9rem; opacity: 0.92;}
      .alert-box {
        background: #FDEDEC; border-left: 5px solid #C0392B;
        padding: 0.7rem 1rem; border-radius: 6px; margin-bottom: 0.7rem; color: #78281F;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

ONGLES = [
    "1. Candidats / Scores TOPSIS",
    "2. Candidats + Sentiments",
    "3. Top 25 / Sentiments",
    "4. Alertes / Orientation Veille",
]


def _engine():
    url = os.getenv("DATABASE_URL") or (
        f"postgresql+psycopg2://{os.getenv('POSTGRES_USER', 'postgres')}:"
        f"{quote_plus(os.getenv('POSTGRES_PASSWORD', ''))}@"
        f"{os.getenv('POSTGRES_HOST', 'localhost')}:{os.getenv('POSTGRES_PORT', '5432')}/"
        f"{os.getenv('POSTGRES_DB', 'priorisation_pnd')}"
    )
    return create_engine(url, pool_pre_ping=True)


def _num(df: pd.DataFrame, col: str, default: float = 0.0) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype="float64")
    if col in df.columns:
        return pd.to_numeric(df[col], errors="coerce").fillna(default)
    return pd.Series(default, index=df.index, dtype="float64")


def _sentiment_strict(df: pd.DataFrame) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype="str")
    for col in ("sentiment_dominant", "sentiment_majoritaire", "polarite_dominante"):
        if col in df.columns and not df[col].dropna().empty:
            return df[col].fillna("Negatif").astype(str).str.strip().replace({"Mixte": "Negatif", "MIXTE": "Negatif"})
    if {"nb_neg", "nb_pos"}.issubset(df.columns):
        neg = _num(df, "nb_neg")
        pos = _num(df, "nb_pos")
        return pd.Series(["Negatif" if n >= p else "Positif" for n, p in zip(neg, pos)], index=df.index)
    neg_adj = _num(df, "taux_negativite_ajuste")
    return neg_adj.apply(lambda x: "Negatif" if x >= 0.5 else "Positif")


@st.cache_data(ttl=30)
def charger_donnees():
    sources = {}
    posts = comms = top25 = pd.DataFrame()
    with _engine().connect() as conn:
        for key, sql, order in [
            ("top25", "SELECT * FROM public.priorisation_pnd_final", " ORDER BY rang ASC"),
            ("posts", "SELECT * FROM public.posts_ea_classified", ""),
            ("comms", "SELECT * FROM public.comments_sentiment_ea", ""),
        ]:
            try:
                df = pd.read_sql(text(sql + order), conn)
                sources[key] = f"{len(df)} lignes"
                if key == "top25":
                    top25 = df
                elif key == "posts":
                    posts = df
                else:
                    comms = df
            except Exception as exc:
                sources[key] = f"erreur: {exc}"
    return posts, comms, top25, sources


df_posts, df_comms, df_top25, sources = charger_donnees()

if df_top25.empty and df_posts.empty:
    st.error("Aucune table exploitable dans PostgreSQL.")
    st.stop()

top25 = df_top25.copy()
if not top25.empty:
    top25["rang"] = _num(top25, "rang", 999).astype(int)
    top25["sentiment_dominant"] = _sentiment_strict(top25)
    if "niveau_alerte_veille" not in top25.columns:
        top25["niveau_alerte_veille"] = top25["niveau_alerte"] if "niveau_alerte" in top25.columns else "VEILLE_VERTE"
    top25["niveau_alerte_veille"] = top25["niveau_alerte_veille"].fillna("VEILLE_VERTE").astype(str).str.upper()

if not df_posts.empty and "ea_code" in df_posts.columns:
    cand_ea = (
        df_posts.dropna(subset=["ea_code"])
        .groupby("ea_code", as_index=False)
        .agg(nb_publications=("postId", "count") if "postId" in df_posts.columns else ("ea_code", "size"))
    )
    if not top25.empty and "ea_code" in top25.columns:
        merge_cols = [
            c for c in [
                "ea_code", "ea_intitule", "programme", "pilier", "rang",
                "nb_comm_analyses", "taux_negativite_ajuste", "sentiment_dominant",
                "niveau_alerte_veille", "score_final", "score_topsis",
            ]
            if c in top25.columns
        ]
        cand_ea = cand_ea.merge(top25[merge_cols], on="ea_code", how="left")
else:
    cand_ea = top25.copy()

st.sidebar.title("Filtres PND 2026-2030")
if st.sidebar.button("Actualiser / Vider le cache", width="stretch"):
    st.cache_data.clear()
    st.rerun()

with st.sidebar.expander("Tables PostgreSQL", expanded=True):
    for k, v in sources.items():
        st.caption(f"{k} : {v}")

st.markdown(
    """
    <div class="hero">
      <h1>Analyse de sentiments pour la priorisation automatique des sujets d'interet gouvernemental : cas sur le Programme National de Developpement (PND) 2026-2030</h1>
      <p>Parcours consecutif : Candidats / Scores TOPSIS -> Candidats + Sentiments -> Top 25 / Sentiments -> Alertes</p>
    </div>
    """,
    unsafe_allow_html=True,
)

total_posts_env = int(os.getenv("TOTAL_POSTS_BRUTS", "0") or 0)
pub_ret = len(df_posts) if not df_posts.empty else int(_num(top25, "nb_publications").sum())
pub_lbl = f"{pub_ret:,} / {total_posts_env:,}" if total_posts_env > 0 else f"{pub_ret:,}"

total_comm_env = int(os.getenv("TOTAL_COMM_BRUTS", "0") or 0)
comm_ret = len(df_comms) if not df_comms.empty else int(_num(top25, "nb_comm_analyses").sum())
comm_lbl = f"{comm_ret:,} / {total_comm_env:,}" if total_comm_env > 0 else f"{comm_ret:,}"

nb_cand = int(cand_ea["ea_code"].nunique()) if (not cand_ea.empty and "ea_code" in cand_ea.columns) else len(cand_ea)
nb_top = len(top25)
nb_rouges = int((top25["niveau_alerte_veille"] == "ALERTE_ROUGE").sum()) if not top25.empty else 0

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Publications exploitables", pub_lbl)
c2.metric("Commentaires analyses", comm_lbl)
c3.metric("EA candidats", f"{nb_cand} / 64")
c4.metric("Top 25 retenu", f"{nb_top} / {max(nb_cand, 1)}")
c5.metric("Alertes rouges", f"{nb_rouges}")

if nb_rouges > 0:
    codes_r = ", ".join(top25.loc[top25["niveau_alerte_veille"] == "ALERTE_ROUGE", "ea_code"].astype(str).tolist())
    st.markdown(
        f"<div class='alert-box'><strong>Action rapide recommandee :</strong> {nb_rouges} alerte(s) rouge(s) ({codes_r}).</div>",
        unsafe_allow_html=True,
    )

if "onglet_idx" not in st.session_state:
    st.session_state.onglet_idx = 0

st.session_state.onglet_idx = st.radio(
    "Parcours consecutif",
    options=list(range(len(ONGLES))),
    format_func=lambda i: ONGLES[i],
    index=st.session_state.onglet_idx,
    horizontal=True,
)
idx = st.session_state.onglet_idx

if idx == 0:
    cols = [c for c in ["rang", "ea_code", "ea_intitule", "pilier", "programme", "nb_publications", "score_topsis", "score_final"] if c in cand_ea.columns]
    sort_col = "rang" if "rang" in cand_ea.columns else "nb_publications"
    asc = [True] if sort_col == "rang" else [False]
    st.dataframe(cand_ea.sort_values(sort_col, ascending=asc)[cols] if cols else cand_ea, width="stretch", hide_index=True, height=430)
elif idx == 1:
    cols = [c for c in ["ea_code", "ea_intitule", "nb_publications", "nb_comm_analyses", "taux_negativite_ajuste", "sentiment_dominant"] if c in cand_ea.columns]
    st.dataframe(cand_ea[cols] if cols else cand_ea, width="stretch", hide_index=True, height=430)
    if not df_comms.empty:
        with st.expander("Apercu des commentaires analyses (comments_sentiment_ea)"):
            c_cols = [c for c in ["_parent_pageName", "authorName", "raw_text", "comment_likes"] if c in df_comms.columns]
            st.dataframe(df_comms[c_cols].head(200) if c_cols else df_comms.head(200), width="stretch", hide_index=True)
elif idx == 2:
    col_l, col_r = st.columns([1.0, 1.35])
    with col_l:
        st.plotly_chart(px.pie(top25, names="sentiment_dominant", title="Sentiment dominant (Top 25)"), width="stretch")
    with col_r:
        y_col = "taux_negativite_ajuste" if "taux_negativite_ajuste" in top25.columns else "nb_comm_analyses"
        st.plotly_chart(
            px.bar(top25.sort_values(y_col, ascending=True), x=y_col, y="ea_code", color="sentiment_dominant", orientation="h", title="Top 25 / Sentiment"),
            width="stretch",
        )
    cols = [c for c in ["rang", "ea_code", "ea_intitule", "pilier", "programme", "nb_publications", "nb_comm_analyses", "taux_negativite_ajuste", "sentiment_dominant"] if c in top25.columns]
    st.dataframe(top25.sort_values("rang")[cols] if cols else top25, width="stretch", hide_index=True, height=380)
else:
    st.plotly_chart(
        px.histogram(top25, x="niveau_alerte_veille", color="sentiment_dominant", barmode="group", title="Alertes veille Top 25"),
        width="stretch",
    )
    cols = [c for c in ["rang", "ea_code", "ea_intitule", "niveau_alerte_veille", "taux_negativite_ajuste", "sentiment_dominant"] if c in top25.columns]
    st.dataframe(top25.sort_values("rang")[cols] if cols else top25, width="stretch", hide_index=True, height=400)
