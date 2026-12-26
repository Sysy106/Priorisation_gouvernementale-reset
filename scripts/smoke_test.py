from __future__ import annotations

import argparse
import json
import py_compile
import sys
from pathlib import Path
from typing import Any


def load_json(path: Path, label: str) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"{label} introuvable : {path}")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{label} doit contenir un objet JSON : {path}")
    return data


def get_int(data: dict[str, Any], *keys: str, default: int | None = None) -> int | None:
    cur: Any = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    if cur is None:
        return default
    return int(cur)


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-test de cohérence du pipeline PND.")
    parser.add_argument("--root", default=".", help="Racine du dépôt.")
    parser.add_argument("--manifest", default="data/manifests/active_run.json", help="Chemin du manifeste actif.")
    parser.add_argument("--summary", default="data/reports/raw_volumes_summary.json", help="Chemin du résumé des volumes.")
    parser.add_argument("--app", default="dashboard/app.py", help="Script Streamlit à compiler.")
    parser.add_argument("--strict-artifacts", action="store_true", help="Échoue si un artefact référencé est absent.")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    manifest_path = (root / args.manifest).resolve()
    summary_path = (root / args.summary).resolve()
    app_path = (root / args.app).resolve()

    errors: list[str] = []
    warnings: list[str] = []
    manifest: dict[str, Any] = {}

    try:
        manifest = load_json(manifest_path, "Manifeste actif")
        run_id = str(manifest.get("run_id") or "").strip()
        if not run_id:
            errors.append("Champ 'run_id' manquant ou vide dans active_run.json.")

        m_posts = get_int(manifest, "minio", "total_posts_raw")
        m_decl = get_int(manifest, "minio", "total_comments_declared")
        m_dl = get_int(manifest, "minio", "total_comments_downloaded")

        for name, val in (
            ("minio.total_posts_raw", m_posts),
            ("minio.total_comments_declared", m_decl),
            ("minio.total_comments_downloaded", m_dl),
        ):
            if val is None or val < 0:
                errors.append(f"Borne invalide pour {name} : {val!r}")

        if m_posts is not None and m_posts == 0:
            warnings.append("minio.total_posts_raw vaut 0.")
        if m_decl is not None and m_dl is not None and m_dl > m_decl:
            errors.append(f"Incohérence manifeste : téléchargés ({m_dl}) > déclarés ({m_decl}).")

        artifacts = manifest.get("artifacts") if isinstance(manifest.get("artifacts"), dict) else {}
        for key, rel in artifacts.items():
            if isinstance(rel, str) and rel.strip() and not rel.startswith("priorisation_"):
                art_path = (root / rel).resolve()
                if not art_path.exists():
                    msg = f"Artefact manquant ({key}) : {rel}"
                    if args.strict_artifacts:
                        errors.append(msg)
                    else:
                        warnings.append(msg)
    except Exception as exc:
        errors.append(str(exc))

    try:
        summary = load_json(summary_path, "Résumé des volumes")
        s_posts = get_int(summary, "total_posts_raw")
        s_decl = get_int(summary, "total_comments_declared")
        s_dl = get_int(summary, "total_comments_downloaded")

        for name, val in (
            ("total_posts_raw", s_posts),
            ("total_comments_declared", s_decl),
            ("total_comments_downloaded", s_dl),
        ):
            if val is None or val < 0:
                errors.append(f"Borne invalide dans raw_volumes_summary.json pour {name} : {val!r}")

        if s_decl is not None and s_dl is not None and s_dl > s_decl:
            errors.append(f"Incohérence summary : téléchargés ({s_dl}) > déclarés ({s_decl}).")

        if manifest:
            for field, m_val, s_val in (
                ("total_posts_raw", get_int(manifest, "minio", "total_posts_raw"), s_posts),
                ("total_comments_declared", get_int(manifest, "minio", "total_comments_declared"), s_decl),
                ("total_comments_downloaded", get_int(manifest, "minio", "total_comments_downloaded"), s_dl),
            ):
                if m_val is not None and s_val is not None and m_val != s_val:
                    errors.append(f"Désalignement {field} : manifest={m_val} vs summary={s_val}.")
    except Exception as exc:
        errors.append(str(exc))

    if app_path.exists():
        try:
            py_compile.compile(str(app_path), doraise=True)
            print(f"[OK] py_compile : {args.app}")
        except py_compile.PyCompileError as exc:
            errors.append(f"Erreur syntaxe {args.app} : {exc}")
    else:
        warnings.append(f"Fichier dashboard absent : {args.app}")

    parquet_rel = None
    if isinstance(manifest.get("artifacts"), dict):
        parquet_rel = manifest["artifacts"].get("comments_clean_parquet")
    if isinstance(parquet_rel, str) and parquet_rel.strip():
        pq_path = (root / parquet_rel).resolve()
        if pq_path.exists():
            try:
                import pandas as pd  # type: ignore

                usable = len(pd.read_parquet(pq_path))
                dl = get_int(manifest, "minio", "total_comments_downloaded")
                print(f"[INFO] Commentaires exploitables : {usable}")
                if usable < 0:
                    errors.append("Nombre de commentaires exploitables négatif.")
                if dl is not None and dl > 0 and usable > dl:
                    warnings.append(f"Exploitables ({usable}) > téléchargés manifeste ({dl}).")
            except Exception as exc:
                warnings.append(f"Lecture Parquet ignorée ({parquet_rel}) : {exc}")

    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}", file=sys.stderr)

    if errors:
        print(f"[FAIL] smoke_test : {len(errors)} erreur(s).")
        return 1

    print("[PASS] smoke_test : OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())