import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

import boto3
from apify_client import ApifyClient
from dotenv import load_dotenv

load_dotenv()

APIFY_TOKEN = os.getenv("APIFY_API_TOKEN", "apify_api_jnGDH9v6IigThM3g4lZmlwVarmAadG2jbrjL")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "silviane_admin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "Minio2026!")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "pnd-raw-facebook")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

DATE_FROM = "2026-01-01"
DATE_TO = "2026-12-15"
COMPLETED_RUN_ID = os.getenv("COMPLETED_RUN_ID", "eWk4oqhj0f7BANDBu")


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


def fetch_run_dataset_paged(client: ApifyClient, run_id: str, page_size: int = 1000) -> List[Dict[str, Any]]:
    run_info = client.run(run_id).get()
    dataset_id = getattr(run_info, "default_dataset_id", None) or (
        run_info.get("defaultDatasetId") if isinstance(run_info, dict) else None
    )
    if not dataset_id:
        raise ValueError(f"Impossible de trouver default_dataset_id pour le run {run_id}")

    all_items: List[Dict[str, Any]] = []
    offset = 0
    while True:
        page = client.dataset(dataset_id).list_items(limit=page_size, offset=offset)
        items = list(getattr(page, "items", None) or [])
        if not items:
            break
        all_items.extend(items)
        print(f"[Apify Dataset {dataset_id}] offset={offset} -> +{len(items)} éléments (total={len(all_items)})")
        if len(items) < page_size:
            break
        offset += page_size
    return all_items


def recover_and_consolidate() -> None:
    client = ApifyClient(APIFY_TOKEN)
    s3 = get_minio_client()
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    print(f"[Récupération] Run Apify : {COMPLETED_RUN_ID}")
    recovered_raw = fetch_run_dataset_paged(client, COMPLETED_RUN_ID, page_size=1000)
    recovered_filtered = [p for p in recovered_raw if is_within_date_range(p)]
    upload_json_to_minio(
        s3,
        recovered_filtered,
        f"posts/{DATE_FROM}_{DATE_TO}/{run_stamp}/posts_recovered_{COMPLETED_RUN_ID}.json",
    )

    prefix = f"posts/{DATE_FROM}_{DATE_TO}/"
    resp = s3.list_objects_v2(Bucket=MINIO_BUCKET, Prefix=prefix)
    post_keys = [
        obj["Key"]
        for obj in resp.get("Contents", [])
        if obj["Key"].endswith(".json") and "posts_consolidated_" not in obj["Key"]
    ]
    post_keys.sort()

    consolidated: List[Dict[str, Any]] = []
    seen = set()
    for key in post_keys:
        body = s3.get_object(Bucket=MINIO_BUCKET, Key=key)["Body"].read().decode("utf-8")
        items = json.loads(body)
        if not isinstance(items, list):
            continue
        for p in items:
            uid = extract_post_id_or_url(p)
            if uid not in seen:
                seen.add(uid)
                consolidated.append(p)

    consolidated_key = f"posts/{DATE_FROM}_{DATE_TO}/{run_stamp}/posts_consolidated_all.json"
    upload_json_to_minio(s3, consolidated, consolidated_key)
    print(f"\n[Résumé] {len(post_keys)} fichiers sources fusionnés -> {len(consolidated)} posts uniques dans MinIO.")


if __name__ == "__main__":
    recover_and_consolidate()
