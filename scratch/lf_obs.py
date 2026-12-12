"""Đọc observation gần đây từ Langfuse (API v2) để kiểm tra trace. Chỉ đọc."""
import os, sys, json
from datetime import datetime, timedelta, timezone
from collections import defaultdict
import httpx
from dotenv import load_dotenv
sys.stdout.reconfigure(encoding="utf-8")
load_dotenv(".env")
minutes = int(sys.argv[1]) if len(sys.argv) > 1 else 30
frm = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
url = os.environ["LANGFUSE_BASE_URL"].rstrip("/") + "/api/public/v2/observations"
auth = (os.environ["LANGFUSE_PUBLIC_KEY"], os.environ["LANGFUSE_SECRET_KEY"])
params = {"fields": "core,basic", "fromStartTime": frm, "limit": 1000}
rows, cursor = [], None
while True:
    if cursor: params["cursor"] = cursor
    r = httpx.get(url, params=params, auth=auth, timeout=60); r.raise_for_status(); d = r.json()
    rows += d.get("data", []); cursor = (d.get("meta") or {}).get("cursor")
    if not cursor or not d.get("data"): break
if "--raw" in sys.argv:
    print(json.dumps(rows[:3], indent=1, ensure_ascii=False)[:3000]); sys.exit()
by = defaultdict(list)
for o in rows: by[o.get("traceId")].append(o)
for tid, obs in by.items():
    obs.sort(key=lambda o: o.get("startTime") or "")
    print(tid, obs[0].get("startTime"), [f"{o.get('type')}:{o.get('name')}" for o in obs][:10])
