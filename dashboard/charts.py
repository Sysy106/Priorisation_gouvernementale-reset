import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

TEMPLATE = "plotly_white"
COULEURS_SENTIMENT = {
    "Négatif": "#C0392B",
    "Mitigé / Neutre": "#D68910",
    "Neutre": "#7F8C8D",
    "Positif": "#1E8449",
    "Indéterminé": "#95A5A6",
}
COULEURS_ALERTE = {
    "ALERTE_ROUGE": "#C0392B",
    "VIGILANCE_ORANGE": "#E67E22",
    "VEILLE_VERTE": "#1E8449",
}


def fig_entonnoir_chronologie(nb_posts: int, nb_ea_cand: int, nb_ea_pert: int, nb_top25: int) -> go.Figure:
    fig = go.Figure(
        go.Funnel(
            y=[
                "1. Corpus classé (E5)",
                "2. EA candidats (avant extraction)",
                "3. EA décisionnels (≥ 3 comm.)",
                "4. Top 25 prioritaire (TOPSIS)",
            ],
            x=[nb_posts, nb_ea_cand, nb_ea_pert, nb_top25],
            textinfo="value+percent initial",
            marker=dict(color=["#2E86C1", "#2874A6", "#1F618D", "#0F2C59"]),
        )
    )
    fig.update_layout(
        title="Entonnoir de sélection du projet",
        template=TEMPLATE,
        height=330,
        margin=dict(l=15, r=15, t=48, b=15),
    )
    return fig


def fig_repartition_sentiment(df: pd.DataFrame, titre: str) -> go.Figure:
    agg = df["sentiment_dominant"].value_counts().reset_index()
    agg.columns = ["sentiment_dominant", "nb_ea"]
    fig = px.pie(
        agg,
        names="sentiment_dominant",
        values="nb_ea",
        hole=0.52,
        color="sentiment_dominant",
        color_discrete_map=COULEURS_SENTIMENT,
        title=titre,
        template=TEMPLATE,
    )
    fig.update_traces(textinfo="label+value+percent")
    fig.update_layout(height=330, margin=dict(l=10, r=10, t=48, b=10))
    return fig


def fig_matrice_priorite_sentiment(df_top: pd.DataFrame) -> go.Figure:
    d = df_top.copy()
    d["taille"] = d["nb_comm_analyses"].clip(lower=1)
    fig = px.scatter(
        d,
        x="taux_negativite_ajuste",
        y="score_priorisation",
        size="taille",
        color="sentiment_dominant",
        hover_name="ea_code",
        hover_data={
            "ea_intitule": True,
            "ministere_structure_pilote": True,
            "niveau_alerte_veille": True,
            "nb_comm_analyses": True,
        },
        color_discrete_map=COULEURS_SENTIMENT,
        labels={
            "taux_negativite_ajuste": "Tension ajustée (Empirical Bayes)",
            "score_priorisation": "Score Entropie–TOPSIS",
            "sentiment_dominant": "Sentiment dominant",
        },
        title="Matrice Top 25 : Tension citoyenne vs Score de priorisation",
        template=TEMPLATE,
    )
    fig.update_layout(height=400, margin=dict(l=10, r=20, t=50, b=20), xaxis_tickformat=".0%")
    return fig


def fig_tendance_mensuelle(df_tend: pd.DataFrame, ea_codes: list[str]) -> go.Figure:
    if df_tend.empty or "mois" not in df_tend.columns:
        fig = go.Figure()
        fig.update_layout(title="Aucune donnée temporelle disponible", template=TEMPLATE)
        return fig
    d = df_tend[df_tend["mois"].astype(str) != "NON_DATE"].copy()
    if ea_codes:
        d = d[d["ea_code"].isin(ea_codes)]
    fig = px.line(
        d,
        x="mois",
        y="taux_negativite_ajuste",
        color="ea_code",
        markers=True,
        hover_data=[c for c in ["nb_commentaires", "polarite_moyenne", "fiabilite"] if c in d.columns],
        labels={"mois": "Mois", "taux_negativite_ajuste": "Tension ajustée", "ea_code": "Code EA"},
        title="Évolution mensuelle de la tension citoyenne",
        template=TEMPLATE,
    )
    fig.update_layout(height=390, hovermode="x unified", yaxis_tickformat=".0%")
    return fig


def fig_repartition_ministeres_top25(df_top: pd.DataFrame) -> go.Figure:
    agg = df_top.groupby(["ministere_structure_pilote", "sentiment_dominant"], as_index=False).agg(nb_ea=("ea_code", "count"))
    ordre = agg.groupby("ministere_structure_pilote")["nb_ea"].sum().sort_values(ascending=True).index.tolist()
    fig = px.bar(
        agg,
        x="nb_ea",
        y="ministere_structure_pilote",
        color="sentiment_dominant",
        orientation="h",
        category_orders={"ministere_structure_pilote": ordre},
        color_discrete_map=COULEURS_SENTIMENT,
        labels={"nb_ea": "EA dans le Top 25", "ministere_structure_pilote": "Ministère / Structure pilote", "sentiment_dominant": "Sentiment dominant"},
        title="Top 25 par ministère pilote et sentiment dominant",
        template=TEMPLATE,
    )
    fig.update_layout(height=max(360, len(ordre) * 28), margin=dict(l=10, r=20, t=50, b=20), barmode="stack")
    return fig


def fig_alertes_veille(df_top: pd.DataFrame) -> go.Figure:
    agg = df_top["niveau_alerte_veille"].value_counts().reset_index()
    agg.columns = ["niveau_alerte_veille", "nb_ea"]
    fig = px.bar(
        agg,
        x="niveau_alerte_veille",
        y="nb_ea",
        color="niveau_alerte_veille",
        color_discrete_map=COULEURS_ALERTE,
        labels={"niveau_alerte_veille": "Niveau d'alerte", "nb_ea": "Nombre d'EA"},
        title="Niveaux d'alerte de veille (Top 25)",
        template=TEMPLATE,
    )
    fig.update_layout(height=340, margin=dict(l=10, r=20, t=50, b=20), showlegend=False)
    return fig
