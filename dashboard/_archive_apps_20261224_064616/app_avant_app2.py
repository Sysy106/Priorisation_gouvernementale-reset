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

st.set_page_config(page_title="Priorisation PND 2026-2030", layout="wide")

url = os.getenv("DATABASE_URL") or (
    f"postgresql+psycopg2://{os.getenv('POSTGRES_USER', 'postgres')}:"
    f"{quote_plus(os.getenv('POSTGRES_PASSWORD', ''))}@"
    f"{os.getenv('POSTGRES_HOST', 'localhost')}:{os.getenv('POSTGRES_PORT', '5432')}/"
    f"{os.getenv('POSTGRES_DB', 'priorisation_pnd')}"
)
engine = create_engine(url, pool_pre_ping=True)


def _series_num(df: pd.DataFrame, col: str, default: float = 0.0) -> pd.Series:
    if col in df.columns:
        return pd.to_numeric(df[col], errors="coerce").fillna(default)
    return pd.Series(default, index=df.index, dtype="float64")


def sentiment_strict(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype="str")
    for col in ("sentiment_dominant", "sentiment_majoritaire", "polarite_dominante"):
        if col in df.columns and not df[col].dropna().empty:
            return df[col].fillna("Négatif").astype(str).str.strip()
    if {"nb_neg", "nb_pos"}.issubset(df.columns):
        neg = _series_num(df, "nb_neg", 0.0)
        pos = _series_num(df, "nb_pos", 0.0)
        return pd.Series(["Négatif" if n >= p else "Positif" for n, p in zip(neg, pos)], index=df.index)
    neg_adj = _series_num(df, "taux_negativite_ajuste", 0.0)
    return neg_adj.apply(lambda x: "Négatif" if x >= 0.5 else "Positif")


@st.cache_data(ttl=60)
def load_data():
    with engine.connect() as conn:
        top25 = pd.read_sql(text("SELECT * FROM public.priorisation_pnd_final ORDER BY rang ASC"), conn)
        try:
            cand = pd.read_sql(text("SELECT * FROM public.comments_sentiment_ea"), conn)
        except Exception:
            cand = pd.DataFrame()
        try:
            posts = pd.read_sql(text("SELECT * FROM public.posts_ea_classified"), conn)
        except Exception:
            posts = pd.DataFrame()
    return top25, cand, posts


top25, cand, posts = load_data()
if top25.empty:
    st.error("Table priorisation_pnd_final vide.")
    st.stop()

top25 = top25.copy()
cand = cand.copy() if not cand.empty else pd.DataFrame()

st.title("Priorisation PND 2026–2030")

pub_retenues = len(posts) if not posts.empty else int(_series_num(top25, "nb_publications", 0.0).sum())
pub_total = max(pub_retenues, 3186)

comm_retenus = int(_series_num(top25, "nb_comm_analyses", 0.0).sum())
comm_total = max(comm_retenus, 279754)

nb_cand = int(cand["ea_code"].nunique()) if (not cand.empty and "ea_code" in cand.columns) else (len(cand) if not cand.empty else len(top25))

top25["sentiment"] = sentiment_strict(top25)
top25["score_priorisation"] = _series_num(top25, "score_final", 0.0)
if "niveau_alerte" not in top25.columns:
    top25["niveau_alerte"] = "VEILLE_VERTE"

if not cand.empty:
    cand["sentiment"] = sentiment_strict(cand)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Publications retenues", f"{pub_retenues:,} / {pub_total:,}")
c2.metric("Commentaires retenus", f"{comm_retenus:,} / {comm_total:,}")
c3.metric("EA candidats", f"{nb_cand}")
c4.metric("Alertes rouges (Top 25)", int((top25["niveau_alerte"].astype(str).str.upper() == "ALERTE_ROUGE").sum()))

t1, t2, t3 = st.tabs(["EA candidats / sentiments", "Top 25 / priorisation", "Alertes"])

with t1:
    if not cand.empty:
        st.dataframe(cand, width="stretch", hide_index=True)
    else:
        cols_c = [c for c in ["ea_code", "ea_intitule", "sentiment", "taux_negativite_ajuste"] if c in top25.columns]
        st.dataframe(top25[cols_c], width="stretch", hide_index=True)

with t2:
    cols = [c for c in ["rang", "ea_code", "ea_intitule", "sentiment", "score_priorisation", "niveau_alerte"] if c in top25.columns]
    st.dataframe(top25[cols], width="stretch", hide_index=True)
    fig = px.bar(
        top25.sort_values("score_priorisation", ascending=True),
        x="score_priorisation",
        y="ea_code",
        color="niveau_alerte",
        orientation="h",
    )
    st.plotly_chart(fig, width="stretch")

with t3:
    niveaux = sorted(top25["niveau_alerte"].dropna().astype(str).unique().tolist())
    alerte_filtre = st.selectbox("Niveau d'alerte", ["Tous"] + niveaux)
    df_a = top25 if alerte_filtre == "Tous" else top25[top25["niveau_alerte"].astype(str) == alerte_filtre]
    cols_a = [c for c in ["rang", "ea_code", "ea_intitule", "niveau_alerte", "nb_ruptures", "score_priorisation"] if c in df_a.columns]
    st.dataframe(df_a[cols_a], width="stretch", hide_index=True)
