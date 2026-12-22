import json, re, boto3
from datetime import datetime, timezone

def parse_likes(val):
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return int(val)
    s = str(val).strip().upper().replace("\u202f", "").replace("\xa0", "").replace(" ", "")
    mult = 1
    if s.endswith("K"):
        mult = 1000
        s = s[:-1]
    elif s.endswith("M"):
        mult = 1_000_000
        s = s[:-1]
    s = s.replace(",", ".")
    try:
        return int(round(float(s) * mult))
    except ValueError:
        digits = re.sub(r"\D", "", s)
        return int(digits) if digits else 0

s3 = boto3.client("s3", endpoint_url="http://localhost:9000", aws_access_key_id="silviane_admin", aws_secret_access_key="Minio2026!")
prefix = "posts/2026-01-01_2026-12-15/"
resp = s3.list_objects_v2(Bucket="pnd-raw-facebook", Prefix=prefix)
keys = sorted([o["Key"] for o in resp.get("Contents", []) if o["Key"].endswith("posts_consolidated_all.json")])
posts = json.loads(s3.get_object(Bucket="pnd-raw-facebook", Key=keys[-1])["Body"].read().decode("utf-8"))

seeded = []
for p in posts:
    post_url = p.get("url", "")
    page_name = p.get("pageName", "")
    preview = str(p.get("text", ""))[:250]
    post_time = str(p.get("time", ""))
    for i, c in enumerate(p.get("topComments") or []):
        if not isinstance(c, dict):
            continue
        txt = str(c.get("text") or c.get("message") or "").strip()
        if not txt:
            continue
        seeded.append({
            "id": str(c.get("id") or f"{hash(post_url)}_{i}"),
            "postUrl": post_url,
            "pageName": page_name,
            "postTextPreview": preview,
            "authorName": str(c.get("profileName") or c.get("authorName") or ""),
            "text": txt,
            "likes": parse_likes(c.get("likesCount") or c.get("likes")),
            "time": str(c.get("date") or post_time),
            "source": "apify_topComments",
        })

stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
out_key = f"comments/2026-01-01_2026-12-15/{stamp}/comments_consolidated_all.json"
s3.put_object(Bucket="pnd-raw-facebook", Key=out_key, Body=json.dumps(seeded, ensure_ascii=False, indent=2).encode("utf-8"), ContentType="application/json; charset=utf-8")
print(f"Commentaires topComments deja extraits dans MinIO : {len(seeded)} -> s3://pnd-raw-facebook/{out_key}")