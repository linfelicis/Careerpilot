"""Structured profile entries, heading detection, AI tailoring, and anti-hallucination verification."""

import json
import re
import time
from datetime import datetime

from llm_client import call_llm_json
from services import CV_HEADINGS, contains, draft_sections, records, resume_source, save_record, tokens
from telemetry import log_event

ENTRY_SECTIONS = ("Education", "Experience", "Projects", "Leadership", "Skills", "Contact")

SECTION_HINTS = (
    ("Experience", ("experience", "employment", "work history", "internship", "工作經歷", "工作经历", "實習")),
    ("Projects", ("project", "portfolio", "專題", "專案", "项目", "作品")),
    ("Education", ("education", "academic", "qualification", "學歷", "教育", "学历")),
    ("Leadership", ("leadership", "extracurricular", "activities", "volunteer", "領導", "社团", "社團")),
    ("Skills", ("skill", "competenc", "技能", "能力")),
    ("Contact", ("contact", "personal detail", "聯絡", "联系")),
)
HEADING_MAX_CHARS = 48
HEADING_MAX_WORDS = 5

TECH_VOCAB = {
    "python", "sql", "java", "c++", "c#", "javascript", "typescript", "react", "vue", "angular",
    "node.js", "docker", "kubernetes", "aws", "gcp", "azure", "pytorch", "tensorflow",
    "scikit-learn", "pandas", "numpy", "tableau", "power bi", "excel", "figma", "git", "linux",
    "spark", "hadoop", "llm", "rag", "langchain", "langgraph", "streamlit", "fastapi", "flask",
    "django", "mysql", "postgresql", "mongodb", "redis", "matlab", "spss", "jira", "notion",
    "golang", "rust", "swift", "kotlin", "html", "css", "user research", "market research",
    "data analysis", "a/b testing", "machine learning", "deep learning", "nlp", "cv",
}

SKILL_SYNONYMS = {
    "data analysis": ("data analytics", "analytics"),
    "data analytics": ("data analysis",),
    "a/b testing": ("a/b metric", "a/b test"),
    "machine learning": ("ml", "scikit-learn", "xgboost"),
}

NUMBER_WORD_MAP = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "一": "1", "二": "2", "两": "2", "三": "3", "四": "4", "五": "5",
    "六": "6", "七": "7", "八": "8", "九": "9", "十": "10",
}


def looks_like_contact(line):
    return bool(re.search(r"@|https?://|\+\d[\d\s\-()]{6,}|\b\d{8,}\b", line))


def looks_like_name(line):
    return (
        len(line.split()) <= 4
        and not any(ch.isdigit() for ch in line)
        and not re.match(r"^[-•*]", line)
        and not re.search(r"[|｜,:;.]", line)
    )


def detect_heading(line):
    text = line.strip().lstrip("#").strip().rstrip(":：").strip()
    if not text or len(text) > HEADING_MAX_CHARS:
        return None
    if "|" in text or "｜" in text or any(ch.isdigit() for ch in text):
        return None
    lowered = text.casefold()
    if lowered in CV_HEADINGS:
        return CV_HEADINGS[lowered]
    if len(lowered.split()) > HEADING_MAX_WORDS:
        return None
    for section, hints in SECTION_HINTS:
        if any(hint in lowered for hint in hints):
            return section
    return None


def load_profile():
    rows = records("profile")
    return rows[-1] if rows else None


def save_profile(profile):
    payload = dict(profile)
    payload["id"] = "current"
    payload["saved_at"] = datetime.now().isoformat(timespec="seconds")
    save_record("profile", payload)


def parse_entries(text):
    entries, current, seen_heading = [], "Experience", False
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        heading = detect_heading(line)
        if heading:
            current, seen_heading = heading, True
            continue
        if looks_like_contact(line) or (not seen_heading and looks_like_name(line)):
            section = "Contact"
        else:
            section = current
        entries.append({
            "id": f"e{len(entries) + 1}",
            "section": section,
            "text": line,
            "numbers": re.findall(r"\d+(?:[.,]\d+)?%?", line),
            "confirmed": False,
        })
    return entries


def next_entry_id(entries):
    used = {e["id"] for e in entries}
    index = len(entries) + 1
    while f"e{index}" in used:
        index += 1
    return f"e{index}"


def entries_to_resume(entries):
    lines = []
    for section in ENTRY_SECTIONS:
        rows = [
            e["text"].strip()
            for e in entries
            if e.get("section") == section and e.get("text", "").strip()
        ]
        if rows:
            lines.append(section)
            lines.extend(rows)
    return "\n".join(lines)


def entry_index(profile):
    rows = [(e["id"], e["text"].strip()) for e in (profile.get("entries") or []) if e.get("text", "").strip()]
    if rows:
        return rows
    return [
        (f"L{i}", line.strip())
        for i, line in enumerate((profile.get("resume") or "").splitlines(), 1)
        if line.strip()
    ]


def evidence_ids(line, index):
    words = {w for w in re.findall(r"[a-z0-9]+", line.casefold()) if len(w) > 2}
    if not words:
        return []
    scored = []
    for entry_id, text in index:
        shared = words & {w for w in re.findall(r"[a-z0-9]+", text.casefold()) if len(w) > 2}
        if shared:
            scored.append((len(shared), entry_id))
    if not scored:
        return []
    best = max(score for score, _ in scored)
    return [entry_id for score, entry_id in scored if score == best][:3]


def jd_keyword_coverage(text, job):
    req_skills = list(tokens(job.get("skills", "")))
    if not req_skills:
        return 1.0
    hits = sum(1 for skill in req_skills if contains(text or "", skill))
    return round(hits / len(req_skills), 3)


def _normalize_source_numbers(text):
    nums = {m.replace(",", "") for m in re.findall(r"\b\d+(?:[.,]\d+)?%?\b", text)}
    lower = text.casefold()
    for word, digit in NUMBER_WORD_MAP.items():
        if contains(lower, word):
            nums.add(digit)
    return nums


def verify_draft_lines(draft_text, profile, section_name="Experience", job=None):
    """Deterministic line-by-line anti-hallucination check against source profile."""
    source_parts = [
        profile.get("resume", ""),
        profile.get("skills", ""),
        profile.get("name", ""),
        str(profile.get("years", "")),
        profile.get("degree", ""),
        profile.get("location", ""),
    ]
    if section_name == "Cover Letter" and job:
        source_parts.extend([job.get("company", ""), job.get("title", "")])

    source_corpus = "\n".join(p for p in source_parts if p)

    def _norm(s):
        s = re.sub(r"\([^)]*\)", "", s)
        return re.sub(r"\s+", " ", re.sub(r"[–—−]", "-", s)).strip().casefold()

    source_lower = _norm(source_corpus)
    source_nums = _normalize_source_numbers(source_corpus)
    index = entry_index(profile)

    check_techs = set(TECH_VOCAB)
    if job:
        check_techs.update(tokens(job.get("skills", "")))

    results = []
    for raw_line in (draft_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        issues = []

        for num in re.findall(r"\b\d+(?:[.,]\d+)?%?\b", line):
            norm = num.replace(",", "")
            if norm not in source_nums and norm.rstrip("%") not in source_nums:
                issues.append(f"Number not found in your profile: {num}")

        for tech in check_techs:
            if contains(line, tech) and not contains(source_corpus, tech):
                aliases = SKILL_SYNONYMS.get(tech, ())
                if not any(contains(source_corpus, alias) for alias in aliases):
                    issues.append(f"Skill not found in your profile: {tech}")

        if any(sep in line for sep in ("|", "｜")) and not re.match(r"^[-•*]\s", line):
            org = re.split(r"[|｜]", line)[0].strip()
            if org and _norm(org) not in source_lower:
                issues.append(f"Organization not found in your profile: {org}")

        for match in re.finditer(
            r"\b([A-Z][A-Za-z0-9&.-]*(?:\s+[A-Z][A-Za-z0-9&.-]*){0,3}\s+"
            r"(?:Inc\.?|Ltd\.?|LLC|Corp\.?|Lab|Labs|Studio|University|College|Technologies|Analytics|Cloud))\b",
            line,
        ):
            entity = match.group(1).strip()
            if _norm(entity) not in source_lower:
                issues.append(f"Organization not found in your profile: {entity}")

        results.append({
            "line": raw_line,
            "supported": len(issues) == 0,
            "issues": list(dict.fromkeys(issues)),
            "evidence": evidence_ids(line, index),
        })
    return results


def draft_sections_ai(profile, job):
    """Tailor resume via LLM with automatic fallback to local draft_sections."""
    source = resume_source(profile)
    base_cov = jd_keyword_coverage(profile.get("resume", "") + "\n" + profile.get("skills", ""), job)

    source_text = {
        name: "\n".join(text for _, text in source[name])
        for name in ("Education", "Experience", "Projects", "Leadership", "Skills")
        if source[name]
    }
    if not source_text:
        return {}, {"source": "empty", "base_cov": base_cov, "tailored_cov": base_cov, "error": None}

    prompt = f"""
You are a strict resume editor. Tailor the candidate's resume sections for the target job.
CRITICAL ANTI-HALLUCINATION RULES:
- NEVER invent new numbers, percentages, dates, companies, tools, or technical skills not present in the source resume.
- Keep organization header lines in exact "Organization | Location | Role or Degree | Dates" format.
- Start accomplishment bullets with "- ".
- For "Cover Letter", write a concise 3-paragraph cover letter signed with "{profile.get('name', 'Candidate')}" using ONLY facts from the source resume.

Return ONLY a valid JSON object containing keys for the provided sections plus "Cover Letter".
Target Job: {json.dumps(job, ensure_ascii=False)}
Candidate Skills: {profile.get('skills', '')}
Candidate Resume Sections: {json.dumps(source_text, ensure_ascii=False)}
"""
    start = time.perf_counter()
    ai_data, llm_meta, ai_error = call_llm_json("draft_sections", prompt, temperature=0.3)

    if ai_data:
        sections = {}
        for name in ("Education", "Experience", "Projects", "Leadership", "Skills"):
            if source[name] and name in ai_data and isinstance(ai_data[name], str):
                sections[name] = (ai_data[name].strip(), source[name])
        facts = source["Experience"] + source["Projects"] + source["Leadership"]
        if "Cover Letter" in ai_data and isinstance(ai_data["Cover Letter"], str) and facts:
            sections["Cover Letter"] = (ai_data["Cover Letter"].strip(), facts[:5])

        if sections:
            combined_draft = "\n".join(t for k, (t, _) in sections.items() if k != "Cover Letter")
            tailored_cov = jd_keyword_coverage(combined_draft, job)
            log_event("resume_tailored", {
                "job": f"{job['title']} · {job['company']}",
                "source": "ai",
                "latency_ms": llm_meta.get("latency_ms", round((time.perf_counter() - start) * 1000)),
                "prompt_tokens": llm_meta.get("prompt_tokens", 0),
                "completion_tokens": llm_meta.get("completion_tokens", 0),
                "base_coverage": base_cov,
                "tailored_coverage": tailored_cov,
            })
            return sections, {
                "source": "ai", "base_cov": base_cov, "tailored_cov": tailored_cov, "error": None,
            }

    fallback = draft_sections(profile, job)
    combined_draft = "\n".join(t for k, (t, _) in fallback.items() if k != "Cover Letter")
    tailored_cov = jd_keyword_coverage(combined_draft, job)
    log_event("resume_tailored", {
        "job": f"{job['title']} · {job['company']}",
        "source": "local_fallback",
        "latency_ms": round((time.perf_counter() - start) * 1000),
        "base_coverage": base_cov,
        "tailored_coverage": tailored_cov,
    })
    return fallback, {
        "source": "local", "base_cov": base_cov, "tailored_cov": tailored_cov, "error": ai_error,
    }
