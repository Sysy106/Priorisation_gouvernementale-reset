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

st.title("Priorisation PND 2026–2030")

pub_retenues = len(posts) if not posts.empty else int(pd.to_numeric(top25.get("nb_publications", 0), errors="coerce").fillna(0).sum())
pub_total = max(pub_retenues, 3186)

comm_retenus = int(pd.to_numeric(top25.get("nb_comm_analyses", 0), errors="coerce").fillna(0).sum())
comm_total = max(comm_retenus, 279754)

nb_cand = len(cand) if not cand.empty else len(top25)

neg_series = pd.to_numeric(top25.get("taux_negativite_ajuste", 0), errors="coerce").fillna(0)
top25["sentiment"] = neg_series.apply(lambda x: "Négatif" if x >= 0.5 else ("Mixte" if x >= 0.25 else "Positif"))
top25["score_priorisation"] = pd.to_numeric(top25.get("score_final", 0), errors="coerce").fillna(0)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Publications retenues", f"{pub_retenues:,} / {pub_total:,}")
c2.metric("Commentaires retenus", f"{comm_retenus:,} / {comm_total:,}")
c3.metric("EA candidats", f"{nb_cand}")
c4.metric("Alertes rouges (Top 25)", int((top25.get("niveau_alerte", "") == "ALERTE_ROUGE").sum()))

t1, t2, t3 = st.tabs(["EA candidats & sentiments", "Top 25 & priorisation", "Alertes"])

with t1:
    if not cand.empty:
        st.dataframe(cand, width="stretch", hide_index=True)
    else:
        st.dataframe(top25[["ea_code", "ea_intitule", "sentiment", "taux_negativite_ajuste"]], width="stretch", hide_index=True)

with t2:
    cols = [c for c in ["rang", "ea_code", "ea_intitule", "sentiment", "score_priorisation", "niveau_alerte"] if c in top25.columns]
    st.dataframe(top25[cols], width="stretch", hide_index=True)
    fig = px.bar(top25.sort_values("score_priorisation", ascending=True), x="score_priorisation", y="ea_code", color="niveau_alerte", orientation="h")
    st.plotly_chart(fig, width="stretch")

with t3:
    alerte_filtre = st.selectbox("Niveau d'alerte", ["Tous"] + sorted(top25["niveau_alerte"].dropna().unique().tolist()))
    df_a = top25 if alerte_filtre == "Tous" else top25[top25["niveau_alerte"] == alerte_filtre]
    st.dataframe(df_a[["rang", "ea_code", "ea_intitule", "niveau_alerte", "nb_ruptures", "score_priorisation"]], width="stretch", hide_index=True)
