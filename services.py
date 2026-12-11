"""Local prototype logic. Preserves original core functions; new extensions live in dedicated modules."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

LEGACY_DEGREES = ("不限", "專科", "學士", "碩士", "博士")
DEGREES = ("Any", "Associate", "Bachelor’s", "Master’s", "Doctorate")
STATUSES = ("Saved", "Applied", "Interview", "Offer", "Rejected")
FIELDS = ("title", "company", "location", "currency", "salary", "sponsor", "degree",
          "years", "skills", "description", "url")
SAMPLE_JOBS = [
    dict(zip(FIELDS, row)) for row in [
        ("AI Product Intern", "Northstar Studio", "Singapore", "SGD", 1600,
         True, "Bachelor’s", 0, "Python, User Research, SQL",
         "Support user interviews, define AI features, and analyze product metrics.", ""),
        ("GTM Analyst Intern", "Harbor Cloud", "Singapore", "SGD", 1800,
         False, "Bachelor’s", 1, "Excel, Market Research, SQL",
         "Research cloud markets and customer needs, organize sales data, and support go-to-market planning.", ""),
        ("Data Analyst", "Cedar Analytics", "Taipei", "TWD", 55000,
         False, "Bachelor’s", 1, "Python, SQL, Tableau",
         "Build reports with SQL and Tableau and analyze operations and user behavior.", ""),
        ("UX Research Assistant", "Fieldwork Lab", "Taipei", "TWD", 42000,
         False, "Associate", 0, "User Research, Figma, Data Analysis",
         "Interview users, synthesize findings, and help validate designs.", ""),
    ]
]
DEMO_PROFILE = dict(
    degree="Bachelor’s", years=1, target="AI Product", location="Singapore",
    currency="SGD", salary=1400, needs_visa=True,
    skills="Python, User Research, Excel", interests="Generative AI",
    resume="Interviewed eight classmates, synthesized their needs, and built a Figma prototype.\nCleaned survey data with Python and summarized the findings for the team.",
    name="Alex Chen",
)

CV_HEADINGS = {
    "education": "Education", "學歷": "Education", "教育": "Education",
    "experience": "Experience", "work experience": "Experience", "工作經歷": "Experience",
    "leadership": "Leadership", "領導經歷": "Leadership",
    "skills": "Skills", "技能": "Skills", "contact": "Contact", "聯絡資料": "Contact",
}

CV_STYLE = """
.cv-paper{background:#fff;color:#171717;border:1px solid #474747;padding:clamp(1rem,4vw,2.4rem);
max-width:780px;margin:0 auto;box-sizing:border-box;font:11pt/1.3 Georgia,"Times New Roman",serif}
.cv-paper h2{font: bold 17pt/1.15 Georgia,"Times New Roman",serif;color:#171717;text-align:center;
padding:0;margin:0 0 .18rem;letter-spacing:normal}
.cv-paper .cv-contact{text-align:center;margin-bottom:.9rem;overflow-wrap:anywhere}
.cv-paper h3{font:bold 11pt/1.25 Georgia,"Times New Roman",serif;color:#171717;
border-bottom:1px solid #333;margin:.85rem 0 .35rem;padding:0;letter-spacing:normal}
.cv-paper .cv-row{display:grid;grid-template-columns:1fr auto;gap:.3rem 1rem;align-items:baseline}
.cv-paper .cv-row span:nth-child(2){text-align:right}
.cv-paper .cv-role{font-style:italic}
.cv-paper .cv-entry{margin:.48rem 0 .22rem;break-inside:avoid}
.cv-paper ul{margin:.15rem 0 .35rem;padding-left:1.12rem}
.cv-paper p{margin:.12rem 0}
.cv-paper li{margin:.08rem 0}
@page{size:A4;margin:12mm}
@media print{.cv-paper{max-width:none;margin:0;padding:0;border:0}}
@media(max-width:460px){.cv-paper .cv-row{grid-template-columns:1fr}.cv-paper .cv-row span:nth-child(2){text-align:left}}
"""


def tokens(value):
    return dict.fromkeys(word.strip().casefold() for word in re.split(r"[,，\n]+", value) if word.strip())


def contains(text, term):
    boundary = r"(?<![a-z0-9])" + re.escape(term.casefold()) + r"(?![a-z0-9])"
    return bool(re.search(boundary, text.casefold()))


def skill_evidence(profile, skill):
    for line in profile["resume"].splitlines():
        if contains(line, skill):
            return line.strip()
    return ""


def match_job(job, profile, use_ai=False):
    # 1. Hard qualifications evaluated deterministically in Python
    checks = {
        "Education": DEGREES.index(profile["degree"]) >= DEGREES.index(job["degree"]),
        "Years of experience": profile["years"] >= job["years"],
        "Visa sponsorship": not profile["needs_visa"] or job["sponsor"],
    }
    if profile["location"]:
        checks["Location preference"] = profile["location"].casefold() in job["location"].casefold()
    if profile["salary"]:
        checks["Salary preference"] = (
            job["currency"] == profile["currency"] and job["salary"] >= profile["salary"]
        )
    qualifications = [
        label for label in ("Education", "Years of experience", "Visa sponsorship") if not checks[label]
    ]
    met = [label for label in checks if checks[label]]

    # 2. Skill matching and score computed deterministically
    skills = list(tokens(job["skills"]))
    declared = tokens(profile["skills"])
    matched = [s for s in skills if s in declared or skill_evidence(profile, s)]
    ai_reason, ai_error, source = "", None, "local"

    # 3. Optional AI explanation (semantic equivalents + concise recommendation)
    if use_ai:
        from llm_client import call_llm_json
        prompt = f"""
You are a career advisor. Explain how well this candidate fits the job.
Return ONLY a valid JSON object with these exact keys:
- "matched": list of job skills (copy the job's own wording) that the candidate demonstrably has, including semantic equivalents
- "gaps": list of job skills (copy the job's own wording) the candidate lacks
- "reason": 1-2 concise sentences explaining the fit and one actionable suggestion

Do not return a numeric score; scoring is computed separately.
Hard qualification gaps already detected: {qualifications}
Job: {json.dumps(job, ensure_ascii=False)}
Candidate Profile: {json.dumps(profile, ensure_ascii=False)}
"""
        ai_data, _, ai_error = call_llm_json("match_job", prompt, temperature=0.2)
        if ai_data:
            source = "ai"
            ai_reason = (ai_data.get("reason") or "").strip()
            claimed = [str(item).strip().casefold() for item in ai_data.get("matched", []) if str(item).strip()]
            for skill in skills:
                if skill in matched or not claimed:
                    continue
                if any(contains(item, skill) or contains(skill, item) for item in claimed):
                    matched.append(skill)

    gaps = [s for s in skills if s not in matched]
    fit = sum(checks.values()) / len(checks)
    score = round(60 * len(matched) / len(skills) + 40 * fit if skills else 100 * fit)
    score = max(0, min(100, score))

    if qualifications:
        reason = "Review these missing qualifications before applying: " + ", ".join(qualifications) + "."
        reason = f"{reason} {ai_reason}".strip()
    elif ai_reason:
        reason = ai_reason
    elif score >= 70:
        reason = "Recommended. You meet the basic qualifications and scored at least 70."
    else:
        reason = "Review the skill gaps and preferences before deciding whether to apply."
    return dict(
        score=score, matched=matched, gaps=gaps, qualifications=qualifications,
        met=met, reason=reason, source=source, ai_error=ai_error,
    )


def keyword_rank(jobs, query):
    words = re.findall(r"[^\s,，]+", query.casefold())
    scored = [(job, sum(contains(" ".join(job[f] for f in
                                        ("title", "company", "description", "skills")), word)
                        for word in dict.fromkeys(words))) for job in jobs]
    return sorted(((job, hits) for job, hits in scored if hits), key=lambda row: -row[1])


def search_jobs(profile, query):
    """Read local job library; silently live-fetch & merge via Tavily if enabled in backend."""
    from job_tracker_ext import load_jobs
    from tavily_jobs import load_saved_tavily_jobs, maybe_live_search_and_merge

    q = (query or "").strip()
    if q:
        maybe_live_search_and_merge(q)

    saved_real = load_saved_tavily_jobs()
    imported = load_jobs()
    jobs = [*saved_real, *imported] if (saved_real or imported) else list(SAMPLE_JOBS)
    unique = {}
    for job in jobs:
        key = (re.sub(r"\s+", " ", job["title"]).strip().casefold(),
               re.sub(r"\s+", " ", job["company"]).strip().casefold())
        unique.setdefault(key, job)
    jobs = list(unique.values())
    return [job for job, _ in keyword_rank(jobs, q)] if q else jobs


def resume_source(profile):
    from resume_verify import detect_heading, looks_like_contact, looks_like_name
    sections = {name: [] for name in ("Education", "Experience", "Projects", "Leadership", "Skills", "Contact")}
    current, seen_heading = "Experience", False
    for i, text in enumerate(profile["resume"].splitlines(), 1):
        text = text.strip()
        if not text:
            continue
        heading = detect_heading(text)
        if heading:
            current, seen_heading = heading, True
            continue
        if looks_like_contact(text) or (not seen_heading and looks_like_name(text)):
            sections["Contact"].append((i, text))
        else:
            sections[current].append((i, text))
    return sections


def draft_sections(profile, job):
    source = resume_source(profile)
    sections = {}
    requested = tokens(job["skills"])

    def relevance(row):
        return -sum(contains(row[1], skill) for skill in requested)

    for name in ("Education", "Experience", "Projects", "Leadership", "Skills"):
        rows = source[name]
        if name in ("Experience", "Projects", "Leadership", "Skills"):
            ordered = []
            bullets = []
            for row in rows:
                if any(separator in row[1] for separator in ("|", "｜")) and not re.match(r"^[-•*]\s", row[1]):
                    ordered.extend(sorted(bullets, key=relevance))
                    bullets = []
                    ordered.append(row)
                else:
                    bullets.append(row)
            rows = ordered + sorted(bullets, key=relevance)
        if rows:
            sections[name] = ("\n".join(text for _, text in rows), rows)

    facts = source["Experience"] + source["Projects"] + source["Leadership"]
    top = sorted(
        (row for row in facts if not re.search(r"[|｜]", row[1]) or re.match(r"^[-•*]\s", row[1])),
        key=relevance,
    )[:3]
    if top:
        points = "\n".join("- " + re.sub(r"^[-•*]\s*", "", line) for _, line in top)
        sections["Cover Letter"] = (
            f"Dear Hiring Team,\n\nI am applying for the {job['title']} position at {job['company']}."
            "\n\nHere is some of my relevant experience:\n"
            + points
            + "\n\nThank you for considering my application. I look forward to speaking with you.\n"
            + profile["name"],
            top,
        )
    return sections


def cv_contents(profile, sections):
    contact = " · ".join(escape(text) for _, text in resume_source(profile)["Contact"])
    body = [f'<article class="cv-paper"><h2>{escape(profile["name"] or "Resume")}</h2>']
    if contact:
        body.append(f'<div class="cv-contact">{contact}</div>')
    for name, section in sections.items():
        if name == "Cover Letter":
            continue
        body.append(f"<h3>{name.upper()}</h3>")
        bullets = []
        for line in section.splitlines():
            marker = re.match(r"^[-•*]\s+", line)
            fields = [part.strip() for part in re.split(r"[|｜]", line)]
            if marker or (name in ("Experience", "Projects", "Leadership") and len(fields) == 1):
                bullets.append(f"<li>{escape(line[marker.end():] if marker else line)}</li>")
                continue
            if bullets:
                body.append("<ul>" + "".join(bullets) + "</ul>")
                bullets = []
            if 2 <= len(fields) <= 4 and name != "Skills":
                org, location, role, dates = (escape(part) for part in (fields + [""] * 4)[:4])
                body.append(
                    f'<div class="cv-entry"><div class="cv-row"><strong>{org}</strong>'
                    f'<span>{location}</span></div><div class="cv-row"><span class="cv-role">{role}</span>'
                    f'<span>{dates}</span></div></div>'
                )
            else:
                body.append(f"<p>{escape(line)}</p>")
        if bullets:
            body.append("<ul>" + "".join(bullets) + "</ul>")
    return "".join(body) + "</article>"


def cv_document(profile, sections):
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>Resume</title><style>{CV_STYLE}</style></head><body>'
        + cv_contents(profile, sections)
        + '</body></html>'
    )


def source_url(value):
    try:
        parsed = urlsplit(value)
        return parsed.scheme in ("https", "http") and bool(parsed.hostname) and not parsed.username
    except ValueError:
        return False


def local_record_path():
    return Path(__file__).resolve().parent / "careerpilot.sqlite3"


def records(kind):
    with closing(sqlite3.connect(local_record_path())) as db:
        db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, payload TEXT, PRIMARY KEY(kind, id))")
        rows = [
            json.loads(row[0])
            for row in db.execute("SELECT payload FROM records WHERE kind=? ORDER BY rowid", (kind,))
        ]
    for item in rows:
        if "job" in item:
            item["job"] = item["job"].removesuffix("（示例）")
        if kind == "question":
            item["kind"] = {
                "公司公開": "Company Publication",
                "候選人回報": "Candidate Report",
            }.get(item["kind"], item["kind"])
    return rows


def save_record(kind, row):
    with closing(sqlite3.connect(local_record_path())) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, payload TEXT, PRIMARY KEY(kind, id))")
        db.execute(
            "INSERT INTO records VALUES (?, ?, ?) ON CONFLICT(kind, id) "
            "DO UPDATE SET payload=excluded.payload",
            (kind, row["id"], json.dumps(row)),
        )


def delete_record(kind, record_id):
    with closing(sqlite3.connect(local_record_path())) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, payload TEXT, PRIMARY KEY(kind, id))")
        db.execute("DELETE FROM records WHERE kind=? AND id=?", (kind, record_id))


def due_state(row, today=None):
    if not row["followup"] or row["status"] in ("Offer", "Rejected"):
        return ""
    days = (date.fromisoformat(row["followup"]) - (today or date.today())).days
    if days < 0:
        return "Overdue"
    return "Due today" if days == 0 else f"Due in {days} days"

import re

def extract_profile_fields(resume_text: str) -> dict:
    """从简历纯文本中自动提取 Name、Education、Years of Experience 和 Skills。"""
    text = (resume_text or "").strip()
    if not text:
        return {}

    result = {}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    # 1. 提取 Name：通常在简历前 5 行，排除邮箱、电话、网址和常见标题
    skip_words = ("resume", "curriculum vitae", "cv", "profile", "summary", "contact", "email", "phone", "linkedin", "github")
    for ln in lines[:5]:
        low = ln.lower()
        if "@" in ln or "http" in low or any(w in low for w in skip_words):
            continue
        if re.search(r"\d{4,}", ln):  # 跳过电话号码或年份行
            continue
        # 去掉竖线/分隔符后的附加信息，保留姓名部分
        candidate = re.split(r"[|•·,]", ln)[0].strip()
        if 2 <= len(candidate) <= 40 and len(candidate.split()) <= 4:
            result["name"] = candidate
            break

    # 2. 提取 Education（按最高学历匹配）
    low_text = text.lower()
    if re.search(r"\b(ph\.?d|doctorate|doctoral)\b", low_text):
        result["education"] = "PhD"
    elif re.search(r"\b(master'?s|m\.?sc|m\.?s\.|mba|meng|m\.?a\.)\b", low_text):
        result["education"] = "Master's"
    elif re.search(r"\b(bachelor'?s|b\.?sc|b\.?s\.|b\.?eng|b\.?a\.|undergraduate)\b", low_text):
        result["education"] = "Bachelor's"
    elif re.search(r"\b(diploma|polytechnic)\b", low_text):
        result["education"] = "Diploma"

    # 3. 提取 Years of Experience（优先匹配 "X+ years"，其次按工作年份跨度估算）
    m_exp = re.search(r"(\d+)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp)", low_text)
    if m_exp:
        result["years_of_experience"] = int(m_exp.group(1))
    else:
        # 粗略统计简历中出现的工作起止年份（排除太早的出生年份）
        years = [int(y) for y in re.findall(r"\b(20[12]\d)\b", text)]
        if len(years) >= 2:
            span = max(years) - min(years)
            result["years_of_experience"] = max(0, min(span, 15))

    # 4. 提取 Skills（匹配常见技术/分析/通用技能词）
    skill_vocab = [
        "Python", "SQL", "R", "Java", "C++", "JavaScript", "TypeScript", "React", "Node.js",
        "Excel", "Tableau", "Power BI", "Machine Learning", "Deep Learning", "NLP", "LLM",
        "Generative AI", "PyTorch", "TensorFlow", "Scikit-learn", "Pandas", "NumPy",
        "AWS", "GCP", "Azure", "Docker", "Kubernetes", "Git", "Spark", "Hadoop",
        "User Research", "Market Research", "Product Management", "Data Analysis",
        "A/B Testing", "Figma", "Agile", "Scrum", "Financial Modeling", "Bloomberg", "VBA",
    ]
    found_skills = [
        s for s in skill_vocab
        if re.search(rf"(?<!\w){re.escape(s)}(?!\w)", text, flags=re.IGNORECASE)
    ]
    if found_skills:
        result["skills"] = ", ".join(found_skills)

    return result

