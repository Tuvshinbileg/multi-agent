"""Record the frontend mock API's responses as golden contract fixtures.

The mock (frontend/src/app/api/mock) is the contract. Run the frontend dev server, then:
    uv run python scripts/capture_contract_fixtures.py [--base http://localhost:3100]
Writes tests/contract/fixtures/<name>.json: {"method", "path", "request", "status", "body" | "events"}.
Registers used here are the synthetic fixture ones from frontend/src/lib/mock/data.ts.
"""

import argparse
import json
import re
from pathlib import Path
from typing import Any

import httpx

OUT = Path(__file__).resolve().parents[1] / "tests" / "contract" / "fixtures"
REGISTER_FULL = re.compile(r"[А-ЯЁӨҮ]{2}\d{8}")
REGISTER_EXAMPLE = "УБ12345678"  # the format hint in REGISTER_HINT, not a person

JSON_CASES: list[tuple[str, str, str, Any]] = [
    # name, method, path, json body
    (
        "applications_create_201",
        "POST",
        "/applications",
        {
            "last_name": "Батболд",
            "first_name": "Сараа",
            "register_no": "УБ90010112",
            "phone": "99112233",
            "employment_type": "salaried",
            "monthly_income": 2500000,
            "loan_type": "consumer",
            "amount": 5000000,
            "term_months": 24,
        },
    ),
    (
        "applications_create_422",
        "POST",
        "/applications",
        {
            "last_name": "",
            "first_name": "",
            "register_no": "123",
            "phone": "",
            "employment_type": "",
            "monthly_income": None,
            "loan_type": "",
            "amount": None,
            "term_months": None,
        },
    ),
    ("lookup_200", "POST", "/applicants/lookup", {"register_no": "УБ95031412"}),
    ("lookup_404", "POST", "/applicants/lookup", {"register_no": "УБ00000000"}),
    ("lookup_422", "POST", "/applicants/lookup", {"register_no": "abc"}),
    ("info_fetch_zms_200", "POST", "/info/fetch", {"source": "zms", "register_no": "СХ93042863"}),
    ("info_fetch_khur_200", "POST", "/info/fetch", {"source": "khur", "register_no": "СХ93042863"}),
    ("info_fetch_422", "POST", "/info/fetch", {"register_no": "СХ93042863"}),
    ("case_info_zms_200", "POST", "/cases/1040/info", {"source": "zms"}),
    ("case_info_khur_200", "POST", "/cases/1044/info", {"source": "khur"}),
    ("case_alerts_get_200", "GET", "/cases/1040/alerts", None),
    (
        "case_alert_resolve_200",
        "POST",
        "/cases/1040/alerts",
        {
            "alert_id": "rule-overdue-1040",
            "source": "rule",
            "title": "Хугацаа хэтэрсэн зээлтэй",
            "action": "acknowledged",
            "reason": "Зээлдэгч тайлбар өгсөн",
            "at": "2026-11-05T10:00:00.000Z",
        },
    ),
    ("case_assessment_200", "GET", "/cases/1018/assessment", None),
    ("case_assessment_404", "GET", "/cases/1036/assessment", None),
    ("case_progress_200", "GET", "/cases/1040/progress", None),
    ("case_statements_200", "GET", "/cases/1031/statements", None),
    ("case_applicant_200", "GET", "/cases/1040/applicant", None),
]

CHAT_CASES = [
    ("chat_progress", "#1040 хүсэлтийн явц"),
    ("chat_evaluate", "#1023 хүсэлтийг үнэл"),
    ("chat_case_question", '#1040: AI дүгнэлтийн хүчин зүйл: "Төлөлтийн түүх". Юунаас үүдсэн, юуг шалгах вэ?'),
]

# Smallest file the mock accepts as a PDF (it only checks the %PDF- header).
TINY_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def save(name: str, record: dict[str, Any]) -> None:
    text = json.dumps(record, ensure_ascii=False, indent=2)
    # Requests may carry a synthetic register; responses must never return one unmasked.
    body = json.dumps(record.get("body", record.get("events")), ensure_ascii=False)
    if REGISTER_FULL.search(body.replace(REGISTER_EXAMPLE, "")):
        raise SystemExit(f"{name}: response contains a full register number")
    (OUT / f"{name}.json").write_text(text + "\n", encoding="utf-8")
    print(f"{record['status']}  {name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:3100")
    base = ap.parse_args().base.rstrip("/") + "/api/mock"
    OUT.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60) as c:
        for name, method, path, body in JSON_CASES:
            r = c.request(method, base + path, json=body)
            save(
                name,
                {"method": method, "path": f"/api{path}", "request": body, "status": r.status_code, "body": r.json()},
            )

        # Advice gets an ЗМС pull the way the frontend sends it (summary + sections, register masked).
        zms = json.loads((OUT / "info_fetch_zms_200.json").read_text(encoding="utf-8"))["body"]
        body = {
            "kind": "zms",
            "subject": zms["subject"]["register_masked"],
            "data": {"summary": zms["summary"], "sections": zms["sections"]},
        }
        r = c.post(base + "/advice", json=body)
        save(
            "advice_200",
            {"method": "POST", "path": "/api/advice", "request": body, "status": r.status_code, "body": r.json()},
        )

        for name, form, files in [
            (
                "statements_analyze_200",
                {"bank": "khan", "application_id": "1023"},
                {"file": ("khan.pdf", TINY_PDF, "application/pdf")},
            ),
            ("statements_analyze_422", {"bank": "khan"}, {"file": ("note.txt", b"hello", "text/plain")}),
        ]:
            r = c.post(base + "/statements/analyze", data=form, files=files)
            save(
                name,
                {
                    "method": "POST",
                    "path": "/api/statements/analyze",
                    "request": {"form": form, "file": files["file"][0]},
                    "status": r.status_code,
                    "body": r.json(),
                },
            )

        for name, message in CHAT_CASES:
            events = []
            with c.stream("POST", base + "/chat", json={"thread_id": f"contract-{name}", "message": message}) as r:
                for line in r.iter_lines():
                    if line.startswith("data: "):
                        events.append(json.loads(line[6:]))
            # Text deltas are chunking noise; keep one joined text event so the order check stays meaningful.
            merged: list[dict[str, Any]] = []
            for e in events:
                if e["type"] == "text" and merged and merged[-1]["type"] == "text":
                    merged[-1]["delta"] += e["delta"]
                else:
                    merged.append(dict(e))
            save(
                name,
                {
                    "method": "POST",
                    "path": "/api/chat",
                    "request": {"thread_id": f"contract-{name}", "message": message},
                    "status": r.status_code,
                    "events": merged,
                },
            )


if __name__ == "__main__":
    main()
