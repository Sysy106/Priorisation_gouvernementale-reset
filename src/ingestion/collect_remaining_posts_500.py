import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

import boto3
from apify_client import ApifyClient
from dotenv import load_dotenv

load_dotenv()

APIFY_TOKEN = os.getenv("APIFY_API_TOKEN", "apify_api_jnGDH9v6IigThM3g4lZmlwVarmAadG2jbrjL")
APIFY_POSTS_ACTOR = os.getenv("APIFY_POSTS_ACTOR", "apify/facebook-posts-scraper")

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "silviane_admin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "Minio2026!")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "pnd-raw-facebook")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

DATE_FROM = "2026-01-01"
DATE_TO = "2026-12-15"

MAX_POSTS_PER_PAGE = 500
BATCH_SIZE_PAGES = 3
PAGES_FILE = os.path.join("data", "referentiel", "pages_facebook_restantes.txt")


def get_dataset_id(run_obj: Any) -> str:
    if hasattr(run_obj, "default_dataset_id") and run_obj.default_dataset_id:
        return run_obj.default_dataset_id
    if isinstance(run_obj, dict):
        return run_obj.get("defaultDatasetId", "")
    raise ValueError(f"Impossible de récupérer default_dataset_id depuis {type(run_obj)}")


def load_facebook_pages(path: str = PAGES_FILE) -> List[str]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Fichier introuvable : {path}")
    with open(path, "r", encoding="utf-8-sig") as f:
        pages = []
        for line in f:
            clean = line.lstrip("\ufeff").strip()
            if clean and not clean.startswith("#") and clean.startswith(("http://", "https://")):
                pages.append(clean)
    if not pages:
        raise ValueError("Aucune URL de page Facebook valide trouvée.")
    return pages


def get_minio_client():
    return boto3.client(
        "s3",
        endpoint_url=MINIO_ENDPOINT,
        aws_access_key_id=MINIO_ACCESS_KEY,
        aws_secret_access_key=MINIO_SECRET_KEY,
        use_ssl=MINIO_SECURE,
    )


def upload_json_to_minio(s3_client, data: List[Dict[str, Any]], key: str) -> None:
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    s3_client.put_object(
        Bucket=MINIO_BUCKET,
        Key=key,
        Body=payload,
        ContentType="application/json; charset=utf-8",
    )
    print(f"[MinIO] Enregistré : s3://{MINIO_BUCKET}/{key} ({len(data)} éléments)")


def is_within_date_range(item: Dict[str, Any]) -> bool:
    ts = item.get("time") or item.get("timestamp") or item.get("date") or item.get("createdAt")
    if not ts:
        return True
    try:
        if isinstance(ts, (int, float)):
            dt = datetime.fromtimestamp(ts / 1000 if ts > 1e11 else ts, tz=timezone.utc)
        else:
            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        date_str = dt.date().isoformat()
        return DATE_FROM <= date_str <= DATE_TO
    except Exception:
        return True


def extract_post_id_or_url(post: Dict[str, Any]) -> str:
    for key in ("postId", "id", "url", "postUrl", "facebookUrl", "link"):
        val = post.get(key)
        if val:
            return str(val).strip()
    return json.dumps(post, sort_keys=True, ensure_ascii=False)


def fetch_dataset_paged(client: ApifyClient, dataset_id: str, page_size: int = 1000) -> List[Dict[str, Any]]:
    all_items: List[Dict[str, Any]] = []
    offset = 0
    while True:
        page = client.dataset(dataset_id).list_items(limit=page_size, offset=offset)
        items = list(getattr(page, "items", None) or [])
        if not items:
            break
        all_items.extend(items)
        print(f"[Dataset {dataset_id}] offset={offset} -> +{len(items)} (cumul lot={len(all_items)})")
        if len(items) < page_size:
            break
        offset += page_size
    return all_items


def load_existing_consolidated(s3_client) -> List[Dict[str, Any]]:
    prefix = f"posts/{DATE_FROM}_{DATE_TO}/"
    resp = s3_client.list_objects_v2(Bucket=MINIO_BUCKET, Prefix=prefix)
    keys = [
        obj["Key"]
        for obj in resp.get("Contents", [])
        if obj["Key"].endswith("posts_consolidated_all.json") and obj.get("Size", 0) > 10
    ]
    if not keys:
        return []
    keys.sort()
    latest_key = keys[-1]
    print(f"[MinIO] Base existante chargée : s3://{MINIO_BUCKET}/{latest_key}")
    body = s3_client.get_object(Bucket=MINIO_BUCKET, Key=latest_key)["Body"].read().decode("utf-8")
    data = json.loads(body)
    return data if isinstance(data, list) else []


def collect_remaining_and_merge() -> None:
    pages = load_facebook_pages()
    client = ApifyClient(APIFY_TOKEN)
    s3 = get_minio_client()

    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    existing_posts = load_existing_consolidated(s3)
    merged_posts: List[Dict[str, Any]] = []
    seen_keys = set()

    for p in existing_posts:
        uid = extract_post_id_or_url(p)
        if uid not in seen_keys:
            seen_keys.add(uid)
            merged_posts.append(p)

    print(
        f"[Démarrage] {len(existing_posts)} posts existants | {len(pages)} pages restantes | "
        f"{MAX_POSTS_PER_PAGE} max/page (potentiel additionnel : {len(pages) * MAX_POSTS_PER_PAGE})"
    )

    for idx in range(0, len(pages), BATCH_SIZE_PAGES):
        batch = pages[idx : idx + BATCH_SIZE_PAGES]
        batch_num = (idx // BATCH_SIZE_PAGES) + 1
        batch_limit = len(batch) * MAX_POSTS_PER_PAGE

        print(f"\n--- Lot {batch_num} ({len(batch)} pages, resultsLimit={batch_limit}) ---")
        try:
            posts_run = client.actor(APIFY_POSTS_ACTOR).call(
                run_input={
                    "startUrls": [{"url": u} for u in batch],
                    "resultsLimit": batch_limit,
                    "onlyPostsNewerThan": DATE_FROM,
                }
            )
            dataset_id = get_dataset_id(posts_run)
            raw_items = fetch_dataset_paged(client, dataset_id, page_size=1000)
            filtered = [p for p in raw_items if is_within_date_range(p)]

            upload_json_to_minio(
                s3,
                filtered,
                f"posts/{DATE_FROM}_{DATE_TO}/{run_stamp}/remaining_batch_{batch_num:03d}.json",
            )

            added = 0
            for p in filtered:
                uid = extract_post_id_or_url(p)
                if uid not in seen_keys:
                    seen_keys.add(uid)
                    merged_posts.append(p)
                    added += 1

            print(f"[Lot {batch_num}] +{added} nouveaux posts uniques | Total consolidé : {len(merged_posts)}")
        except Exception as exc:
            print(f"[Lot {batch_num}] Avertissement / erreur : {exc}")

    final_key = f"posts/{DATE_FROM}_{DATE_TO}/{run_stamp}/posts_consolidated_all.json"
    upload_json_to_minio(s3, merged_posts, final_key)
    print(f"\n[Terminé] Total final dans MinIO : {len(merged_posts)} posts uniques.")


if __name__ == "__main__":
    collect_remaining_and_merge()
