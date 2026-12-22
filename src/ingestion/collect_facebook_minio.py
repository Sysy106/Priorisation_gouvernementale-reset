import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

import boto3
from apify_client import ApifyClient
from dotenv import load_dotenv

load_dotenv()

APIFY_TOKEN = os.getenv("APIFY_API_TOKEN", "apify_api_jnGDH9v6IigThM3g4lZmlwVarmAadG2jbrjL")
APIFY_POSTS_ACTOR = os.getenv("APIFY_POSTS_ACTOR", "scrapesmith/facebook-posts-scraper")
APIFY_COMMENTS_ACTOR = os.getenv("APIFY_COMMENTS_ACTOR", "scrapesmith/facebook-comments-scraper")

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "silviane_admin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "Minio2026!")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "pnd-raw-facebook")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

# Plage temporelle stricte du 1er janvier 2026 au 15 décembre 2026 (sans filtre horaire)
DATE_FROM = "2026-01-01"
DATE_TO = "2026-12-15"

# Volumes & découpage par lots
MAX_POSTS_PER_PAGE = 300
MAX_COMMENTS_PER_POST = 100
BATCH_SIZE_POST_URLS = 50

PAGES_FILE = os.path.join("data", "referentiel", "pages_facebook.txt")


def get_dataset_id(run_obj: Any) -> str:
    if hasattr(run_obj, "default_dataset_id") and run_obj.default_dataset_id:
        return run_obj.default_dataset_id
    if isinstance(run_obj, dict):
        return run_obj.get("defaultDatasetId", "")
    raise ValueError(f"Impossible de récupérer default_dataset_id depuis {type(run_obj)}")


def load_facebook_pages(path: str = PAGES_FILE) -> List[str]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Fichier introuvable : {path}")
    with open(path, "r", encoding="utf-8") as f:
        pages = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
    if not pages:
        raise ValueError("Aucune URL de page Facebook trouvée dans pages_facebook.txt")
    return pages


def get_minio_client():
    return boto3.client(
        "s3",
        endpoint_url=MINIO_ENDPOINT,
        aws_access_key_id=MINIO_ACCESS_KEY,
        aws_secret_access_key=MINIO_SECRET_KEY,
        use_ssl=MINIO_SECURE,
    )


def ensure_bucket_exists(s3_client, bucket_name: str) -> None:
    existing = [b["Name"] for b in s3_client.list_buckets().get("Buckets", [])]
    if bucket_name not in existing:
        s3_client.create_bucket(Bucket=bucket_name)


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


def extract_url(item: Dict[str, Any]) -> str:
    for key in ("url", "postUrl", "facebookUrl", "link"):
        val = item.get(key)
        if isinstance(val, str) and val.startswith("http"):
            return val
    return ""


def extract_comments_count(post: Dict[str, Any]) -> int:
    for key in ("commentsCount", "comments", "totalComments"):
        val = post.get(key)
        if isinstance(val, dict):
            val = val.get("count", 0)
        if isinstance(val, (int, float)):
            return int(val)
    return 0


def collect_posts_and_comments(page_urls: List[str]) -> None:
    client = ApifyClient(APIFY_TOKEN)
    s3 = get_minio_client()
    ensure_bucket_exists(s3, MINIO_BUCKET)

    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    # 1. Posts
    print(f"[Apify] Acteur posts : {APIFY_POSTS_ACTOR} sur {len(page_urls)} pages ({DATE_FROM} -> {DATE_TO})...")
    posts_run = client.actor(APIFY_POSTS_ACTOR).call(
        run_input={
            "startUrls": [{"url": u} for u in page_urls],
            "resultsLimit": MAX_POSTS_PER_PAGE,
            "onlyPostsNewerThan": DATE_FROM,
        }
    )
    posts_dataset_id = get_dataset_id(posts_run)
    raw_posts = list(client.dataset(posts_dataset_id).iterate_items())
    posts = [p for p in raw_posts if is_within_date_range(p)]
    upload_json_to_minio(s3, posts, f"posts/{DATE_FROM}_{DATE_TO}/{run_stamp}/posts_raw.json")

    # 2. Extraction des URLs de posts ayant au moins 1 commentaire
    post_urls, seen = [], set()
    for p in posts:
        url = extract_url(p)
        c_count = extract_comments_count(p)
        if url and c_count >= 1 and url not in seen:
            seen.add(url)
            post_urls.append(url)

    print(f"[Pipeline] {len(post_urls)} URLs de posts sélectionnées pour les commentaires.")

    # 3. Commentaires par lots
    all_comments: List[Dict[str, Any]] = []
    for idx in range(0, len(post_urls), BATCH_SIZE_POST_URLS):
        batch = post_urls[idx : idx + BATCH_SIZE_POST_URLS]
        batch_num = (idx // BATCH_SIZE_POST_URLS) + 1
        print(f"[Apify] Acteur commentaires : {APIFY_COMMENTS_ACTOR} | Lot {batch_num} ({len(batch)} posts)...")

        comments_run = client.actor(APIFY_COMMENTS_ACTOR).call(
            run_input={
                "postUrls": batch,
                "resultsLimit": MAX_COMMENTS_PER_POST,
            }
        )
        comments_dataset_id = get_dataset_id(comments_run)
        batch_comments = list(client.dataset(comments_dataset_id).iterate_items())
        all_comments.extend(batch_comments)
        upload_json_to_minio(
            s3,
            batch_comments,
            f"comments/{DATE_FROM}_{DATE_TO}/{run_stamp}/comments_batch_{batch_num:03d}.json",
        )

    upload_json_to_minio(s3, all_comments, f"comments/{DATE_FROM}_{DATE_TO}/{run_stamp}/comments_all_raw.json")
    print(f"[Terminé] {len(posts)} posts et {len(all_comments)} commentaires déposés sur MinIO.")


if __name__ == "__main__":
    pages = load_facebook_pages()
    print(f"Nombre de pages chargées : {len(pages)}")
    collect_posts_and_comments(pages)
