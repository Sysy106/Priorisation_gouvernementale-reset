from pathlib import Path
import pandas as pd

from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
EXPORTS_DIR = PROJECT_ROOT / "exports_pnd"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

# Chargement des candidats complets (avec scores)
cand_path = PROCESSED_DIR / "candidats_ea_complets_referentiel.csv"
if not cand_path.exists():
    cand_path = EXPORTS_DIR / "candidats_ea_complets_referentiel.csv"
df_cand = pd.read_csv(cand_path)

# Chargement de l'évaluation experte de Tinto
eval_candidates = [
    EXPORTS_DIR / "09_evaluation_experte_priorisation.xlsx",
    PROCESSED_DIR / "09_evaluation_experte_priorisation.xlsx",
    EXPORTS_DIR / "09_evaluation_experte_priorisation.csv",
    PROCESSED_DIR / "09_evaluation_experte_priorisation.csv",
]
eval_path = next((p for p in eval_candidates if p.exists()), None)
if eval_path is None:
    raise FileNotFoundError("Fichier 09_evaluation_experte_priorisation introuvable.")

df_eval = pd.read_excel(eval_path) if eval_path.suffix == ".xlsx" else pd.read_csv(eval_path)

col_code = next(c for c in df_eval.columns if "ea_code" in c.lower())
col_verif = next(c for c in df_eval.columns if any(k in c.lower() for k in ("oui", "verif", "valid")))

df_ev = df_eval[[col_code, col_verif]].copy()
df_ev.columns = ["ea_code", "validation_tinto"]
df_ev["ea_code"] = df_ev["ea_code"].astype(str).str.strip().str.upper()
df_ev["validation_tinto"] = df_ev["validation_tinto"].astype(str).str.strip().str.upper()
df_ev = df_ev.drop_duplicates(subset=["ea_code"])

df_cand["ea_code_norm"] = df_cand["ea_code"].astype(str).str.strip().str.upper()
df_m = df_cand.merge(df_ev.rename(columns={"ea_code": "ea_code_norm"}), on="ea_code_norm", how="inner")
df_m["est_oui"] = df_m["validation_tinto"] == "OUI"
df_m["score_priorisation"] = pd.to_numeric(df_m["score_priorisation"], errors="coerce").fillna(0.0)

# 1. Taux d'accord par tranche de score
df_m["tranche_score"] = pd.cut(
    df_m["score_priorisation"],
    bins=[-0.01, 0.25, 0.50, 0.75, 1.01],
    labels=["[0.00 - 0.25]", "]0.25 - 0.50]", "]0.50 - 0.75]", "]0.75 - 1.00]"],
)
synthese = (
    df_m.groupby("tranche_score", observed=False)
    .agg(nb_ea=("ea_code", "count"), nb_oui=("est_oui", "sum"), taux_accord=("est_oui", "mean"))
    .reset_index()
)
synthese["taux_accord_%"] = (synthese["taux_accord"] * 100).round(1)

print("\n=== Taux de validation Tinto par tranche de score ===")
print(synthese.to_string(index=False))

# 2. Désaccords critiques (pour la discussion du mémoire)
faux_positifs = df_m[(df_m["score_priorisation"] >= 0.50) & (~df_m["est_oui"])]
faux_negatifs = df_m[(df_m["score_priorisation"] < 0.25) & (df_m["est_oui"])]

print(f"\nDésaccords Score >= 0.50 mais NON : {len(faux_positifs)}")
print(f"Désaccords Score < 0.25 mais OUI  : {len(faux_negatifs)}")

# Export de l'audit
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
synthese.to_csv(EXPORTS_DIR / "audit_tinto_par_tranche.csv", index=False, encoding="utf-8-sig")
pd.concat([faux_positifs, faux_negatifs]).to_csv(
    EXPORTS_DIR / "audit_tinto_desaccords.csv", index=False, encoding="utf-8-sig"
)
print(f"\nExports écrits dans : {EXPORTS_DIR}")