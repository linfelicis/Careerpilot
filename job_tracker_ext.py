"""Job library import/deduplication, Kanban status updates, stale reminders, and one-click apply."""

import re
from datetime import date, datetime
from uuid import uuid4

from services import SAMPLE_JOBS, delete_record, records, save_record
from telemetry import log_event

APPLY_CHANNELS = ("Company Website", "LinkedIn", "MyCareersFuture", "Referral")
APPLIED_STATUSES = ("Applied", "Interview", "Offer", "Rejected")
REMINDER_DEFAULT_DAYS = 7
STALE_STATUSES = ("Applied", "Interview")


def _job_digest(text):
    return re.sub(r"\s+", " ", (text or "").strip().casefold())


def load_jobs():
    return records("job_posting")


def all_jobs():
    return [*SAMPLE_JOBS, *load_jobs()]


def import_job_paste(
    title, company, description, location="", currency="SGD", salary=0,
    sponsor=False, degree="Bachelor’s", years=0, skills="", url="",
):
    description = (description or "").strip()
    title = (title or "").strip()
    company = (company or "").strip()
    if not description and not (title and company):
        return None, "Paste the job description, or fill in at least the job title and company."
    if not title:
        first = next((line.strip() for line in description.splitlines() if line.strip()), "")
        title = first[:80] or "Untitled Role"
    if not company:
        company = "Unknown Company"

    digest = _job_digest(description)
    for row in load_jobs():
        if digest and _job_digest(row.get("description", "")) == digest:
            return None, f"This job description is already in your library ({row['title']} · {row['company']})."
        if (
            not digest
            and _job_digest(row.get("title", "")) == _job_digest(title)
            and _job_digest(row.get("company", "")) == _job_digest(company)
        ):
            return None, f"This job is already in your library ({row['title']} · {row['company']})."

    job = dict(
        id=uuid4().hex,
        title=title,
        company=company,
        location=(location or "").strip(),
        currency=(currency or "SGD").upper().strip(),
        salary=int(salary or 0),
        sponsor=bool(sponsor),
        degree=degree,
        years=int(years or 0),
        skills=(skills or "").strip(),
        description=description,
        url=(url or "").strip(),
        imported_at=date.today().isoformat(),
        job=title,
    )
    save_record("job_posting", job)
    return job, None


def delete_job(job):
    if job.get("id"):
        delete_record("job_posting", job["id"])


def has_applied(job_name):
    return any(
        row.get("job") == job_name and row.get("status") in APPLIED_STATUSES
        for row in records("application")
    )


def load_setting(key, default=None):
    for row in records("setting"):
        if row.get("key") == key:
            return row.get("value", default)
    return default


def save_setting(key, value):
    save_record("setting", {"id": key, "key": key, "value": value})


def reminder_days():
    try:
        return max(1, int(load_setting("reminder_days", REMINDER_DEFAULT_DAYS)))
    except (TypeError, ValueError):
        return REMINDER_DEFAULT_DAYS


def _as_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def last_progress_date(row):
    for key in ("updated_at", "submitted_at", "applied"):
        parsed = _as_date(row.get(key))
        if parsed:
            return parsed
    return None


def update_application_status(job_name, status):
    for row in records("application"):
        if row.get("job") != job_name:
            continue
        previous = row.get("status")
        if previous == status:
            return None
        row["status"] = status
        row["updated_at"] = date.today().isoformat()
        save_record("application", row)
        log_event("application_status_changed", {"job": job_name, "from": previous, "to": status})
        return previous
    return None


def stale_applications(days=None):
    days = reminder_days() if days is None else days
    today = date.today()
    rows = []
    for row in records("application"):
        if row.get("status") not in STALE_STATUSES:
            continue
        started = last_progress_date(row)
        if not started:
            continue
        elapsed = (today - started).days
        if elapsed >= days:
            rows.append({**row, "stale_days": elapsed})
    return sorted(rows, key=lambda item: -item["stale_days"])


def submit_application_for(job, channel, resume_text, cover_letter, answers=""):
    job_name = f"{job['title']} · {job['company']}"
    if has_applied(job_name):
        log_event("application_submitted", {
            "job": job_name, "success": False, "reason": "duplicate_application",
        })
        return None, "You have already applied to this job. Duplicate submissions are blocked."
    receipt = uuid4().hex[:10].upper()
    row = dict(
        id=uuid4().hex,
        job=job_name,
        status="Applied",
        applied=date.today().isoformat(),
        followup="",
        channel=channel,
        receipt=receipt,
        notes="",
        answers=answers,
        resume_version=resume_text,
        cover_letter=cover_letter,
        submitted_at=datetime.now().isoformat(timespec="seconds"),
        updated_at=date.today().isoformat(),
    )
    save_record("application", row)
    log_event("application_submitted", {
        "job": job_name, "success": True, "status": "Applied", "channel": channel,
    })
    return row, None
