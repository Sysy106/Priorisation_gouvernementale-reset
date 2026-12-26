import json
import os
from pathlib import Path
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

st.set_page_config(
    page_title="2.4 — Priorisation PND Relance 2026-2030",
    layout="wide",
)

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
load_dotenv(ROOT / ".env")

st.markdown(
    """
    <style>
        .pnd-hero {
            background: linear-gradient(135deg, #0b2545 0%, #13315c 60%, #1d4ed8 100%);
            color: #ffffff;
            padding: 1.35rem 1.6rem;
            border-radius: 12px;
            border-left: 6px solid #60a5fa;
            margin-bottom: 1rem;
            box-shadow: 0 6px 18px rgba(11, 37, 69, 0.18);
        }
        .pnd-hero h1 {
            margin: 0;
            font-size: 1.55rem;
            line-height: 1.3;
            font-weight: 700;
            color: #ffffff;
        }
        .pnd-hero p {
            margin: 0.45rem 0 0 0;
            font-size: 0.92rem;
            color: #dbeafe;
        }
        div[data-testid="stMetric"] {
            background-color: #f8fafc;
            border: 1px solid #cbd5e1;
            border-top: 3px solid #0b2545;
            border-radius: 10px;
            padding: 0.65rem 0.85rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def format_millions_ref(total_raw):
    if total_raw is None:
        return "N/A"
    try:
        val = float(total_raw)
        if val != val or val <= 0:
            return "N/A"
        if val >= 1_000_000:
            return f"{val / 1_000_000:.2f}M"
        if val >= 1_000:
            return f"{val / 1_000:.2f}K"
        return f"{int(val):,}"
    except Exception:
        return "N/A"


def estimate_raw_totals(root_dir: Path):
    total_posts_raw = None
    total_comms_raw = None

    env_posts = os.getenv("PND_TOTAL_POSTS_RAW")
    env_comms = os.getenv("PND_TOTAL_COMMENTS_RAW")
    if env_posts:
        try:
            total_posts_raw = float(env_posts)
        except Exception:
            pass
    if env_comms:
        try:
            total_comms_raw = float(env_comms)
        except Exception:
            pass

    summary_path = root_dir / "data" / "reports" / "raw_volumes_summary.json"
    if summary_path.exists():
        try:
            meta = json.loads(summary_path.read_text(encoding="utf-8"))
            if total_posts_raw is None and meta.get("total_posts_raw"):
                total_posts_raw = float(meta["total_posts_raw"])
            if total_comms_raw is None and meta.get("total_comments_raw"):
                total_comms_raw = float(meta["total_comments_raw"])
        except Exception:
            pass

    raw_dir = root_dir / "data" / "raw"
    if raw_dir.exists() and (total_posts_raw is None or total_comms_raw is None):
        for f in raw_dir.rglob("*"):
            if not f.is_file():
                continue
            name = f.name.lower()
            try:
                if f.suffix.lower() == ".parquet":
                    n = len(pd.read_parquet(f, columns=[]))
                elif f.suffix.lower() == ".csv":
                    with f.open("r", encoding="utf-8", errors="ignore") as fh:
                        n = max(0, sum(1 for _ in fh) - 1)
                else:
                    continue
                if "comment" in name and total_comms_raw is None:
                    total_comms_raw = (total_comms_raw or 0) + n
                elif ("post" in name or "fb" in name or "facebook" in name) and total_posts_raw is None:
                    total_posts_raw = (total_posts_raw or 0) + n
            except Exception:
                continue
    return total_posts_raw, total_comms_raw


@st.cache_data(ttl=300, show_spinner=False)
def load_minio_raw_volumes():
    endpoint = (os.getenv("MINIO_ENDPOINT") or os.getenv("S3_ENDPOINT") or "http://127.0.0.1:9000").strip()
    access_key = (os.getenv("MINIO_ACCESS_KEY") or os.getenv("MINIO_ROOT_USER") or os.getenv("AWS_ACCESS_KEY_ID") or "").strip()
    secret_key = (os.getenv("MINIO_SECRET_KEY") or os.getenv("MINIO_ROOT_PASSWORD") or os.getenv("AWS_SECRET_ACCESS_KEY") or "").strip()
    bucket = (os.getenv("MINIO_BUCKET") or os.getenv("MINIO_RAW_BUCKET") or "pnd-raw-facebook").strip()
    secure = (os.getenv("MINIO_SECURE") or "false").strip().lower() == "true"
    if not (endpoint and access_key and secret_key and bucket):
        return None, None
    try:
        import io
        import boto3
        from botocore.config import Config

        url = endpoint if endpoint.startswith(("http://", "https://")) else f"{'https' if secure else 'http'}://{endpoint}"
        client = boto3.client(
            "s3",
            endpoint_url=url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(connect_timeout=2, read_timeout=4, retries={"max_attempts": 1}),
        )
        paginator = client.get_paginator("list_objects_v2")
        posts_max = 0
        comms_max = 0
        saw_any = False

        for page in paginator.paginate(Bucket=bucket):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                kl = key.lower()
                if int(obj.get("Size", 0)) == 0 or not kl.endswith((".json", ".jsonl", ".csv", ".parquet")):
                    continue
                body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
                saw_any = True
                count = 0
                if kl.endswith(".parquet"):
                    count = len(pd.read_parquet(io.BytesIO(body), columns=[]))
                elif kl.endswith(".csv"):
                    lines = body.decode("utf-8", errors="ignore").splitlines()
                    count = max(0, len(lines) - 1)
                elif kl.endswith(".jsonl"):
                    count = sum(1 for ln in body.decode("utf-8", errors="ignore").splitlines() if ln.strip())
                else:
                    data = json.loads(body.decode("utf-8", errors="ignore"))
                    if isinstance(data, list):
                        count = len(data)
                    elif isinstance(data, dict):
                        for k in ("items", "data", "posts", "comments", "results"):
                            if isinstance(data.get(k), list):
                                count = len(data[k])
                                break
                if any(t in kl for t in ("comm", "comment")):
                    comms_max = max(comms_max, count)
                else:
                    posts_max = max(posts_max, count)

        if not saw_any:
            return None, None
        return (float(posts_max) if posts_max > 0 else None), (float(comms_max) if comms_max > 0 else None)
    except Exception:
        return None, None


def load_raw_volumes_summary(root_dir: Path):
    summary_path = root_dir / "data" / "reports" / "raw_volumes_summary.json"
    if not summary_path.exists():
        return None, None
    try:
        meta = json.loads(summary_path.read_text(encoding="utf-8"))
        pv = meta.get("total_posts_raw")
        cv = meta.get("total_comments_raw")
        pv = float(pv) if pv not in (None, "") else None
        cv = float(cv) if cv not in (None, "") else None
        return pv, cv
    except Exception:
        return None, None


def get_engine():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        user = os.getenv("POSTGRES_USER") or os.getenv("PGUSER") or "postgres"
        pwd = os.getenv("POSTGRES_PASSWORD") or os.getenv("PGPASSWORD") or ""
        host = os.getenv("POSTGRES_HOST") or os.getenv("PGHOST") or "localhost"
        port = os.getenv("POSTGRES_PORT") or os.getenv("PGPORT") or "5432"
        db = os.getenv("POSTGRES_DB") or os.getenv("PGDATABASE") or "postgres"
        db_url = f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}"
    return create_engine(db_url)


def normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    if df.columns.duplicated().any():
        dedup = {}
        for col in dict.fromkeys(df.columns):
            sub = df.loc[:, df.columns == col]
            if sub.shape[1] == 1:
                dedup[col] = sub.iloc[:, 0]
            else:
                s = sub.iloc[:, 0]
                for k in range(1, sub.shape[1]):
                    s = s.combine_first(sub.iloc[:, k])
                dedup[col] = s
        df = pd.DataFrame(dedup)

    if "ae_code" not in df.columns and "ea_code" in df.columns:
        df["ae_code"] = df["ea_code"]
    if "ea_code" not in df.columns and "ae_code" in df.columns:
        df["ea_code"] = df["ae_code"]

    if "ae_intitule" not in df.columns and "ea_intitule" in df.columns:
        df["ae_intitule"] = df["ea_intitule"]
    if "ea_intitule" not in df.columns and "ae_intitule" in df.columns:
        df["ea_intitule"] = df["ae_intitule"]

    if "nb_comm_analyses" not in df.columns and "nb_commentaires_analyses" in df.columns:
        df["nb_comm_analyses"] = df["nb_commentaires_analyses"]
    if "nb_publications" not in df.columns and "nb_publications_pertinentes" in df.columns:
        df["nb_publications"] = df["nb_publications_pertinentes"]

    if "score_topsis" not in df.columns:
        for src in ("score_topsis_0_1", "score_priorisation", "score_saw_entropie_0_1"):
            if src in df.columns:
                df["score_topsis"] = df[src]
                break

    if "taux_couverture_comm" in df.columns:
        if "taux_couverture_comm_brut" not in df.columns:
            df["taux_couverture_comm_brut"] = pd.to_numeric(df["taux_couverture_comm"], errors="coerce")
        df["flag_couverture_gt_1"] = pd.to_numeric(df["taux_couverture_comm_brut"], errors="coerce") > 1.0
        df["taux_couverture_comm"] = pd.to_numeric(df["taux_couverture_comm"], errors="coerce").clip(0.0, 1.0)

    return df


@st.cache_data(show_spinner=False)
def load_table(table_name: str, parquet_name: str) -> pd.DataFrame:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            df = pd.read_sql(text(f'SELECT * FROM public."{table_name}"'), conn)
        return normalize_df(df)
    except Exception:
        pq = PROC / parquet_name
        if pq.exists():
            return normalize_df(pd.read_parquet(pq))
        return pd.DataFrame()


def extract_relevant_posts(posts_df: pd.DataFrame, candidats_df: pd.DataFrame) -> pd.DataFrame:
    if posts_df.empty:
        return pd.DataFrame()

    df = posts_df.copy()
    mask = pd.Series(True, index=df.index)

    for flag_col in ("est_pertinent", "is_relevant", "pertinent", "retenu_ae"):
        if flag_col in df.columns:
            col_vals = df[flag_col]
            if col_vals.dtype == bool:
                mask &= col_vals.fillna(False)
            else:
                mask &= col_vals.astype(str).str.strip().str.lower().isin({"1", "true", "oui", "yes", "pertinent"})
            break

    if "ae_code" in df.columns:
        codes = df["ae_code"].astype(str).str.strip()
        non_empty = codes.notna() & (codes != "") & (~codes.str.lower().isin({"none", "nan", "null", "non_pertinent"}))
        mask &= non_empty

        if not candidats_df.empty and "ae_code" in candidats_df.columns:
            cand_codes = set(candidats_df["ae_code"].dropna().astype(str).str.strip())
            if cand_codes:
                mask &= codes.isin(cand_codes)

    relevant = df[mask].copy()
    id_col = next((c for c in ("post_uid", "postId", "post_id", "id") if c in relevant.columns), None)
    if id_col:
        relevant = relevant.drop_duplicates(subset=[id_col])
    return relevant


def build_relevant_posts_index(relevant_posts: pd.DataFrame) -> dict[str, pd.DataFrame]:
    if relevant_posts.empty or "ae_code" not in relevant_posts.columns:
        return {}
    index = {}
    clean_codes = relevant_posts["ae_code"].astype(str).str.strip()
    for code, grp in relevant_posts.groupby(clean_codes):
        if code and code.lower() not in {"none", "nan", "null"}:
            index[code] = grp.copy()
    return index


candidats = load_table("priorisation_ea_entropie_topsis", "priorisation_ea_entropie_topsis.parquet")
top25 = load_table("priorisation_pnd_top25", "priorisation_pnd_top25.parquet")
posts = load_table("posts_ae_classified", "posts_ae_classified.parquet")
comms = load_table("comments_fr_clean", "comments_fr_clean.parquet")

if "rang" in top25.columns:
    top25 = top25.sort_values("rang", ascending=True)

relevant_posts = extract_relevant_posts(posts, candidats)
relevant_posts_index = build_relevant_posts_index(relevant_posts)

nb_cand = int(candidats["ae_code"].nunique()) if (not candidats.empty and "ae_code" in candidats.columns) else len(candidats)
denom_ae = 64

st.markdown(
    f"""
    <div class="pnd-hero">
        <h1>Analyse de sentiment pour la priorisation automatique des sujets d'int&eacute;r&ecirc;t gouvernemental &agrave; partir des r&eacute;seaux sociaux : Cas sur le Programme National de D&eacute;veloppement Relance 2026-2030</h1>
        <p>P&eacute;rim&egrave;tre actif : {nb_cand} candidats &rarr; Sentiments et Score TOPSIS &rarr; Top 25 EA PND (mod&egrave;les valid&eacute;s : paraphrase et cardiffnlp)</p>
    </div>
    """,
    unsafe_allow_html=True,
)

raw_posts_total, raw_comms_total = estimate_raw_totals(ROOT)
_sum_posts, _sum_comms = load_raw_volumes_summary(ROOT)
if _sum_posts:
    raw_posts_total = _sum_posts
if _sum_comms:
    raw_comms_total = _sum_comms
if not raw_posts_total or not raw_comms_total:
    _m_posts, _m_comms = load_minio_raw_volumes()
    raw_posts_total = raw_posts_total or _m_posts
    raw_comms_total = raw_comms_total or _m_comms

posts_ref_str = format_millions_ref(raw_posts_total)
comms_ref_str = format_millions_ref(raw_comms_total)

if not relevant_posts.empty:
    relevant_posts_count = len(relevant_posts)
elif not candidats.empty and "nb_publications" in candidats.columns:
    relevant_posts_count = int(pd.to_numeric(candidats["nb_publications"], errors="coerce").fillna(0).sum())
else:
    relevant_posts_count = None

posts_val = f"{relevant_posts_count:,} / {posts_ref_str}" if relevant_posts_count is not None else f"N/A / {posts_ref_str}"
comms_val = f"{len(comms):,} / {comms_ref_str}" if not comms.empty else f"N/A / {comms_ref_str}"

k1, k2, k3, k4 = st.columns(4)
k1.metric("Publications pertinentes", posts_val, help="Publications pertinentes rattachées aux AE / Total initial")
k2.metric("Commentaires exploitables", comms_val, help="Exploitables / Total declare Facebook (279,754 embarques ; 2,374 telecharges dans MinIO)")
k3.metric("EA candidats (TOPSIS)", f"{nb_cand} / {denom_ae}", help="Candidats retenus / 64 AE du referentiel")
k4.metric("Top PND retenus", f"{len(top25)}")

label_etape_1 = f"1. Candidats ({nb_cand})"
label_etape_2 = "2. Sentiments et Score TOPSIS"
label_etape_3 = "3. Top 25 EA PND"

etape = st.radio(
    "Parcours consecutif",
    [label_etape_1, label_etape_2, label_etape_3],
    horizontal=True,
)

if etape == label_etape_1:
    st.subheader(f"Etape 1 / 3 — Candidats retenus ({nb_cand})")
    candidats_view = candidats.copy()
    if relevant_posts_index and "ae_code" in candidats_view.columns:
        candidats_view["nb_publications_pertinentes_index"] = (
            candidats_view["ae_code"]
            .astype(str)
            .str.strip()
            .map(lambda code: len(relevant_posts_index.get(code, ())))
        )
    cols = [
        c for c in [
            "rang_candidat", "ae_code", "ae_intitule", "nb_publications",
            "nb_publications_pertinentes_index", "total_likes",
            "total_commentaires_bruts", "total_partages", "fiabilite",
        ]
        if c in candidats_view.columns
    ]
    st.dataframe(candidats_view[cols], use_container_width=True, hide_index=True)

elif etape == label_etape_2:
    st.subheader("Etape 2 / 3 — Sentiments & Score TOPSIS")
    cols = [
        c for c in [
            "ae_code", "ae_intitule", "modele_sentiment_retenu", "sentiment_dominant",
            "nb_comm_analyses", "nb_positifs", "nb_negatifs", "part_negative_comm",
            "taux_couverture_comm", "flag_couverture_gt_1", "score_topsis", "score_priorisation",
        ]
        if c in candidats.columns
    ]
    sort_col = "score_topsis" if "score_topsis" in cols else ("score_priorisation" if "score_priorisation" in cols else None)
    view = candidats.sort_values(sort_col, ascending=False) if sort_col else candidats
    st.dataframe(view[cols], use_container_width=True, hide_index=True)

else:
    st.subheader("Etape 3 / 3 — Top 25 PND")
    cols = [
        c for c in [
            "rang", "ae_code", "ae_intitule", "score_topsis", "score_priorisation",
            "sentiment_dominant", "nb_comm_analyses", "taux_couverture_comm", "fiabilite",
        ]
        if c in top25.columns
    ]
    st.dataframe(top25[cols], use_container_width=True, hide_index=True)

if not relevant_posts.empty and relevant_posts_index:
    with st.expander(f"Index des publications pertinentes ({len(relevant_posts):,})"):
        codes_disponibles = sorted(relevant_posts_index.keys())
        code_choisi = st.selectbox("Filtrer par code EA", options=codes_disponibles)
        df_code = relevant_posts_index[code_choisi]
        st.caption(f"{len(df_code)} publication(s) pertinente(s) indexée(s) pour {code_choisi}")
        st.dataframe(df_code, use_container_width=True, hide_index=True)