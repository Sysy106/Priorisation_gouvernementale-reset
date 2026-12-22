from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st
from sqlalchemy import text
from config import PROCESSED_DIR, ROOT_EXPORTS_DIR, ROOT_PROCESSED_DIR, get_engine


def _read_table_or_file(pg_table: str, filenames: list[str]) -> tuple[pd.DataFrame, str]:
    engine = get_engine()
    if engine is not None:
        try:
            df = pd.read_sql(text(f'SELECT * FROM "{pg_table}";'), engine)
            if len(df) > 0:
                return df, f"PostgreSQL ({pg_table})"
        except Exception:
            pass

    for folder in (PROCESSED_DIR, ROOT_PROCESSED_DIR, ROOT_EXPORTS_DIR, Path.cwd()):
        if not folder.exists():
            continue
        for name in filenames:
            p = folder / name
            if p.exists():
                try:
                    if p.suffix == ".parquet":
                        return pd.read_parquet(p), f"Parquet ({p.name})"
                    if p.suffix == ".csv":
                        return pd.read_csv(p), f"CSV ({p.name})"
                except Exception:
                    continue
    return pd.DataFrame(), "Introuvable"


def _col_series(df: pd.DataFrame, candidates: list[str], default) -> pd.Series:
    for col in candidates:
        if col in df.columns:
            return df[col]
    return pd.Series(default, index=df.index)


def _compute_sentiment_dominant(df: pd.DataFrame) -> pd.Series:
    for col in ("sentiment_dominant", "sentiment_dom", "sentiment_majoritaire"):
        if col in df.columns and df[col].notna().any():
            return df[col].fillna("Indéterminé").astype(str).str.strip().str.capitalize()

    pos_c = next((c for c in df.columns if "taux_pos" in c.lower() or "pct_pos" in c.lower()), None)
    neu_c = next((c for c in df.columns if "taux_neu" in c.lower() or "pct_neu" in c.lower()), None)
    neg_c = next((c for c in df.columns if "taux_neg_brut" in c.lower() or "pct_neg" in c.lower()), None)
    if pos_c and neu_c and neg_c:
        sub = df[[pos_c, neu_c, neg_c]].apply(pd.to_numeric, errors="coerce").fillna(0.0)
        return sub.idxmax(axis=1).map({pos_c: "Positif", neu_c: "Neutre", neg_c: "Négatif"}).fillna("Indéterminé")

    neg_series = pd.to_numeric(
        _col_series(df, ["taux_negativite_ajuste", "taux_negativite"], 0.0), errors="coerce"
    ).fillna(0.0)
    return neg_series.apply(
        lambda v: "Négatif" if v >= 0.50 else ("Mitigé / Neutre" if v >= 0.30 else "Positif")
    )


def _ensure_veille_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    neg = pd.to_numeric(_col_series(out, ["taux_negativite_ajuste", "taux_negativite"], 0.0), errors="coerce").fillna(0.0)
    q75 = float(neg.quantile(0.75)) if len(out) else 0.35
    delta_neg = pd.to_numeric(_col_series(out, ["dernier_delta_neg_ajuste_1m", "delta_neg_ajuste_1m"], 0.0), errors="coerce").fillna(0.0)
    pers = pd.to_numeric(_col_series(out, ["max_mois_consecutifs", "mois_consecutifs_actifs"], 0), errors="coerce").fillna(0).astype(int)
    fiab = _col_series(out, ["fiabilite"], "FAIBLE").astype(str).str.upper()
    statut = _col_series(out, ["Statut Opérationnel", "statut_operationnel"], "").astype(str).str.lower()

    if "niveau_alerte_veille" not in out.columns:
        def _alerte(i):
            if delta_neg.iloc[i] > 0.03 and neg.iloc[i] >= q75 and fiab.iloc[i] != "FAIBLE":
                return "ALERTE_ROUGE"
            if neg.iloc[i] >= q75 or pers.iloc[i] >= 3:
                return "VIGILANCE_ORANGE"
            return "VEILLE_VERTE"
        out["niveau_alerte_veille"] = [_alerte(i) for i in range(len(out))]

    if "type_signal_veille" not in out.columns:
        def _type(i):
            s = statut.iloc[i]
            if any(k in s for k in ("non démarr", "attente", "planifi", "validé")):
                return "SIGNAL_ANTICIPATION" if (pers.iloc[i] >= 2 or neg.iloc[i] >= q75) else "SUIVI_PREPARATION"
            if neg.iloc[i] >= q75:
                return "VIGILANCE_EXECUTION"
            if pers.iloc[i] >= 3:
                return "SUIVI_PERENNITE"
            return "ACQUIS_COMMUNICATION"
        out["type_signal_veille"] = [_type(i) for i in range(len(out))]

    if "orientation_action_veille" not in out.columns:
        mapping = {
            "SIGNAL_ANTICIPATION": "Vérifier le besoin citoyen avant lancement / communication ciblée",
            "SUIVI_PREPARATION": "Surveiller l'émergence du sujet en amont",
            "VIGILANCE_EXECUTION": "Audit opérationnel / suivi de mise en œuvre & retour terrain",
            "SUIVI_PERENNITE": "Évaluer la durabilité et préparer le bilan de suivi",
            "ACQUIS_COMMUNICATION": "Valorisation institutionnelle / veille légère",
        }
        out["orientation_action_veille"] = out["type_signal_veille"].map(mapping).fillna("Veille standard")

    if "validation_humaine_tinto" not in out.columns:
        out["validation_humaine_tinto"] = "VALIDÉ"
    else:
        out["validation_humaine_tinto"] = out["validation_humaine_tinto"].fillna("NON_RENSEIGNE").astype(str).str.strip().str.upper()

    return out


def _normalize_ea_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col, default in [
        ("ea_code", "EA-00"),
        ("ea_intitule", ""),
        ("pilier", "NON_RENSEIGNE"),
        ("programme", "NON_RENSEIGNE"),
        ("Statut Opérationnel", "NON_RENSEIGNE"),
        ("fiabilite", "FAIBLE"),
    ]:
        if col not in out.columns:
            out[col] = default

    if "ministere_structure_pilote" not in out.columns:
        out["ministere_structure_pilote"] = _col_series(out, ["Ministère / Structure Responsable"], "NON_RENSEIGNE").fillna("NON_RENSEIGNE")
    if "projet_associe" not in out.columns:
        out["projet_associe"] = _col_series(out, ["Projet / Initiative Stratégique Associé(e)"], "NON_RENSEIGNE").fillna("NON_RENSEIGNE")
    if "action_planification_ref" not in out.columns:
        out["action_planification_ref"] = _col_series(out, ["Action de Planification Préconisée"], "À définir").fillna("À définir")

    out["score_priorisation"] = pd.to_numeric(_col_series(out, ["score_priorisation", "score_priorite"], 0.0), errors="coerce").fillna(0.0)
    out["taux_negativite_ajuste"] = pd.to_numeric(_col_series(out, ["taux_negativite_ajuste", "taux_negativite"], 0.0), errors="coerce").fillna(0.0)
    out["nb_comm_analyses"] = pd.to_numeric(_col_series(out, ["nb_comm_analyses"], 0), errors="coerce").fillna(0).astype(int)

    if "pertinent_decision" not in out.columns:
        out["pertinent_decision"] = out["nb_comm_analyses"] >= 3
    if "est_dans_top25" not in out.columns:
        out["est_dans_top25"] = False

    out["sentiment_dominant"] = _compute_sentiment_dominant(out)
    out = _ensure_veille_columns(out)
    out["label_ea"] = (
        out["ea_code"].astype(str).str.strip()
        + " — "
        + out["ea_intitule"].astype(str).str.strip().str.slice(0, 58)
    )
    return out


@st.cache_data(ttl=300, show_spinner="Chargement des données PND...")
def load_all_datasets() -> dict:
    df_posts, src_posts = _read_table_or_file(
        "posts_ea_classified",
        ["posts_ea_classified.parquet", "posts_ea_classified.csv"],
    )
    df_candidats, src_cand = _read_table_or_file(
        "candidats_ea_complets_referentiel",
        [
            "candidats_ea_complets_referentiel.parquet",
            "candidats_ea_complets_referentiel.csv",
            "priorisation_ea_entropie_topsis.parquet",
            "priorisation_ea_entropie_topsis.csv",
        ],
    )
    df_top25, src_top = _read_table_or_file(
        "planification_top25_referentiel",
        [
            "planification_top25_referentiel.parquet",
            "planification_top25_referentiel.csv",
            "fiches_interpretation_top25_detail.csv",
            "priorisation_pnd_top25.parquet",
            "priorisation_pnd_top25.csv",
        ],
    )
    df_tend, src_tend = _read_table_or_file(
        "tendances_top25_mensuel",
        ["tendances_top25_mensuel.parquet", "tendance_top25_mensuel.csv"],
    )

    if not df_candidats.empty:
        df_candidats = _normalize_ea_df(df_candidats)
    if not df_top25.empty:
        df_top25 = _normalize_ea_df(df_top25)
    elif not df_candidats.empty:
        mask = df_candidats["est_dans_top25"].fillna(False).astype(bool)
        df_top25 = df_candidats[mask].copy() if mask.any() else df_candidats.sort_values("score_priorisation", ascending=False).head(25).copy()
        if "rang" not in df_top25.columns:
            df_top25.insert(0, "rang", np.arange(1, len(df_top25) + 1))
        src_top = f"Extrait de {src_cand}"

    return {
        "posts": df_posts,
        "candidats": df_candidats,
        "top25": df_top25,
        "tendances": df_tend,
        "sources": {
            "posts": src_posts,
            "candidats": src_cand,
            "top25": src_top,
            "tendances": src_tend,
        },
    }
