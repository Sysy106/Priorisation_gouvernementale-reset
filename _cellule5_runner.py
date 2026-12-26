import gc, hashlib, json, os, re, time
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, roc_auc_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_validate
from sqlalchemy import create_engine, text

CWD = Path.cwd().resolve()
PROJECT_ROOT = CWD.parent if CWD.name.lower() in {"notebooks", "notebook", "scripts"} else CWD
load_dotenv(PROJECT_ROOT / ".env", override=True)

DATA_DIR = PROJECT_ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = DATA_DIR / "reports"
CACHE_EA_DIR = PROJECT_ROOT / "models" / "_cache_ea"
for d in (PROCESSED_DIR, REPORTS_DIR, CACHE_EA_DIR):
    d.mkdir(parents=True, exist_ok=True)

MODELS_CLS = {
    "e5": "intfloat/multilingual-e5-large",
    "bge": "BAAI/bge-m3",
    "paraphrase": "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
}
SEUIL_PERT_EMB = 0.45
FILTRE_CFG = {
    "version": "v3_lingua_exploitabilite",
    "lang_cible": "FRENCH",
    "min_chars_post": 15,
    "min_words_post": 3,
    "min_chars_comment": 6,
    "min_words_comment": 2,
    "lingua_min_rel_dist": 0.15,
}
FILTRE_SIG = hashlib.sha256(json.dumps(FILTRE_CFG, sort_keys=True).encode()).hexdigest()[:10]

USE_CUDA = torch.cuda.is_available()
DEVICE = "cuda" if USE_CUDA else "cpu"
VRAM_GO = torch.cuda.get_device_properties(0).total_memory / (1024**3) if USE_CUDA else 0.0
AMP_DTYPE = torch.bfloat16 if (USE_CUDA and torch.cuda.is_bf16_supported()) else (torch.float16 if USE_CUDA else torch.float32)
BATCH_EMB = 64 if (USE_CUDA and VRAM_GO >= 12) else (32 if USE_CUDA else 16)

def liberer_memoire(model=None):
    if model is not None:
        del model
    gc.collect()
    if USE_CUDA:
        torch.cuda.empty_cache()

def evaluer_modele_separe(nom_modele, X, y_true, n_splits=5, random_state=42):
    classes = np.unique(y_true)
    assert len(classes) >= 2, f"[{nom_modele}] Au moins 2 classes requises."
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    clf = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=random_state)
    cv_res = cross_validate(clf, X, y_true, cv=cv, scoring={"f1_macro": "f1_macro", "accuracy": "accuracy"})
    y_pred_oof = cross_val_predict(clf, X, y_true, cv=cv, method="predict")
    if len(classes) == 2:
        y_proba_oof = cross_val_predict(clf, X, y_true, cv=cv, method="predict_proba")[:, 1]
        f1_val = float(f1_score(y_true, y_pred_oof, average="binary", zero_division=0))
        auc_roc = float(roc_auc_score(y_true, y_proba_oof))
    else:
        y_proba_oof = cross_val_predict(clf, X, y_true, cv=cv, method="predict_proba")
        f1_val = float(f1_score(y_true, y_pred_oof, average="weighted", zero_division=0))
        auc_roc = float(roc_auc_score(y_true, y_proba_oof, multi_class="ovr", average="macro"))
    f1_macro = float(np.mean(cv_res["test_f1_macro"]))
    acc = float(accuracy_score(y_true, y_pred_oof))
    cm = confusion_matrix(y_true, y_pred_oof, labels=classes)
    print(f"\n--- {nom_modele} --- F1={f1_val:.4f} | F1_macro={f1_macro:.4f} | Acc={acc:.4f} | AUC={auc_roc:.4f}\n{cm}")
    return {
        "modele": nom_modele,
        "f1": round(f1_val, 4),
        "f1_macro": round(f1_macro, 4),
        "accuracy": round(acc, 4),
        "auc_roc": round(auc_roc, 4),
        "confusion_matrix": cm.tolist(),
    }

engine = create_engine(
    f"postgresql+psycopg2://{os.getenv('POSTGRES_USER','postgres')}:{os.getenv('POSTGRES_PASSWORD','1258')}@{os.getenv('POSTGRES_HOST','localhost')}:{os.getenv('POSTGRES_PORT','5432')}/{os.getenv('POSTGRES_DB','priorisation_pnd')}",
    pool_pre_ping=True,
)
df_posts_cls = pd.read_sql(
    text("SELECT * FROM posts_fr_clean WHERE COALESCE(is_exploitable, TRUE) = TRUE ORDER BY raw_index ASC;"),
    engine,
)
assert len(df_posts_cls) > 0, "Aucun post exploitable dans posts_fr_clean."

candidats_xlsx = [
    CWD / "Referentiel_Gestion_Projets_PND_2026_2030 (2).xlsx",
    PROJECT_ROOT / "Referentiel_Gestion_Projets_PND_2026_2030 (2).xlsx",
    DATA_DIR / "Referentiel_Gestion_Projets_PND_2026_2030 (2).xlsx",
    DATA_DIR / "raw" / "Referentiel_Gestion_Projets_PND_2026_2030 (2).xlsx",
]
for base in (CWD, PROJECT_ROOT, DATA_DIR):
    if base.exists():
        candidats_xlsx.extend(sorted(base.glob("Referentiel_Gestion_Projets_PND*.xlsx")))
ref_path_ea = next((p for p in candidats_xlsx if p.exists()), None)
assert ref_path_ea is not None, "Referentiel Excel PND introuvable."

df_ea_ref = pd.read_excel(ref_path_ea, sheet_name="Référentiel Général 64 Projets", header=3).dropna(how="all").copy()
col_code = next((c for c in df_ea_ref.columns if "code" in str(c).lower() and "ea" in str(c).lower()), df_ea_ref.columns[0])
col_intit = next((c for c in df_ea_ref.columns if any(k in str(c).lower() for k in ("effet", "intitul", "projet"))), df_ea_ref.columns[1])
col_pilier = next((c for c in df_ea_ref.columns if "pilier" in str(c).lower()), None)
col_prog = next((c for c in df_ea_ref.columns if "programme" in str(c).lower()), None)

df_ea_ref = df_ea_ref.dropna(subset=[col_code]).copy()
df_ea_ref["ea_code"] = df_ea_ref[col_code].astype(str).str.strip()
df_ea_ref["ea_intitule"] = df_ea_ref[col_intit].fillna("").astype(str).str.strip()
df_ea_ref["pilier"] = df_ea_ref[col_pilier].fillna("NON_RENSEIGNE").astype(str).str.strip() if col_pilier else "NON_RENSEIGNE"
df_ea_ref["programme"] = df_ea_ref[col_prog].fillna("NON_RENSEIGNE").astype(str).str.strip() if col_prog else "NON_RENSEIGNE"
df_ea_ref["cluster_ea"] = df_ea_ref["ea_code"] + " - " + df_ea_ref["ea_intitule"].str.slice(0, 60)
df_ea_ref = df_ea_ref.drop_duplicates(subset=["ea_code"]).reset_index(drop=True)

STOP_FR = {"le","la","les","des","du","de","et","en","pour","dans","sur","est","sont","au","aux","avec","qui","que","par","une","un","plus","pas","ont","a","à","ce","ces","ou","se","sa","son","ses"}
def tokenize_kw(t):
    return {w for w in re.findall(r"[a-zàâäéèêëîïôöùûüç]{3,}", (t or "").lower()) if w not in STOP_FR}

post_texts = df_posts_cls["clean_text"].fillna("").astype(str).tolist()
ea_texts = (df_ea_ref["ea_code"] + " : " + df_ea_ref["ea_intitule"]).tolist()
ea_kw_sets = [tokenize_kw(t) for t in ea_texts]
post_kw_sets = [tokenize_kw(t) for t in post_texts]

def load_st(model_name, max_len=256):
    try:
        m = SentenceTransformer(model_name, device=DEVICE, local_files_only=True)
    except Exception:
        m = SentenceTransformer(model_name, device=DEVICE)
    m.max_seq_length = max_len
    return m

outputs_cls = {}
for cle, model_name in MODELS_CLS.items():
    t0 = time.perf_counter()
    cache_file = CACHE_EA_DIR / f"{cle}_{FILTRE_SIG}_scores.npz"
    if cache_file.exists():
        d = np.load(cache_file)
        if int(d["n_posts"]) == len(post_texts):
            outputs_cls[cle] = (d["emb_p"], d["best_idx"], d["best_sim"], d["kw_scores"])
            print(f"[CACHE] {cle} ({model_name})")
            continue
    st_m = load_st(model_name)
    is_e5 = (cle == "e5")
    p_in = [f"passage: {t}" for t in post_texts] if is_e5 else post_texts
    e_in = [f"query: {t}" for t in ea_texts] if is_e5 else ea_texts
    with torch.autocast(device_type="cuda", dtype=AMP_DTYPE, enabled=USE_CUDA):
        emb_p = st_m.encode(p_in, batch_size=BATCH_EMB, show_progress_bar=False, normalize_embeddings=True).astype(np.float32)
        emb_e = st_m.encode(e_in, batch_size=BATCH_EMB, show_progress_bar=False, normalize_embeddings=True).astype(np.float32)
    sim_mat = cosine_similarity(emb_p, emb_e)
    best_idx = np.argmax(sim_mat, axis=1)
    best_sim = sim_mat[np.arange(len(post_texts)), best_idx].astype(np.float32)
    kw_scores = np.array([len(post_kw_sets[i] & ea_kw_sets[best_idx[i]]) / max(len(ea_kw_sets[best_idx[i]]), 1) for i in range(len(post_texts))], dtype=np.float32)
    np.savez_compressed(cache_file, n_posts=len(post_texts), emb_p=emb_p, best_idx=best_idx, best_sim=best_sim, kw_scores=kw_scores)
    liberer_memoire(st_m)
    outputs_cls[cle] = (emb_p, best_idx, best_sim, kw_scores)
    print(f"[DONE] {cle} en {time.perf_counter()-t0:.1f}s")

eval_cls_rows = []
for cle, model_name in MODELS_CLS.items():
    emb_p, best_idx, best_sim, kw_scores = outputs_cls[cle]
    y_pert = (best_sim >= SEUIL_PERT_EMB).astype(int)
    res = evaluer_modele_separe(f"CLS::{cle} ({model_name})", emb_p, y_pert)
    res.update({"cle": cle, "nb_pertinents": int(y_pert.sum()), "sim_moyenne": round(float(best_sim.mean()), 4), "kw_moyenne": round(float(kw_scores.mean()), 4)})
    eval_cls_rows.append(res)

df_eval_cls = pd.DataFrame(eval_cls_rows).sort_values(by=["f1_macro", "auc_roc", "accuracy"], ascending=False).reset_index(drop=True)
best_cle = df_eval_cls.loc[0, "cle"]
best_lbl = df_eval_cls.loc[0, "modele"]
emb_best_p, idx_best_p, sim_best_p, kw_best_p = outputs_cls[best_cle]

df_posts_ea = df_posts_cls.copy()
df_posts_ea["ea_code"] = df_ea_ref["ea_code"].iloc[idx_best_p].values
df_posts_ea["ea_intitule"] = df_ea_ref["ea_intitule"].iloc[idx_best_p].values
df_posts_ea["pilier"] = df_ea_ref["pilier"].iloc[idx_best_p].values
df_posts_ea["programme"] = df_ea_ref["programme"].iloc[idx_best_p].values
df_posts_ea["cluster_ea"] = df_ea_ref["cluster_ea"].iloc[idx_best_p].values
df_posts_ea["modele_ea_retenu"] = best_lbl
df_posts_ea["sim_ea_max"] = np.round(sim_best_p, 4)
df_posts_ea["kw_match_ea"] = np.round(kw_best_p, 4)
df_posts_ea["est_pertinent"] = (df_posts_ea["sim_ea_max"] >= SEUIL_PERT_EMB).astype(int)

df_posts_ea.to_sql("posts_ea_classified", engine, if_exists="replace", index=False)
df_posts_ea.to_parquet(PROCESSED_DIR / "posts_ea_classified.parquet", index=False)
(REPORTS_DIR / "eval_classification_3modeles.json").write_text(json.dumps(eval_cls_rows, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"CELLULE 5 OK -> Retenu: {best_lbl} | Pertinents: {int(df_posts_ea['est_pertinent'].sum())}/{len(df_posts_ea)}")
