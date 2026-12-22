import pandas as pd
import plotly.express as px
import streamlit as st
from charts import (
    fig_alertes_veille,
    fig_entonnoir_chronologie,
    fig_matrice_priorite_sentiment,
    fig_repartition_ministeres_top25,
    fig_repartition_sentiment,
    fig_tendance_mensuelle,
)
from data_loader import load_all_datasets

st.set_page_config(
    page_title="PND 2026–2030 | Outil de Veille et Priorisation",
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
      .hero h1 {margin: 0 0 0.25rem 0; font-size: 1.55rem; color: #FFFFFF;}
      .hero p {margin: 0; font-size: 0.92rem; opacity: 0.92;}
      .note {
        background: #FEF9E7; border-left: 4px solid #D68910;
        padding: 0.6rem 0.9rem; border-radius: 5px; font-size: 0.88rem; color: #5D4037; margin-bottom: 0.9rem;
      }
      .alert-box {
        background: #FDEDEC; border-left: 5px solid #C0392B;
        padding: 0.7rem 1rem; border-radius: 6px; margin-bottom: 0.7rem; color: #78281F;
      }
      .kpi-sub {
        font-size: 0.77rem; color: #4A5568; margin-top: -0.45rem; margin-bottom: 0.5rem;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

ONGLES = [
    "1. Candidats (63 EA) et Scores TOPSIS",
    "2. 63 EA et Sentiments des commentaires",
    "3. Top 25 et Sentiments des commentaires",
    "4. Tendances mensuelles (Top 25)",
    "5. Gouvernance et Validation (Top 25)",
    "6. Alertes et Orientation Veille (Top 25)",
]

COLS_SCENARIO_63 = [
    "rang_candidat",
    "ea_code",
    "ea_intitule",
    "pilier",
    "programme",
    "pertinent_decision",
    "score_topsis",
    "score_entropie_topsis",
    "score_priorisation",
]

COLS_SENTIMENT_EXTRA = [
    "sentiment_dominant",
    "taux_negativite_ajuste",
    "taux_positif",
    "taux_neutre",
]

COLS_TOP25_SENTIMENTS = [
    "rang",
    "ea_code",
    "ea_intitule",
    "pilier",
    "programme",
    "score_topsis",
    "score_priorisation",
    "sentiment_dominant",
    "taux_negativite_ajuste",
]

COLS_GOUVERNANCE_TOP25 = [
    "rang",
    "ea_code",
    "ea_intitule",
    "pilier",
    "programme",
    "score_topsis",
    "score_priorisation",
    "sentiment_dominant",
    "taux_negativite_ajuste",
    "projet_associe",
    "ministere_structure_pilote",
    "Budget PLF 2026 (FCFA)",
    "Statut Opérationnel",
    "Niveau de Priorité",
    "action_planification_ref",
]

COLS_VEILLE_TOP25 = [
    "rang",
    "ea_code",
    "ea_intitule",
    "pilier",
    "programme",
    "score_topsis",
    "score_priorisation",
    "sentiment_dominant",
    "taux_negativite_ajuste",
    "projet_associe",
    "ministere_structure_pilote",
    "Budget PLF 2026 (FCFA)",
    "Statut Opérationnel",
    "Niveau de Priorité",
    "action_planification_ref",
    "urgence_action_rapide",
    "type_signal_veille",
    "niveau_alerte_veille",
    "orientation_action_veille",
]


def _union_options(df_a: pd.DataFrame, df_b: pd.DataFrame, col: str) -> list[str]:
    vals = set()
    for df in (df_a, df_b):
        if df is not None and not df.empty and col in df.columns:
            s = df[col].dropna().astype(str).str.strip()
            vals.update(v for v in s.unique().tolist() if v and v.lower() != "nan")
    return sorted(vals)


def ensure_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.copy()
    if "rang" not in out.columns and "rang_candidat" in out.columns:
        out["rang"] = out["rang_candidat"]
    if "rang_candidat" not in out.columns and "rang" in out.columns:
        out["rang_candidat"] = out["rang"]
    if "rang" in out.columns:
        out["rang"] = pd.to_numeric(out["rang"], errors="coerce").fillna(999).astype(int)
    if "est_dans_top25" not in out.columns:
        out["est_dans_top25"] = True

    if "score_topsis" not in out.columns:
        for src_col in ("score_entropie_topsis", "score_topsis_brut", "score_priorisation"):
            if src_col in out.columns:
                out["score_topsis"] = out[src_col]
                break

    for col in [
        "action_planification_ref",
        "projet_associe",
        "ministere_structure_pilote",
        "Budget PLF 2026 (FCFA)",
        "type_signal_veille",
        "niveau_alerte_veille",
        "orientation_action_veille",
        "pilier",
        "programme",
        "sentiment_dominant",
        "Statut Opérationnel",
        "Niveau de Priorité",
    ]:
        if col not in out.columns:
            out[col] = "NON_RENSEIGNE"
        else:
            out[col] = out[col].fillna("NON_RENSEIGNE").astype(str).str.strip()
            out.loc[out[col] == "", col] = "NON_RENSEIGNE"
    out["niveau_alerte_veille"] = out["niveau_alerte_veille"].str.upper()

    if "urgence_action_rapide" not in out.columns:
        def _urg(r):
            a = str(r.get("niveau_alerte_veille", "")).strip().upper()
            if a == "ALERTE_ROUGE":
                return "1. ACTION IMMÉDIATE (ALERTE ROUGE)"
            if a == "VIGILANCE_ORANGE":
                return "2. ACTION PRIORITAIRE (VIGILANCE ORANGE)"
            return "3. SUIVI COURANT (VEILLE VERTE)"
        out["urgence_action_rapide"] = out.apply(_urg, axis=1)
    return out


data = load_all_datasets()
df_posts = data.get("posts", pd.DataFrame())
df_cand = ensure_columns(data.get("candidats", pd.DataFrame()))
df_top25 = ensure_columns(data.get("top25", pd.DataFrame()))
df_tend = data.get("tendances", pd.DataFrame())
sources = data.get("sources", {"candidats": "N/A", "top25": "N/A", "tendances": "N/A"})

# --- Barre latérale ---
st.sidebar.title("Filtres PND 2026–2030")
if st.sidebar.button("Réinitialiser les filtres", width="stretch"):
    for k in ("sel_sent", "sel_min", "sel_alerte", "recherche_pnd"):
        st.session_state.pop(k, None)
    st.rerun()

if not df_cand.empty or not df_top25.empty:
    sent_dispo = _union_options(df_cand, df_top25, "sentiment_dominant")
    sel_sent = st.sidebar.multiselect("Sentiment des commentaires", sent_dispo, default=sent_dispo, key="sel_sent")

    min_dispo = _union_options(df_cand, df_top25, "ministere_structure_pilote")
    sel_min = st.sidebar.multiselect("Ministère / Structure", min_dispo, default=[], key="sel_min")

    alerte_dispo = _union_options(df_cand, df_top25, "niveau_alerte_veille")
    sel_alerte = st.sidebar.multiselect("Niveau d'alerte veille", alerte_dispo, default=alerte_dispo, key="sel_alerte")

    recherche = st.sidebar.text_input("Rechercher (EA, projet, budget)", "", key="recherche_pnd").strip().lower()

    def filtrer(d: pd.DataFrame, appliquer_alerte: bool = True) -> pd.DataFrame:
        if d is None or d.empty:
            return pd.DataFrame()
        out = d.copy()
        if sel_sent:
            out = out[out["sentiment_dominant"].astype(str).isin(sel_sent)]
        if sel_min:
            out = out[out["ministere_structure_pilote"].astype(str).isin(sel_min)]
        if appliquer_alerte and sel_alerte:
            out = out[out["niveau_alerte_veille"].astype(str).isin(sel_alerte)]
        if recherche:
            mask = (
                out["ea_code"].astype(str).str.lower().str.contains(recherche, na=False)
                | out["ea_intitule"].astype(str).str.lower().str.contains(recherche, na=False)
                | out["projet_associe"].astype(str).str.lower().str.contains(recherche, na=False)
                | out["Budget PLF 2026 (FCFA)"].astype(str).str.lower().str.contains(recherche, na=False)
            )
            out = out[mask]
        return out

    df_cand_f = filtrer(df_cand, appliquer_alerte=False)
    df_top25_f = filtrer(df_top25, appliquer_alerte=True)
else:
    df_cand_f, df_top25_f = df_cand, df_top25

with st.sidebar.expander("Sources de données"):
    st.caption(f"Candidats : `{sources.get('candidats', 'N/A')}`")
    st.caption(f"Top 25 : `{sources.get('top25', 'N/A')}`")
    st.caption(f"Tendances : `{sources.get('tendances', 'N/A')}`")
    if not df_top25.empty:
        st.caption(f"Top 25 brut : {len(df_top25)} EA | Alertes : {df_top25['niveau_alerte_veille'].value_counts().to_dict()}")

# --- En-tête ---
st.markdown(
    """
    <div class="hero">
      <h1>Analyse de sentiment des commentaires pour la priorisation automatique des sujets d'intérêt gouvernemental : Cas de Facebook</h1>
      <p>Parcours consécutif : 63 EA (Scores) → + Sentiments des commentaires → Top 25 et Sentiments des commentaires → Tendances → Gouvernance et Validation → Alertes</p>
    </div>
    <div class="note">
      <strong>Cadre d’usage :</strong> l’analyse de sentiment porte exclusivement sur les <strong>commentaires citoyens exploitables</strong>-formule unique Entropie–TOPSIS et Empirical Bayes.
    </div>
    """,
    unsafe_allow_html=True,
)

if df_cand.empty and df_top25.empty:
    st.error("Aucune donnée détectée. Exécutez les cellules 8 à 11 du notebook.")
    st.stop()

# --- KPIs (6 colonnes claires et précises) ---
TOTAL_POSTS_BRUTS = 3186
TOTAL_COMM_BRUTS = 279754
COMM_EXPLOITABLES = 1280
TOTAL_EA_PND = 64

nb_posts = (
    len(df_posts)
    if (df_posts is not None and not df_posts.empty)
    else (int(pd.to_numeric(df_cand_f.get("nb_publications", 0), errors="coerce").fillna(0).sum()) if not df_cand_f.empty else 2072)
)
nb_cand = len(df_cand_f)
nb_pert = int(df_cand_f["pertinent_decision"].sum()) if (not df_cand_f.empty and "pertinent_decision" in df_cand_f.columns) else nb_cand
nb_top = len(df_top25_f)
nb_alertes = int((df_top25_f["niveau_alerte_veille"] == "ALERTE_ROUGE").sum()) if not df_top25_f.empty else 0
sent_dom = (
    df_top25_f["sentiment_dominant"].mode().iloc[0]
    if (not df_top25_f.empty and not df_top25_f["sentiment_dominant"].mode().empty)
    else "N/A"
)

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("1. Publications FR", f"{nb_posts:,} / {TOTAL_POSTS_BRUTS:,}")
c1.markdown("<div class='kpi-sub'>Publications dédupliquées sur le total collecté</div>", unsafe_allow_html=True)

c2.metric("2. Commentaires exploitables", f"{COMM_EXPLOITABLES:,} / {TOTAL_COMM_BRUTS:,}")
c2.markdown("<div class='kpi-sub'>Commentaires citoyens analysés pour le sentiment</div>", unsafe_allow_html=True)

c3.metric("3. EA candidats", f"{nb_cand} / {TOTAL_EA_PND}")
c3.markdown("<div class='kpi-sub'>Effets Attendus retenus sur les 64 EA du PND</div>", unsafe_allow_html=True)

c4.metric("4. Top 25 retenu", f"{nb_top} / {max(nb_cand, 1)}")
c4.markdown("<div class='kpi-sub'>Priorités retenues sur les 63 EA candidats</div>", unsafe_allow_html=True)

c5.metric("Sentiment des commentaires", sent_dom)
c5.markdown("<div class='kpi-sub'>Polarité dominante des commentaires (Top 25)</div>", unsafe_allow_html=True)

c6.metric("Alertes rouges", f"{nb_alertes} / {max(nb_top, 1)}")
c6.markdown("<div class='kpi-sub'>Sujets en alerte rouge sur le Top 25</div>", unsafe_allow_html=True)

if not df_top25_f.empty:
    df_rouges = df_top25_f[df_top25_f["niveau_alerte_veille"] == "ALERTE_ROUGE"].sort_values("rang")
    df_urg = df_top25_f[df_top25_f["niveau_alerte_veille"].isin(["ALERTE_ROUGE", "VIGILANCE_ORANGE"])].sort_values("rang")
    if not df_urg.empty:
        codes_rouges = ", ".join(df_rouges["ea_code"].astype(str).tolist()) if not df_rouges.empty else "aucune"
        st.markdown(
            f"<div class='alert-box'><strong>Action rapide recommandée :</strong> {len(df_rouges)} alerte(s) rouge(s) ({codes_rouges}) et {int((df_urg['niveau_alerte_veille'] == 'VIGILANCE_ORANGE').sum())} vigilance(s) orange(s) à examiner en priorité.</div>",
            unsafe_allow_html=True,
        )

# --- Navigation consécutive persistante ---
if "onglet_idx" not in st.session_state:
    st.session_state.onglet_idx = 0

st.session_state.onglet_idx = st.radio(
    "Parcours consécutif (cliquez dans l'ordre ou utilisez Précédent / Suivant)",
    options=list(range(len(ONGLES))),
    format_func=lambda i: ONGLES[i],
    index=st.session_state.onglet_idx,
    horizontal=True,
    key="radio_onglet_consecutif",
)
idx = st.session_state.onglet_idx

nav_l, nav_m, nav_r = st.columns([1, 4, 1])
with nav_l:
    if st.button("← Onglet précédent", disabled=(idx == 0), width="stretch"):
        st.session_state.onglet_idx = max(0, idx - 1)
        st.rerun()
with nav_m:
    st.caption(f"Étape {idx + 1} / {len(ONGLES)} : **{ONGLES[idx]}**")
with nav_r:
    if st.button("Onglet suivant →", disabled=(idx == len(ONGLES) - 1), width="stretch"):
        st.session_state.onglet_idx = min(len(ONGLES) - 1, idx + 1)
        st.rerun()

st.divider()

# 1. 63 candidats jusqu'au score (entonnoir bleu + cercle répartition des sentiments des commentaires - 63 EA)
if idx == 0:
    col_g1, col_g2 = st.columns([1.2, 1.0])
    with col_g1:
        st.plotly_chart(fig_entonnoir_chronologie(nb_posts, nb_cand, nb_pert, nb_top), width="stretch")
    with col_g2:
        st.plotly_chart(
            fig_repartition_sentiment(df_cand_f, "Sentiments des commentaires (63 EA)"),
            width="stretch",
        )

    cols_1 = [c for c in COLS_SCENARIO_63 if c in df_cand_f.columns and c != "score_priorisation"]
    if not cols_1:
        cols_1 = [c for c in df_cand_f.columns if c != "sentiment_dominant"]
    df_view_1 = df_cand_f[cols_1].rename(columns={"score_topsis": "score_total"})
    st.dataframe(df_view_1, width="stretch", hide_index=True, height=400)
    st.download_button(
        "Exporter 63 EA & scores (CSV)",
        data=df_view_1.to_csv(index=False).encode("utf-8-sig"),
        file_name="ea_candidats_63_scores.csv",
        mime="text/csv",
    )

# 2. Sortie des 63 EA + sentiments des commentaires
elif idx == 1:
    col_l, col_r = st.columns([1.0, 1.35])
    with col_l:
        st.plotly_chart(
            fig_repartition_sentiment(df_cand_f, "Sentiments des commentaires (63 EA)"),
            width="stretch",
        )
    with col_r:
        if not df_cand_f.empty and "taux_negativite_ajuste" in df_cand_f.columns:
            df_top_neg = (
                df_cand_f.assign(
                    taux_neg_num=pd.to_numeric(df_cand_f["taux_negativite_ajuste"], errors="coerce").fillna(0)
                )
                .sort_values("taux_neg_num", ascending=False)
                .head(15)
            )
            fig_neg_63 = px.bar(
                df_top_neg,
                x="taux_neg_num",
                y="ea_code",
                color="sentiment_dominant",
                orientation="h",
                title="Top 15 des EA les plus sensibles (négativité des commentaires EB)",
                labels={"taux_neg_num": "Taux de négativité ajusté (commentaires)", "ea_code": "Code EA"},
                hover_data=["ea_intitule", "pilier"],
            )
            fig_neg_63.update_layout(yaxis={"categoryorder": "total ascending"}, height=360)
            st.plotly_chart(fig_neg_63, width="stretch")

    cols_base = [c for c in COLS_SCENARIO_63 if c in df_cand_f.columns and c != "score_priorisation"]
    cols_sent = [c for c in COLS_SENTIMENT_EXTRA if c in df_cand_f.columns]
    cols_2 = list(dict.fromkeys(cols_base + cols_sent))
    df_view_2 = df_cand_f[cols_2].rename(columns={"score_topsis": "score_total"})
    st.dataframe(df_view_2, width="stretch", hide_index=True, height=430)
    st.download_button(
        "Exporter 63 EA + sentiments des commentaires (CSV)",
        data=df_view_2.to_csv(index=False).encode("utf-8-sig"),
        file_name="ea_candidats_63_sentiments_commentaires.csv",
        mime="text/csv",
    )

# 3. Top 25 et sentiments des commentaires côte à côte + histogramme des scores
elif idx == 2:
    col_l, col_r = st.columns([1.0, 1.35])
    with col_l:
        st.plotly_chart(fig_repartition_sentiment(df_top25_f, "Sentiment des commentaires (Top 25)"), width="stretch")
    with col_r:
        st.plotly_chart(fig_matrice_priorite_sentiment(df_top25_f), width="stretch")

    if not df_top25_f.empty and "score_topsis" in df_top25_f.columns:
        df_sc_top = df_top25_f.assign(
            score_num=pd.to_numeric(df_top25_f["score_topsis"], errors="coerce").fillna(0)
        )
        fig_hist_top25 = px.histogram(
            df_sc_top,
            x="score_num",
            color="sentiment_dominant",
            nbins=10,
            title="Histogramme des scores TOPSIS (Top 25) par sentiment des commentaires",
            labels={"score_num": "Score TOPSIS", "count": "Nombre d'EA", "sentiment_dominant": "Sentiment (commentaires)"},
            barmode="group",
        )
        fig_hist_top25.update_layout(height=340)
        st.plotly_chart(fig_hist_top25, width="stretch")

    cols_3 = [c for c in COLS_TOP25_SENTIMENTS if c in df_top25_f.columns]
    df_view_3 = df_top25_f.sort_values("rang")[cols_3]
    st.dataframe(df_view_3, width="stretch", hide_index=True, height=380)
    st.download_button(
        "Exporter Top 25 & sentiments des commentaires (CSV)",
        data=df_view_3.to_csv(index=False).encode("utf-8-sig"),
        file_name="top25_sentiments_commentaires.csv",
        mime="text/csv",
    )

# 4. Tendances mensuelles (Top 25)
elif idx == 3:
    if df_tend is None or df_tend.empty:
        st.warning("La table `tendances_top25_mensuel` n'est pas encore disponible.")
    else:
        codes_top = set(df_top25_f["ea_code"].astype(str).unique()) if not df_top25_f.empty else set()
        df_tend_top = df_tend[df_tend["ea_code"].astype(str).isin(codes_top)] if codes_top else df_tend
        codes_t = sorted(df_tend_top["ea_code"].dropna().astype(str).unique().tolist())
        sel_t = st.multiselect("Comparer les EA du Top 25 dans le temps", codes_t, default=codes_t[:5])
        st.plotly_chart(fig_tendance_mensuelle(df_tend_top, sel_t), width="stretch")

# 5. Gouvernance et validation (Top 25 uniquement)
elif idx == 4:
    st.plotly_chart(fig_repartition_ministeres_top25(df_top25_f), width="stretch")
    cols_5 = [c for c in COLS_GOUVERNANCE_TOP25 if c in df_top25_f.columns]
    df_view_5 = df_top25_f.sort_values("rang")[cols_5]
    st.dataframe(df_view_5, width="stretch", hide_index=True, height=400)
    st.download_button(
        "Exporter Gouvernance et Validation Top 25 (CSV)",
        data=df_view_5.to_csv(index=False).encode("utf-8-sig"),
        file_name="top25_gouvernance_validation.csv",
        mime="text/csv",
    )

# 6. Alertes et orientation veille (Top 25 uniquement)
else:
    st.plotly_chart(fig_alertes_veille(df_top25_f), width="stretch")
    cols_6 = [c for c in COLS_VEILLE_TOP25 if c in df_top25_f.columns]
    df_view_6 = df_top25_f.sort_values(["urgence_action_rapide", "rang"])[cols_6]
    st.dataframe(df_view_6, width="stretch", hide_index=True, height=400)
    st.download_button(
        "Exporter Fiches de veille Top 25 (CSV)",
        data=df_view_6.to_csv(index=False).encode("utf-8-sig"),
        file_name="fiches_veille_top25.csv",
        mime="text/csv",
    )