"""Sourced interview question bank, bulk import, AI fallback, STAR feedback, and history."""

import json
import re
from datetime import date, datetime
from uuid import uuid4

from llm_client import call_llm_json
from services import records, save_record, source_url, tokens
from telemetry import log_event


def get_sourced_questions_for_job(job, min_count=3):
    target_label = f"{job['title']} · {job['company']}"
    all_q = records("question")

    exact = []
    similar = []
    target_terms = set(tokens(job.get("title", "") + "," + job.get("skills", "")))

    for row in all_q:
        item = dict(row)
        if item["job"] == target_label:
            item["source_badge"] = "Company sourced"
            item["is_ai"] = False
            exact.append(item)
        else:
            job_terms = set(tokens(item["job"].replace("·", ",")))
            if target_terms & job_terms:
                item["source_badge"] = "Similar role"
                item["is_ai"] = False
                similar.append(item)

    combined = exact + similar[: max(0, min_count - len(exact))]
    need_ai = max(0, min_count - len(combined))
    return combined, need_ai


def generate_ai_questions(job, count=3):
    prompt = f"""
You are a technical recruiter. Generate {count} realistic interview questions for this role.
Return ONLY a valid JSON object: {{"questions": ["q1", "q2", ...]}}
Job: {json.dumps(job, ensure_ascii=False)}
"""
    ai_data, _, ai_error = call_llm_json("generate_questions", prompt, temperature=0.5)
    raw_list = ai_data.get("questions", []) if isinstance(ai_data, dict) else []

    if not raw_list:
        skill = next(iter(tokens(job.get("skills", ""))), job["title"])
        raw_list = [
            f"Tell me about a time you used {skill} to solve a problem.",
            f"As a {job['title']}, how would you handle a task with unclear requirements?",
            "Tell me about a time you adjusted your approach after receiving critical feedback.",
        ][:count]

    return [
        {
            "id": f"ai_{i}",
            "job": f"{job['title']} · {job['company']}",
            "question": str(q).strip(),
            "kind": "AI generated",
            "source_badge": "AI generated",
            "is_ai": True,
            "url": "",
            "collected_date": date.today().isoformat(),
        }
        for i, q in enumerate(raw_list[:count])
        if str(q).strip()
    ], ai_error


def evaluate_star_answer(question, answer, job):
    prompt = f"""
Evaluate the candidate's interview answer using the STAR framework (Situation, Task, Action, Result).
Return ONLY a valid JSON object:
{{
  "summary": "1-2 sentences overall feedback",
  "score": integer 0-100 rating how ready this answer is for a real interview,
  "star": [
    {{"part": "Situation", "status": "Good or Needs detail", "tip": "specific suggestion"}},
    {{"part": "Task", "status": "Good or Needs detail", "tip": "specific suggestion"}},
    {{"part": "Action", "status": "Good or Needs detail", "tip": "specific suggestion"}},
    {{"part": "Result", "status": "Good or Needs detail", "tip": "specific suggestion"}}
  ]
}}
Job: {job['title']} at {job['company']}
Question: {question}
Answer: {answer}
"""
    ai_data, _, ai_error = call_llm_json("star_feedback", prompt, temperature=0.3)
    if ai_data and isinstance(ai_data.get("star"), list):
        ai_data["score"] = max(0, min(100, int(ai_data.get("score", 60) or 60)))
        return ai_data, "ai", None

    star = []
    for label, pattern, tip in [
        ("Situation", "當時|背景|情境|situation|when", "Describe the context and constraints."),
        ("Task", "負責|目標|任務|task|goal", "Explain your goal or responsibility."),
        ("Action", "我用|我做|我採|我先|行動|action|i used|i built", "Describe the specific steps you took."),
        ("Result", "結果|提升|降低|完成|result|outcome", "Explain the outcome and quantify it where possible."),
    ]:
        status = "Cue found" if re.search(pattern, answer, re.I) else "Needs detail"
        star.append({"part": label, "status": status, "tip": tip})
    score = 25 * sum(1 for part in star if part["status"] == "Cue found")
    return (
        {"summary": "Keyword-based feedback (AI unavailable).", "score": score, "star": star},
        "local",
        ai_error,
    )


def import_questions(raw, job_name, kind="Candidate Report"):
    saved, skipped = 0, []
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [part.strip() for part in re.split(r"\|\||\t", line)]
        question = parts[0]
        url = parts[1] if len(parts) > 1 else ""
        collected = parts[2] if len(parts) > 2 else date.today().isoformat()
        if not question or not source_url(url):
            skipped.append(line[:60])
            continue
        save_record("question", dict(
            id=uuid4().hex,
            job=job_name,
            question=question,
            kind=kind,
            url=url,
            collected_date=collected or date.today().isoformat(),
        ))
        saved += 1
    return saved, skipped


def save_mock_attempt(job_name, question, answer, feedback, score, is_ai):
    row = dict(
        id=uuid4().hex,
        job=job_name,
        question=question,
        answer=answer,
        feedback=feedback,
        score=score,
        is_ai=bool(is_ai),
        created=datetime.now().isoformat(timespec="seconds"),
    )
    save_record("mock", row)
    log_event("mock_answered", {
        "job": job_name,
        "question": question[:80],
        "is_ai": bool(is_ai),
        "score": score,
    })
    return row


def mock_attempts(job_name=None):
    rows = records("mock")
    return [r for r in rows if job_name is None or r.get("job") == job_name]
