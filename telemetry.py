"""Telemetry events, LLM call logging, Track 4 metrics summary, and CSV export."""

import csv
import io
import json
import sqlite3
from contextlib import closing
from datetime import datetime

from services import local_record_path, records


def _init_telemetry_tables(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            event TEXT NOT NULL,
            payload TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS llm_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            task TEXT NOT NULL,
            model TEXT,
            latency_ms INTEGER,
            prompt_tokens INTEGER,
            completion_tokens INTEGER,
            status TEXT NOT NULL,
            error TEXT
        )
    """)


def log_event(event_name, payload=None):
    """Record PRD 9.2 telemetry events to local SQLite."""
    with closing(sqlite3.connect(local_record_path())) as db, db:
        _init_telemetry_tables(db)
        db.execute(
            "INSERT INTO events (ts, event, payload) VALUES (?, ?, ?)",
            (
                datetime.now().isoformat(timespec="seconds"),
                event_name,
                json.dumps(payload or {}, ensure_ascii=False),
            ),
        )


def log_llm(task, model, latency_ms, status, prompt_tokens=0, completion_tokens=0, error=""):
    """Record each LLM call's latency, token usage, and error details."""
    with closing(sqlite3.connect(local_record_path())) as db, db:
        _init_telemetry_tables(db)
        db.execute(
            "INSERT INTO llm_log (ts, task, model, latency_ms, prompt_tokens, completion_tokens, status, error) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                datetime.now().isoformat(timespec="seconds"),
                task,
                model,
                latency_ms,
                prompt_tokens,
                completion_tokens,
                status,
                str(error)[:500],
            ),
        )


def load_events(limit=500):
    with closing(sqlite3.connect(local_record_path())) as db:
        _init_telemetry_tables(db)
        rows = db.execute(
            "SELECT id, ts, event, payload FROM events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    result = []
    for row_id, ts, event, payload_str in rows:
        try:
            payload = json.loads(payload_str) if payload_str else {}
        except json.JSONDecodeError:
            payload = {"raw": payload_str}
        result.append({"id": row_id, "ts": ts, "event": event, "payload": payload})
    return result


def load_llm_logs(limit=500):
    with closing(sqlite3.connect(local_record_path())) as db:
        _init_telemetry_tables(db)
        rows = db.execute(
            "SELECT id, ts, task, model, latency_ms, prompt_tokens, completion_tokens, status, error "
            "FROM llm_log ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    cols = ("id", "ts", "task", "model", "latency_ms", "prompt_tokens", "completion_tokens", "status", "error")
    return [dict(zip(cols, row)) for row in rows]


def compute_eval_summary():
    """Aggregate PRD 9.1 & 9.2 evaluation metrics."""
    events = load_events(limit=2000)
    logs = load_llm_logs(limit=2000)
    questions = records("question")

    by_event = {}
    for item in events:
        by_event.setdefault(item["event"], []).append(item["payload"])

    total_llm = len(logs)
    ok_llm = sum(1 for r in logs if r["status"] == "ok")
    avg_latency = round(sum(r["latency_ms"] or 0 for r in logs) / total_llm) if total_llm else 0
    total_tokens = sum((r["prompt_tokens"] or 0) + (r["completion_tokens"] or 0) for r in logs)

    tailored_list = by_event.get("resume_tailored", [])
    avg_base_cov = (
        sum(p.get("base_coverage", 0) for p in tailored_list) / len(tailored_list)
        if tailored_list else 0.0
    )
    avg_tailored_cov = (
        sum(p.get("tailored_coverage", 0) for p in tailored_list) / len(tailored_list)
        if tailored_list else 0.0
    )

    flagged_list = by_event.get("claim_flagged", [])
    total_flagged_lines = sum(p.get("flagged_lines", 0) for p in flagged_list)
    exported_list = by_event.get("resume_exported", [])
    avg_edited_lines = (
        round(sum(p.get("edited_lines", 0) for p in exported_list) / len(exported_list), 2)
        if exported_list else 0.0
    )

    sourced_companies = {
        q["job"].split("·")[-1].strip()
        for q in questions
        if q.get("url") and "·" in q.get("job", "")
    }
    mock_list = by_event.get("mock_answered", [])
    mock_real = sum(1 for p in mock_list if not p.get("is_ai", True))
    mock_ai = sum(1 for p in mock_list if p.get("is_ai", True))

    app_list = by_event.get("application_submitted", [])
    app_ok = sum(1 for p in app_list if p.get("success"))
    app_fail = len(app_list) - app_ok

    profile_list = by_event.get("profile_confirmed", [])
    avg_profile_edits = (
        round(sum(p.get("modified_entries", 0) for p in profile_list) / len(profile_list), 2)
        if profile_list else 0.0
    )

    return {
        "llm_total": total_llm,
        "llm_success_rate": round(ok_llm * 100 / total_llm, 1) if total_llm else 0.0,
        "llm_avg_latency_ms": avg_latency,
        "llm_total_tokens": total_tokens,
        "llm_errors": len(by_event.get("llm_error", [])),
        "tailored_count": len(tailored_list),
        "avg_base_cov": round(avg_base_cov * 100, 1),
        "avg_tailored_cov": round(avg_tailored_cov * 100, 1),
        "cov_delta": round((avg_tailored_cov - avg_base_cov) * 100, 1),
        "claim_flagged_events": len(flagged_list),
        "total_flagged_lines": total_flagged_lines,
        "exported_count": len(exported_list),
        "avg_edited_lines": avg_edited_lines,
        "sourced_question_count": len(questions),
        "sourced_company_count": len(sourced_companies),
        "mock_total": len(mock_list),
        "mock_real": mock_real,
        "mock_ai": mock_ai,
        "mock_real_ratio": round(mock_real * 100 / len(mock_list), 1) if mock_list else 0.0,
        "app_ok": app_ok,
        "app_fail": app_fail,
        "profile_confirmed_count": len(profile_list),
        "avg_profile_edits": avg_profile_edits,
        "jobs_ranked_count": len(by_event.get("jobs_ranked", [])),
    }


def export_csv_bytes(rows, fieldnames):
    """Export list of dicts as UTF-8-SIG CSV bytes for clean Excel opening."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        flat = {
            k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
            for k, v in row.items()
        }
        writer.writerow(flat)
    return buf.getvalue().encode("utf-8-sig")
