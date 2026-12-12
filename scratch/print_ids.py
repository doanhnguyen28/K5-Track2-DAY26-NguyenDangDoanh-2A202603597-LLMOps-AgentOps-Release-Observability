"""In trace id / release id dùng trong báo cáo. Chỉ ĐỌC report JSON + audit log, không ghi gì.

Chạy từ thư mục gốc repo: python scratch/print_ids.py
"""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "submission" / "reports"
AUDIT = ROOT / "release" / "audit_log.jsonl"
TICKETS = ("T002", "T004", "T007", "T014", "T019", "T025", "T046")


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def show(title, path, tickets=TICKETS):
    if not path or not Path(path).exists():
        print(f"\n## {title}: (chưa có report)")
        return
    r = load(path)
    print(f"\n## {title}: {Path(path).name}  version={r['bundle']['version_label']}  traced={r['traced']}")
    for i in r["items"]:
        if i["ticket_id"] in tickets:
            print(f"  {i['ticket_id']} trace={i['trace_id']} correct={i['correct']} finish={i['finish_reason']} "
                  f"out={i['output'][:70]}")


audit = [json.loads(ln) for ln in AUDIT.read_text(encoding="utf-8").splitlines()] if AUDIT.exists() else []
print("# Audit")
for a in audit:
    print(f"  {a['timestamp']} {a['release_id']} {a['decision']:<12} {a['action']:<18} "
          f"cand v{a['candidate_version']} -> prod v{a['production_version_after']} override={a['override']}")

base = next((p for p in sorted(REPORTS.glob("eval-v1-*.json")) if "limit10" not in p.name and "temp" not in p.name), None)
show("CP2 baseline v1", base)
by_action = {a["action"]: a for a in audit}
if "promoted" in by_action:
    ev = by_action["promoted"]["evidence"]
    show("CP4 promote — baseline v1", ROOT / ev["baseline"])
    show("CP4 promote — candidate v2", ROOT / ev["candidate"])
if "blocked" in by_action:
    show("CP5 blocked — candidate v3-hotfix", ROOT / by_action["blocked"]["evidence"]["candidate"])
show("CP5 eval production sau override", next(iter(sorted(REPORTS.glob("eval-v3-hotfix-*.json"))), None))
