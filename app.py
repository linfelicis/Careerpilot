import re
import time
from datetime import date
from html import escape
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

import streamlit as st
import streamlit.components.v1 as components

from interview_ai import (
    evaluate_star_answer, generate_ai_questions, get_sourced_questions_for_job,
    import_questions, mock_attempts, save_mock_attempt,
)
from job_tracker_ext import (
    APPLY_CHANNELS, has_applied, load_jobs, reminder_days, save_setting,
    stale_applications, submit_application_for, update_application_status,
)
from llm_client import has_api_key, transcribe_audio
from resume_verify import (
    draft_sections_ai, entries_to_resume, load_profile, save_profile, verify_draft_lines,
)
from services import (
    DEGREES, DEMO_PROFILE, LEGACY_DEGREES, STATUSES, cv_document, due_state,
    extract_profile_fields, keyword_rank, match_job, records, save_record,
    search_jobs, source_url, tokens,
)
from telemetry import log_event
from ui_extensions import (
    BOARD_STYLE, collect_entries, delete_question, edit_question, entries_editor,
    import_job_panel, reload_entries,
)

try:
    from streamlit_sortables import sort_items
except ImportError:
    sort_items = None

st.set_page_config(page_title="CareerPilot AI", page_icon="💼", layout="wide")
st.markdown("""
<style>
:root{--ink:#111a30;--muted:#586b86;--line:#e1e7f0;--violet:#5142e8;--wash:#f5f7f9}
[data-testid="stSidebar"] [data-testid="stElementContainer"]:has(.stButton){width:100%}
.stApp{background:var(--wash);color:var(--ink)}
[data-testid="stHeader"]{background:transparent}
[data-testid="stSidebar"]{background:#fff;border-right:1px solid #edf0f6}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-inline:1rem}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.4rem}
.cp-brand{color:var(--ink);font-size:1.48rem;font-weight:780;padding:.2rem .75rem .75rem}
[data-testid="stSidebar"] .stButton button{
  justify-content:flex-start!important;text-align:left!important;background:#fff!important;color:#40516b!important;
  border:1px solid transparent!important;border-radius:13px!important;min-height:2.9rem;
  padding:.55rem 1.55rem .55rem .75rem;box-shadow:none!important;position:relative;font-weight:600;display:block!important}
[data-testid="stSidebar"] .stButton button [data-testid="stMarkdownContainer"]{
  position:absolute!important;left:2.45rem;right:1.55rem;top:50%;transform:translateY(-50%);
  width:auto!important;text-align:left!important}
[data-testid="stSidebar"] .stButton button p{
  font-size:1.02rem;line-height:1.23;text-align:left!important;
  overflow-wrap:normal!important;word-break:normal!important}
[data-testid="stSidebar"] .stButton button [data-testid="stIconMaterial"]{
  position:absolute!important;left:.75rem;top:50%;transform:translateY(-50%);
  width:1.25rem;text-align:left;color:#788ca8}
[data-testid="stSidebar"] .stButton button:hover{background:#f5f6fd!important;color:#4336ca!important}
[data-testid="stSidebar"] .stButton button:focus-visible{outline:2px solid #5142e8!important;outline-offset:2px}
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"]{
  background:#eef1ff!important;color:#4033cb!important;border-color:#dfe5ff!important;font-weight:750}
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] [data-testid="stIconMaterial"]{color:#5142e8}
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"]::after{
  content:"";width:.46rem;height:.46rem;border-radius:50%;background:#5142e8;
  position:absolute;right:.65rem;top:calc(50% - .23rem)}
.block-container{max-width:1590px;padding:2.2rem clamp(1rem,3vw,2.6rem) 4rem}
h1,h2,h3{color:var(--ink);letter-spacing:-.035em}
h1{font-size:clamp(2rem,3vw,3.1rem);font-weight:780}
h2,h3{font-weight:730}
[data-testid="stCaptionContainer"]{color:var(--muted)}
[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stExpander"] details{
background:white;border-color:var(--line)!important;border-radius:20px!important}
.st-key-workspace_header,.st-key-profile_panel,.st-key-jobs_panel{
background:#fff;border:1px solid var(--line);border-radius:21px;padding:clamp(1rem,2vw,1.7rem);
box-shadow:0 3px 13px #1e2c4b08}
.st-key-workspace_header{background:linear-gradient(110deg,#fff 60%,#f1f0ff);margin-bottom:.55rem}
.st-key-workspace_header h1{padding-top:.3rem;padding-bottom:.1rem}
[data-testid="stForm"],[data-testid="stMetric"]{
  background:#fff;border:1px solid var(--line);border-radius:16px;padding:1rem}
[data-testid="stProgress"] [role="progressbar"]>div{background:#5142e8}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{color:#4336ca;font-weight:700}
[data-testid="stTabs"] [data-baseweb="tab-highlight"]{background:#5142e8}
button[data-testid="stBaseButton-secondary"]{background:#fff;border-color:#dce4ef;color:#374865}
button[data-testid="stBaseButton-secondary"]:hover{border-color:#8c80f2;color:#4336ca;background:#f7f6ff}
[data-baseweb="input"]:focus-within,[data-baseweb="select"]:focus-within>div,
[data-baseweb="textarea"]:focus-within{border-color:#7467ef!important}
.st-key-context_panel{overflow:hidden}
.st-key-profile_panel [data-testid="stFileUploaderDropzone"]{
background:#f6f8fb;border:2px dashed #dce4ef;border-radius:16px;padding:1rem}
[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="textarea"]{
background:#f6f8fb!important;border-color:var(--line)!important;border-radius:12px!important}
.stButton button,.stDownloadButton button,.stLinkButton a{border-radius:12px;font-weight:650;min-height:2.55rem}
button[kind="primary"],button[data-testid="stBaseButton-primary"]{
background:linear-gradient(110deg,#4f43e6,#7839e8)!important;color:#fff!important;border:0!important}
.cp-tag,.cp-score{display:inline-block;border-radius:999px;padding:.28rem .65rem;
font-size:.77rem;font-weight:700;background:#eeefff;color:#4639d5}
.cp-context{background:linear-gradient(140deg,#11172c,#221d4c 75%,#1e2746);color:#eef1ff;
border-radius:21px;padding:1.35rem 1.45rem}
.cp-context-header,.cp-context-footer{display:flex;gap:.6rem;justify-content:space-between;
align-items:center;flex-wrap:wrap;color:#bdc8ff;font-size:.84rem;font-weight:670}
.cp-context-header span:last-child{background:#ffffff15;padding:.22rem .55rem;border-radius:8px}
.cp-context p{margin:.95rem 0;line-height:1.65}.cp-context strong{color:#d8ddff}
.cp-context-footer{border-top:1px solid #ffffff22;padding-top:.75rem}
.cp-job-top{display:flex;align-items:flex-start;gap:.7rem}
.cp-job-icon{flex:none;width:37px;height:37px;display:grid;place-items:center;border-radius:11px;
background:#e9e8ff;color:#4436cd;font-weight:800}
.cp-job-info{flex:1;min-width:0;overflow-wrap:anywhere}
.cp-job-info strong{display:block;color:var(--ink)}.cp-job-info small{color:var(--muted)}
.cp-score{white-space:nowrap}.cp-score.high{background:#e6fbf2;color:#067455}
.st-key-application_pipeline h3,.st-key-followup_reminders h3{
  padding-block:0!important;margin:0!important;font-size:1.35rem!important;line-height:1.2!important}
.st-key-resume_exports{padding-inline-start:calc(1rem + 1px)}
.cp-pipeline{display:grid;gap:.52rem;padding-bottom:.7rem}
.cp-stage{display:grid;grid-template-columns:minmax(4.3rem,auto) 1fr minmax(1.3rem,auto);
  align-items:center;gap:.65rem;color:var(--ink);font-size:.91rem}
.cp-bar{height:.46rem;border-radius:99px;background:#edf0fc;overflow:hidden}
.cp-bar i{display:block;height:100%;background:#6556ec;border-radius:99px}
.cp-tags{display:flex;flex-wrap:wrap;gap:.35rem;margin-top:.65rem}
.cp-tag{border-radius:7px;background:#eff3f8;color:#344861;font-weight:600}
.cp-tag.visa{background:#eeefff;color:#4436cd}
@media(max-width:700px){.block-container{padding-top:1.3rem}.cp-job-top{flex-wrap:wrap}}
</style>
""", unsafe_allow_html=True)

components.html("""
<script>
(function () {
  const win = window.parent;
  const doc = win.document;
  if (!doc.body) return;
  if (win.__cpBackToTop) { win.__cpBackToTop.refresh(); return; }
  const btn = doc.createElement("button");
  btn.id = "cp-back-to-top";
  btn.type = "button";
  btn.setAttribute("aria-label", "Back to top");
  btn.textContent = "↑";
  btn.style.cssText = "position:fixed;right:1.5rem;bottom:1.5rem;z-index:1000000;"
    + "width:2.8rem;height:2.8rem;border-radius:50%;border:1px solid #e1e7f0;"
    + "background:#fff;color:#5142e8;font-size:1.2rem;font-weight:700;line-height:1;"
    + "align-items:center;justify-content:center;cursor:pointer;display:none;"
    + "box-shadow:0 8px 20px rgba(17,26,48,.18);transition:transform .15s ease;";
  btn.addEventListener("mouseenter", function () { btn.style.transform = "translateY(-2px)"; });
  btn.addEventListener("mouseleave", function () { btn.style.transform = ""; });
  function scroller() {
    return doc.querySelector('main[data-testid="stMain"]')
      || doc.querySelector('[data-testid="stMain"]')
      || doc.querySelector('[data-testid="stAppViewContainer"]');
  }
  function scrollTop() {
    const el = scroller();
    if (el && el.scrollTop) return el.scrollTop;
    return win.scrollY || doc.documentElement.scrollTop || doc.body.scrollTop || 0;
  }
  function refresh() {
    btn.style.display = scrollTop() > 240 ? "flex" : "none";
  }
  btn.addEventListener("click", function () {
    const el = scroller();
    if (el) el.scrollTo({ top: 0, behavior: "smooth" });
    win.scrollTo({ top: 0, behavior: "smooth" });
    refresh();
  });
  doc.addEventListener("scroll", refresh, true);
  doc.body.appendChild(btn);
  refresh();
  win.__cpBackToTop = { refresh: refresh };
})();
</script>
""", height=0)

PAGES = ("Application Tracker", "Job Discovery", "Job Matching", "CV Tailoring", "Interview Preparation")
NAV_ICONS = ("dashboard", "search", "auto_awesome", "description", "forum")
today = date.today()
state = st.session_state
state.setdefault("nav", PAGES[0])
if state.get("interface_version") != "en":
    state.interface_version = "en"
    profile = state.setdefault("profile", dict(DEMO_PROFILE))
    if profile["degree"] in LEGACY_DEGREES:
        profile["degree"] = DEGREES[LEGACY_DEGREES.index(profile["degree"])]
    old_demo_resume = "訪談 8 位同學，整理工具使用需求，並用 Figma 製作原型。\n使用 Python 清理活動調查資料，整理結果供小組討論。"
    if profile["resume"] == old_demo_resume:
        profile["resume"] = DEMO_PROFILE["resume"]
        state.pop("edit_resume", None)
    if profile["interests"] == "生成式 AI":
        profile["interests"] = DEMO_PROFILE["interests"]
        state.pop("edit_interests", None)
    for key in ("edit_degree", "jobs", "last_job_query"):
        state.pop(key, None)
profile_state = state.setdefault("profile", dict(DEMO_PROFILE))
saved_profile = load_profile()
if saved_profile:
    profile_state.update({k: v for k, v in saved_profile.items() if k not in ("id", "saved_at")})
state.setdefault("edit_entries", profile_state.get("entries", []))
if "jobs" not in state:
    state.jobs = search_jobs(profile_state, "")
state.setdefault("selected", "")


def job_label(job):
    return f"{job['title']} · {job['company']}"


def query_relevance(job, query):
    words = [word for word in re.split(r"[\s,，]+", (query or "").casefold()) if word]
    if not words:
        return 0
    title = job["title"].casefold()
    skills = job["skills"].casefold()
    text = f"{job['company']} {job['description']}".casefold()
    score = sum(6 * (word in title) + 3 * (word in skills) + (word in text) for word in words)
    if all(word in title for word in words):
        score += 5
    if " ".join(words) in title:
        score += 5
    return score


def choose_job():
    options = {job_label(job): job for job in state.jobs}
    if not options:
        st.info("Search for a job in Job Discovery first.")
        return None
    if state.selected not in options:
        state.selected = next(iter(options))
    label = st.selectbox("Select a job", list(options), index=list(options).index(state.selected))
    state.selected = label
    return options[label]


def navigate(page, job=None):
    if job:
        state.selected = job_label(job)
        if page == "Application Tracker":
            state.tracker_target = state.selected
    state.nav = page


def read_resume(upload):
    if upload.size > 10 * 1024 * 1024:
        raise ValueError("Choose a file under 10 MB.")
    if upload.name.lower().endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(upload).pages)
    if upload.name.lower().endswith(".docx"):
        with ZipFile(upload) as archive:
            item = archive.getinfo("word/document.xml")
            if item.file_size > 10 * 1024 * 1024:
                raise ValueError("The DOCX document is too large.")
            root = ElementTree.fromstring(archive.read(item))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        return "\n".join("".join(t.text or "" for t in p.findall(".//w:t", ns))
                         for p in root.findall(".//w:p", ns))
    return upload.getvalue().decode("utf-8-sig")


def load_demo_profile():
    state.profile = dict(DEMO_PROFILE)
    for field, value in DEMO_PROFILE.items():
        state[f"edit_{field}"] = value
    reload_entries(DEMO_PROFILE["resume"])


def edit_profile():
    with st.container(key="profile_panel"):
        st.subheader("Profile and Resume")
        st.caption("Your preferences update the search criteria and match scores.")
        st.divider()
        title, action = st.columns([3, 2], vertical_alignment="center")
        title.markdown("**Upload Resume**")
        action.button("Load Sample Resume", on_click=load_demo_profile, use_container_width=True)
        upload = st.file_uploader("Upload a PDF, DOCX, or TXT file (up to 10 MB)",
                                  type=["pdf", "docx", "txt"], label_visibility="collapsed")
        st.caption("PDF, DOCX, or TXT, up to 10 MB.")
        if st.button("Read Resume", type="primary", disabled=upload is None):
            try:
                resume = read_resume(upload).strip()
                if resume:
                    state.edit_resume = resume
                    state.parsed_resume_snapshot = resume
                    reload_entries(resume)

                    # 自动提取并刷新下方表单字段
                    extracted = extract_profile_fields(resume)
                    if "name" in extracted:
                        state.edit_name = extracted["name"]
                    if "education" in extracted and extracted["education"] in DEGREES:
                        state.edit_degree = extracted["education"]
                    if "years_of_experience" in extracted:
                        state.edit_years = extracted["years_of_experience"]
                    if "skills" in extracted:
                        state.edit_skills = extracted["skills"]
                else:
                    st.warning("No text found. For a scanned PDF, extract the text with OCR and paste it below.")
            except Exception:
                st.error("Could not read this file. Check the format, or paste the resume text below.")
        
        st.divider()
        for field, value in state.profile.items():
            state.setdefault(f"edit_{field}", value)
        a, b, c = st.columns(3)
        name = a.text_input("Name", key="edit_name")
        degree = b.selectbox("Education", DEGREES, key="edit_degree")
        years = c.number_input("Years of Experience", min_value=0, key="edit_years")
        a, b = st.columns(2)
        target = a.text_input("Target Role", key="edit_target")
        location = b.text_input("Location", key="edit_location")
        a, b = st.columns([1, 2])
        currency = a.text_input("Salary Currency", max_chars=3, key="edit_currency")
        salary = b.number_input("Minimum Monthly Salary (0 for no minimum)", min_value=0, key="edit_salary")
        visa = st.toggle("Requires Visa Sponsorship", key="edit_needs_visa")
        skills = st.text_input("Skills (comma-separated)", key="edit_skills")
        interests = st.text_input("Interests (comma-separated)", key="edit_interests")
        st.divider()
        entries_editor()
        with st.expander("Edit Resume Text"):
            resume = st.text_area("Resume Text (one entry per line)", key="edit_resume", height=140)
            if st.button("Re-parse Resume Text"):
                reload_entries(resume)
                st.rerun()
    entries = collect_entries()
    final_resume = entries_to_resume(entries) if entries else resume
    state.profile = dict(name=name.strip(), degree=degree, years=years, target=target.strip(),
                         location=location.strip(), needs_visa=visa, currency=currency.upper().strip(),
                         salary=salary, skills=skills, interests=interests,
                         resume=final_resume, entries=entries)
    if st.button("Confirm Profile", use_container_width=True):
        orig_lines = [l.strip() for l in state.get("parsed_resume_snapshot", "").splitlines() if l.strip()]
        curr_lines = [l.strip() for l in final_resume.splitlines() if l.strip()]
        modified_entries = sum(1 for l in curr_lines if l not in orig_lines) if orig_lines else 0
        log_event("profile_confirmed", {"modified_entries": modified_entries,
                                        "entry_count": len(entries),
                                        "confirmed_entries": sum(1 for e in entries if e["confirmed"])})
        save_profile(state.profile)
        st.success(f"Profile confirmed and saved ({len(entries)} entries, {modified_entries} edited).")


def search_context(profile):
    name = escape(profile["name"] or "Candidate")
    location = escape(profile["location"] or "any location")
    target = escape(profile["target"] or "any role")
    salary = (f'{escape(profile["currency"])} {profile["salary"]:,}+'
              if profile["salary"] else "Any")
    visa = "Visa sponsorship required" if profile["needs_visa"] else "Visa sponsorship optional"
    st.markdown(f"""
    <div class="cp-context">
      <div class="cp-context-header"><span>Search Preferences</span>
        <span>{escape(profile["degree"])} · {profile["years"]} years of experience</span></div>
      <p>Searching for <strong>{target}</strong> in <strong>{location}</strong> for <strong>{name}</strong>.
        Minimum monthly salary <strong>{salary}</strong>. {visa}.</p>
      <div class="cp-context-footer"><span>Skill Keywords</span>
        <span>{len(tokens(profile["skills"]))}</span></div>
    </div>
    """, unsafe_allow_html=True)


def job_card(job, result):
    with st.container(border=True):
        title, company, location = (escape(job[field]) for field in ("title", "company", "location"))
        number = result["score"]
        color = " high" if number >= 70 and not result["qualifications"] else ""
        sponsor = "Visa sponsorship available" if job["sponsor"] else "Visa sponsorship not listed"
        skills = " · ".join(part.strip() for part in re.split(r"[,，\n]", job["skills"]) if part.strip())
        skill_tag = f'<span class="cp-tag">{escape(skills)}</span>' if skills else ""
        st.markdown(f"""
        <div class="cp-job-top"><span class="cp-job-icon" aria-hidden="true">{escape(job["company"][:1])}</span>
          <div class="cp-job-info"><strong>{title}</strong><small>{company} · {location}</small></div>
          <span class="cp-score{color}">{number}% Match</span></div>
        <div class="cp-tags"><span class="cp-tag">{escape(job["currency"])} {job["salary"]:,}/month</span>
          <span class="cp-tag visa">{sponsor}</span>{skill_tag}</div>
        """, unsafe_allow_html=True)
        with st.expander("Job Description"):
            st.write(job["description"])
            if job["url"]:
                st.link_button("View Job Posting", job["url"])
        st.button("View Match", key=f"view_{job_label(job)}", use_container_width=True,
                  on_click=navigate, args=("Job Matching", job))


def discovery():
    with st.container(key="workspace_header"):
        left, right = st.columns([3, 2], vertical_alignment="center")
        with left:
            st.title("Job Discovery")
            st.caption("Explore roles based on your experience and preferences.")
        with right:
            refresh = st.button("Search Jobs", type="primary", use_container_width=True)
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        edit_profile()
    with right:
        profile = state.profile
        with st.container(key="context_panel"):
            search_context(profile)
        import_job_panel(job_label)
        with st.container(key="jobs_panel"):
            st.subheader("Recommended Jobs")
            st.caption("Ranked by search relevance, qualifications, and preferences.")
            query = st.text_input("Search jobs, companies, or skills")
            t0 = time.perf_counter()
            if refresh or state.get("last_job_query") != query:
                state.discovery_results = search_jobs(profile, query)
                by_label = {job_label(job): job for job in [*state.jobs, *state.discovery_results]}
                state.jobs = list(by_label.values())
                state.last_job_query = query
                state.discovery_page = 1
                log_event("jobs_ranked", {
                    "query": query,
                    "job_count": len(state.discovery_results),
                    "latency_ms": round((time.perf_counter() - t0) * 1000),
                })
            available = list({job_label(job): job for job in state.discovery_results}.values())
            st.caption(f"{len(load_jobs())} imported listing(s) in your job library.")
            ranked = [(match_job(job, profile), job) for job in available]
            ranked.sort(key=lambda row: (
                -query_relevance(row[1], query),
                bool(row[0]["qualifications"]),
                -row[0]["score"],
                -sum(1 for term in [*tokens(profile["interests"]), profile["target"].casefold()]
                     if term and term in (row[1]["title"] + " " + row[1]["description"]).casefold()),
            ))
            if not ranked:
                st.info("No jobs match your search.")
            else:
                page_size = 8
                total_pages = max(1, -(-len(ranked) // page_size))
                page = min(max(1, state.get("discovery_page", 1)), total_pages)
                start = (page - 1) * page_size
                end = min(start + page_size, len(ranked))
                label = f" for “{query.strip()}”" if query.strip() else ""
                st.caption(f"Showing {start + 1}–{end} of {len(ranked)} result(s){label}.")
                for result, job in ranked[start:end]:
                    job_card(job, result)
                if total_pages > 1:
                    prev_col, info_col, next_col = st.columns([1, 2, 1], vertical_alignment="center")
                    if prev_col.button("Previous", key="discovery_prev", disabled=page == 1,
                                       use_container_width=True):
                        state.discovery_page = page - 1
                        st.rerun()
                    info_col.markdown(
                        f"<div style='text-align:center'>Page {page} of {total_pages}</div>",
                        unsafe_allow_html=True)
                    if next_col.button("Next", key="discovery_next", disabled=page == total_pages,
                                       use_container_width=True):
                        state.discovery_page = page + 1
                        st.rerun()


def workspace_header(title, description):
    with st.container(key="workspace_header"):
        st.title(title)
        st.caption(description)


def matching():
    workspace_header("Job Matching", "Compare your resume with the job requirements.")
    job = choose_job()
    if job is None:
        return
    cache_key = (job_label(job), state.profile["resume"], state.profile["skills"],
                 state.profile["degree"], state.profile["years"], state.profile["needs_visa"])
    if state.get("match_cache_key") != cache_key:
        with st.spinner("Analyzing match with AI..."):
            state.match_cache_result = match_job(job, state.profile, use_ai=True)
            state.match_cache_key = cache_key
    result = state.match_cache_result
    if result.get("ai_error"):
        st.warning("AI scoring is unavailable right now, so this score comes from the rule-based match.")
    a, b = st.columns([1, 3])
    a.metric("Match Score", f"{result['score']} / 100")
    b.info(result["reason"])
    st.progress(result["score"])
    st.caption("The score is calculated from your profile and the job requirements; AI only explains it.")
    a, b, c = st.columns(3)
    a.subheader("Matched Requirements")
    a.write(", ".join(result["matched"] + result["met"]) or "None")
    b.subheader("Skill Gaps")
    b.write(", ".join(result["gaps"]) or "None")
    c.subheader("Missing Qualifications")
    c.write(", ".join(result["qualifications"]) or "None")
    a, b, c = st.columns(3)
    a.button("Tailor Resume", on_click=navigate, args=("CV Tailoring", job))
    b.button("Prepare for Interview", on_click=navigate, args=("Interview Preparation", job))
    c.button("Track This Job", on_click=navigate, args=("Application Tracker", job))
    with st.expander("Keyword Search Baseline"):
        query = st.text_input("Baseline Keywords", state.profile["target"], key="baseline")
        rows = keyword_rank(state.jobs, query)
        if rows:
            for candidate, hits in rows[:10]:
                st.text(f"{job_label(candidate)} · {hits} keyword matches")
        else:
            st.caption("No keyword matches.")
        st.caption("Separate keywords with spaces or commas. Results are ranked by match count.")


def tailoring():
    workspace_header("CV Tailoring", "Review, verify facts, and export your tailored resume.")
    job = choose_job()
    if job is None:
        return

    cache_key = (job_label(job), state.profile["resume"], state.profile["skills"], state.profile["name"])
    col_info, col_btn = st.columns([3, 1], vertical_alignment="center")
    regen = col_btn.button("Regenerate with AI", use_container_width=True)

    if regen or state.get("tailor_cache_key") != cache_key:
        with st.spinner("Generating tailored resume & verifying claims..."):
            drafts, meta = draft_sections_ai(state.profile, job)
            state.tailor_cache_key = cache_key
            state.tailor_drafts = drafts
            state.tailor_meta = meta
            state.tailor_flagged_logged = False
            state.saved_drafts = {name: text for name, (text, _) in drafts.items()}
            state.saved_approved = {name: True for name in drafts}

    drafts = state.get("tailor_drafts", {})
    meta = state.get("tailor_meta", {})

    if not drafts:
        st.info("Add a resume in Job Discovery to enable export.")
        st.download_button("Download Resume", b"", "resume.html", "text/html", disabled=True)
        return

    if meta.get("error"):
        st.warning(f"{meta['error']} Automatically switched to the local fallback version.")

    col_info.caption(
        f"Mode: {'AI Tailored' if meta.get('source') == 'ai' else 'Local Fallback'} · "
        f"JD Skill Coverage: Original {meta.get('base_cov', 0)*100:.0f}% → Tailored {meta.get('tailored_cov', 0)*100:.0f}%"
    )

    with st.expander("Resume Formatting Guide"):
        st.caption("Put Contact, Education, Experience, Leadership, and Skills headings on separate lines. "
                   "Separate organization, location, role or degree, and dates with pipes (|). Start bullets with '- '.")

    saved_drafts = state.setdefault("saved_drafts", {name: text for name, (text, _) in drafts.items()})
    saved_approved = state.setdefault("saved_approved", {name: True for name in drafts})

    with st.form("tailor_edit_form"):
        edited_inputs = {}
        approved_inputs = {}
        for name, (orig_draft, evidence) in drafts.items():
            with st.expander(name, expanded=(name == "Experience")):
                edited_inputs[name] = st.text_area(
                    f"Edit {name}", value=saved_drafts.get(name, orig_draft), height=150,
                )
                approved_inputs[name] = st.checkbox(
                    "Include this section", value=saved_approved.get(name, True), key=f"tailor_chk_{name}",
                )
                st.caption("Source Text:")
                for line_no, text in evidence:
                    st.text(f"Line {line_no} · {text}")

        if st.form_submit_button("Save & Verify Changes", type="primary"):
            state.saved_drafts = edited_inputs
            state.saved_approved = approved_inputs
            state.tailor_flagged_logged = False
            st.success("Changes saved and verified.")

    selected_sections = {}
    flagged_total = 0
    edited_lines_total = 0

    for name, (orig_draft, _) in drafts.items():
        if not state.saved_approved.get(name, False):
            continue
        curr_text = state.saved_drafts.get(name, orig_draft)
        checks = verify_draft_lines(curr_text, state.profile, section_name=name, job=job)
        flagged = [c for c in checks if not c["supported"]]

        if flagged:
            st.error(f"[{name}] {len(flagged)} unsupported line(s) found (highlighted below; export blocked by default):")
            for item in flagged:
                reason_str = "; ".join(item["issues"])
                st.markdown(
                    f'<div style="background:#fff1f2;border-left:4px solid #e11d48;padding:.45rem .7rem;'
                    f'margin:.3rem 0;border-radius:6px;color:#9f1239;font-size:.9rem;">'
                    f'<strong>[Unsupported]</strong> {escape(item["line"])}<br/>'
                    f'<small>Reason: {escape(reason_str)}</small></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.success(f"[{name}] Verification passed.")

        selected_sections[name] = (curr_text, checks)
        flagged_total += len(flagged)
        orig_lines = [l.strip() for l in orig_draft.splitlines() if l.strip()]
        curr_lines = [l.strip() for l in curr_text.splitlines() if l.strip()]
        edited_lines_total += sum(1 for l in curr_lines if l not in orig_lines)

    if flagged_total > 0 and not state.get("tailor_flagged_logged"):
        log_event("claim_flagged", {"job": job_label(job), "flagged_lines": flagged_total})
        state.tailor_flagged_logged = True

    exclude_flagged = False
    if flagged_total > 0:
        st.error(
            f"{flagged_total} unsupported line(s) detected. Export is blocked. "
            "Please edit above and click 'Save & Verify Changes', or check the option below to exclude them."
        )
        exclude_flagged = st.checkbox(
            "Export verified lines only (automatically exclude unsupported lines)", value=False
        )

    export_blocked = (not selected_sections) or (flagged_total > 0 and not exclude_flagged)

    final_sections = {}
    for name, (text, checks) in selected_sections.items():
        if exclude_flagged:
            final_sections[name] = "\n".join(c["line"] for c in checks if c["supported"])
        else:
            final_sections[name] = text

    resume_sections = {k: v for k, v in final_sections.items() if k != "Cover Letter" and v.strip()}
    html_doc = cv_document(state.profile, resume_sections) if resume_sections else ""

    if html_doc and not export_blocked:
        with st.expander("Preview Resume", expanded=False):
            components.html(html_doc, height=520, scrolling=True)

    with st.container(key="resume_exports"):
        downloaded = st.download_button(
            "Download Resume",
            data=html_doc.encode("utf-8") if (html_doc and not export_blocked) else b"",
            file_name="resume.html",
            mime="text/html; charset=utf-8",
            type="primary",
            disabled=export_blocked or not resume_sections,
            help="Click 'Save & Verify Changes' first and resolve or exclude all unsupported lines before exporting.",
        )
        if downloaded:
            log_event("resume_exported", {
                "job": job_label(job),
                "edited_lines": edited_lines_total,
                "excluded_flagged": exclude_flagged,
            })
        if final_sections.get("Cover Letter") and not export_blocked:
            st.download_button(
                "Download Cover Letter",
                data=final_sections["Cover Letter"].encode("utf-8-sig"),
                file_name="cover-letter.txt",
                mime="text/plain; charset=utf-8",
            )

    st.divider()
    st.subheader("Submit Application")
    if has_applied(job_label(job)):
        st.info("You have already submitted an application for this job. Manage it in Application Tracker.")
    else:
        with st.form(f"quick_apply_{job_label(job)}"):
            channel = st.selectbox("Application Channel", APPLY_CHANNELS)
            answers = st.text_area("Additional Screening Answers (optional)", height=80)
            if st.form_submit_button("Confirm & Submit Application", type="primary", disabled=export_blocked):
                resume_plain = "\n\n".join(f"{k}\n{v}" for k, v in resume_sections.items())
                row, err = submit_application_for(
                    job, channel, resume_plain, final_sections.get("Cover Letter", ""), answers
                )
                if err:
                    st.error(err)
                else:
                    st.success(f"Application submitted via {channel}! Receipt ID: {row['receipt']}")
                    st.rerun()


def interview():
    workspace_header("Interview Preparation", "Save sourced interview questions and practice STAR responses.")
    job = choose_job()
    if job is None:
        return
    library, practice = st.tabs(["Sourced Questions", "Mock Interview"])

    with library:
        st.caption("Add real interview questions you collected (for example from Glassdoor). "
                   "Each question needs a source link and a collection date.")
        items = [r for r in records("question") if r["job"] == job_label(job)]
        if not items:
            st.info("No sourced questions for this company yet. Add one below, or use similar-role questions in Mock Interview.")
        for row in items:
            with st.container(border=True):
                if state.get("edit_question") == row["id"]:
                    with st.form("edit_" + row["id"]):
                        question_value = st.text_area("Interview Question", value=row["question"])
                        c1, c2 = st.columns(2)
                        kind_value = c1.selectbox(
                            "Source Type", ["Company Publication", "Candidate Report"],
                            index=0 if row["kind"] == "Company Publication" else 1)
                        collected_value = c2.date_input(
                            "Collected Date", value=date.fromisoformat(row.get("collected_date") or today.isoformat()))
                        url_value = st.text_input("Source URL (http/https)", value=row["url"])
                        if st.form_submit_button("Save Changes", type="primary"):
                            if question_value.strip() and source_url(url_value.strip()):
                                save_record("question", dict(row, question=question_value.strip(), kind=kind_value,
                                                             url=url_value.strip(),
                                                             collected_date=collected_value.isoformat()))
                                state.pop("edit_question", None)
                                st.rerun()
                            st.error("Enter the question and a valid source link (https://...).")
                else:
                    st.write(row["question"])
                    collected = row.get("collected_date", "Not recorded")
                    st.caption(f"{row['kind']} · Collected {collected}")
                    c1, c2, c3 = st.columns([1.5, 1, 1])
                    c1.link_button("Open Source", row["url"])
                    c2.button("Edit", key=f"editq_{row['id']}", on_click=edit_question, args=(row["id"],))
                    c3.button("Delete", key=f"delq_{row['id']}", on_click=delete_question, args=(row["id"],))

        with st.expander("Import Questions (bulk)"):
            st.caption("One question per line: question || source link || date (optional). "
                       "Questions without a valid link are skipped.")
            raw_questions = st.text_area("Questions", height=110, key=f"import_q_{job_label(job)}")
            import_kind = st.selectbox("Source Type", ["Company Publication", "Candidate Report"],
                                       key=f"import_kind_{job_label(job)}")
            if st.button("Import", key=f"import_btn_{job_label(job)}"):
                saved, skipped = import_questions(raw_questions, job_label(job), import_kind)
                if saved:
                    st.success(f"Imported {saved} question(s).")
                if skipped:
                    st.warning(f"Skipped {len(skipped)} line(s) without a valid source link.")
                if not saved and not skipped:
                    st.info("Nothing to import.")

        with st.form("source_question", clear_on_submit=True):
            question = st.text_area("Interview Question")
            c1, c2 = st.columns(2)
            kind = c1.selectbox("Source Type", ["Company Publication", "Candidate Report"])
            collected_date = c2.date_input("Collected Date", value=today)
            url = st.text_input("Source URL (http/https)")
            if st.form_submit_button("Save Question"):
                if question.strip() and source_url(url.strip()):
                    save_record("question", dict(
                        id=uuid4().hex,
                        job=job_label(job),
                        question=question.strip(),
                        kind=kind,
                        url=url.strip(),
                        collected_date=collected_date.isoformat(),
                    ))
                    st.rerun()
                st.error("Enter the question and a valid source link (https://...).")

    with practice:
        real_qs, need_ai = get_sourced_questions_for_job(job, min_count=3)
        ai_cache_key = f"ai_qs_{job_label(job)}"
        if need_ai > 0 and ai_cache_key not in state:
            with st.spinner("Fewer than 3 sourced questions, generating more..."):
                ai_qs, ai_err = generate_ai_questions(job, count=need_ai)
                state[ai_cache_key] = ai_qs
                if ai_err:
                    st.warning("Question generation is unavailable right now. Using built-in examples instead.")

        pool = real_qs + (state.get(ai_cache_key, []) if need_ai > 0 else [])
        option_map = {f"[{q['source_badge']}] {q['question']}": q for q in pool}
        selected_label = st.selectbox("Select a Question", list(option_map))
        current_q = option_map[selected_label]

        if current_q["is_ai"]:
            st.warning("This question is AI-generated because sourced questions for this company are limited.")
        else:
            st.caption(f"Source: {current_q['source_badge']} · Collected {current_q.get('collected_date', 'Not recorded')}")
            if current_q.get("url"):
                st.link_button("View Source", current_q["url"])

        answer_key = f"answer_{current_q['id']}"
        state.setdefault(answer_key, "")
        audio = st.audio_input("Record your answer (optional)", key=f"audio_{current_q['id']}")
        if audio is not None and st.button("Transcribe Recording", key=f"transcribe_{current_q['id']}"):
            with st.spinner("Transcribing your recording..."):
                transcript, tr_error = transcribe_audio(audio.getvalue())
            if tr_error:
                st.warning(tr_error)
            else:
                state[answer_key] = transcript
                st.success("Transcription ready. Edit it below before scoring.")

        answer = st.text_area("Your Answer", key=answer_key, height=160,
                              placeholder="Situation, Task, Action, Result")
        if st.button("Get STAR Feedback", type="primary", key=f"star_{current_q['id']}"):
            if not answer.strip():
                st.warning("Type or transcribe your answer first.")
            else:
                with st.spinner("Evaluating your STAR response..."):
                    fb, mode, err = evaluate_star_answer(current_q["question"], answer, job)
                if err:
                    st.warning("Detailed feedback is unavailable right now. Showing keyword-based feedback.")
                st.metric("Answer Score", f"{fb.get('score', 0)} / 100")
                st.info(fb.get("summary", ""))
                for part in fb.get("star", []):
                    st.write(f"**{part['part']} · {part['status']}** {part['tip']}")
                save_mock_attempt(job_label(job), current_q["question"], answer,
                                  fb.get("summary", ""), int(fb.get("score", 0)), current_q["is_ai"])
                st.success("Attempt saved. Review it under Practice History.")

        history = mock_attempts(job_label(job))
        with st.expander(f"Practice History ({len(history)})"):
            if not history:
                st.caption("No saved attempts yet.")
            for attempt in reversed(history[-20:]):
                badge = "AI-generated" if attempt.get("is_ai") else "Sourced"
                st.markdown(f"**{attempt['score']} / 100** · {attempt['created']} · {badge}")
                st.caption(attempt["question"])
                st.text(attempt["answer"][:300])
                st.divider()


def application_editor(rows):
    tracked = {row["job"]: row for row in rows}
    options = list(dict.fromkeys([*tracked, *(job_label(job) for job in state.jobs)]))
    target = state.pop("tracker_target", None)
    if target in options:
        state.tracker_job = target
    if state.get("tracker_job") not in options and state.get("tracker_job") != "Add a Job Manually":
        state.pop("tracker_job", None)
    state.setdefault("tracker_job", options[0] if options else "Add a Job Manually")
    with st.expander("Add or Update an Application", expanded=target is not None or not rows):
        label = st.selectbox("Select a job", ["Add a Job Manually", *options], key="tracker_job")
        manual = label == "Add a Job Manually"
        row = tracked.get(label, dict(id=uuid4().hex, job=label, status="Saved", applied="", followup=""))
        with st.form("application_" + label):
            if manual:
                a, b = st.columns(2)
                title = a.text_input("Job Title")
                company = b.text_input("Company")
                label = f"{title.strip()} · {company.strip()}"
            a, b, c = st.columns(3)
            status = a.selectbox("Status", STATUSES, index=STATUSES.index(row["status"]))
            applied = b.date_input("Application Date", date.fromisoformat(row["applied"]) if row["applied"] else None)
            followup = c.date_input("Follow-up Date", date.fromisoformat(row["followup"]) if row["followup"] else None)
            if st.form_submit_button("Save Application", type="primary"):
                existing = tracked.get(label)
                is_duplicate_apply = (
                    existing is not None
                    and existing["status"] in ("Applied", "Interview", "Offer", "Rejected")
                    and status == "Applied"
                    and (manual or existing["applied"] != (applied.isoformat() if applied else ""))
                )
                if manual and (not title.strip() or not company.strip()):
                    st.error("Enter a job title and company.")
                    log_event("application_submitted", {"job": label, "success": False, "reason": "missing_fields"})
                elif (manual and label in tracked) or is_duplicate_apply:
                    st.error("You have already applied to this job. Duplicate submissions are blocked; update the status instead.")
                    log_event("application_submitted", {"job": label, "success": False, "reason": "duplicate_application"})
                elif status != "Saved" and not applied:
                    st.error("Enter the application date.")
                    log_event("application_submitted", {"job": label, "success": False, "reason": "missing_date"})
                elif applied and followup and followup < applied:
                    st.error("The follow-up date must be on or after the application date.")
                    log_event("application_submitted", {"job": label, "success": False, "reason": "invalid_followup"})
                else:
                    save_record("application", dict(row, job=label, status=status,
                                                    applied=applied.isoformat() if applied else "",
                                                    followup=followup.isoformat() if followup else ""))
                    log_event("application_submitted", {"job": label, "success": True, "status": status})
                    state.tracker_target = label
                    st.rerun()


def tracker():
    workspace_header("Application Dashboard", "Track applications, interview stages, and follow-up dates.")
    rows = records("application")
    counts = {status: sum(row["status"] == status for row in rows) for status in STATUSES}
    reminders = sorted((row for row in rows if due_state(row, today)), key=lambda row: row["followup"])
    due = sum(row["followup"] <= today.isoformat() for row in reminders)

    a, b, c, d = st.columns(4)
    a.metric("Applied", sum(bool(row["applied"]) for row in rows))
    b.metric("Interviewing", counts["Interview"])
    c.metric("Offers", counts["Offer"])
    d.metric("Due or Overdue", due)

    with st.container(border=True):
        head, control = st.columns([3, 1.2], vertical_alignment="bottom")
        head.subheader("Application Board")
        head.caption("Drag a card into another column to change its status.")
        days = reminder_days()
        chosen = control.number_input(
            "Remind after (days)", 1, 60, days, 1, key="reminder_days",
            help="Flag applications that have not moved forward for this many days.",
        )
        if int(chosen) != days:
            save_setting("reminder_days", int(chosen))
            days = int(chosen)
        if not rows:
            st.caption("No applications yet. Add one below to start tracking.")
        elif sort_items is None:
            st.caption("Drag-and-drop is unavailable here; change the status from Edit instead.")
        else:
            board = {status: [row["job"] for row in rows if row["status"] == status] for status in STATUSES}
            original = {job: status for status, jobs in board.items() for job in jobs}
            moved = sort_items(
                [{"header": status, "items": board[status]} for status in STATUSES],
                multi_containers=True, direction="horizontal", key="application_board",
                custom_style=BOARD_STYLE,
            )
            changes = [(job, column["header"]) for column in moved or [] for job in column["items"]
                       if original.get(job) != column["header"]]
            for job_name, status in changes:
                if update_application_status(job_name, status):
                    st.toast(f"{job_name} → {status}")
            if changes:
                st.rerun()

    stale = stale_applications(days)
    overview, upcoming = st.columns([1, 1], gap="large")
    with overview:
        with st.container(border=True, key="application_pipeline"):
            st.subheader("Application Pipeline")
            stages = []
            for label, count in counts.items():
                width = count * 100 / len(rows) if rows else 0
                stages.append(f'<div class="cp-stage"><span>{label}</span>'
                              f'<span class="cp-bar" aria-hidden="true"><i style="width:{width:.1f}%"></i></span>'
                              f'<strong>{count}</strong></div>')
            st.markdown('<div class="cp-pipeline">' + "".join(stages) + '</div>', unsafe_allow_html=True)
    with upcoming:
        with st.container(border=True, key="followup_reminders"):
            st.subheader("Follow-up Reminders")
            if not reminders and not stale:
                st.caption("No follow-ups scheduled.")
            for item in stale:
                st.warning(f"{item['job']} · {item['stale_days']} days without progress")
            for item in reminders:
                msg = f"{item['job']} · {item['followup']} · {due_state(item, today)}"
                if item["followup"] <= today.isoformat():
                    st.warning(msg)
                else:
                    st.text(msg)

    application_editor(rows)
    with st.container(border=True):
        st.subheader("Application History")
        a, b = st.columns([2, 1])
        query = a.text_input("Search by Company or Job Title", key="tracker_filter").strip().casefold()
        status = b.selectbox("Filter by Status", ("All", *STATUSES))
        visible = [row for row in rows if (status == "All" or row["status"] == status)
                   and query in row["job"].casefold()]
        if not visible:
            st.caption("No applications match your filters." if rows else "Add your first application above.")
        for item in reversed(visible):
            st.divider()
            a, b, c = st.columns([3, 2, 1.1], vertical_alignment="center")
            a.text(item["job"])
            b.caption(f"{item['status']} · Applied {item['applied'] or '—'} · Follow-up {item['followup'] or '—'}"
                      + (f" · {item['channel']} · receipt {item['receipt']}" if item.get("receipt") else ""))
            c.button("Edit", key=f"edit_application_{item['id']}", on_click=open_application,
                     args=(item["job"],))


def open_application(label):
    state.tracker_target = label


with st.sidebar:
    st.markdown('<div class="cp-brand">CareerPilot AI</div>', unsafe_allow_html=True)
    for page, icon in zip(PAGES, NAV_ICONS):
        active = page == state.nav
        st.button(page, key=f"nav_{page}", icon=f":material/{icon}:",
                  type="primary" if active else "secondary", use_container_width=True,
                  on_click=navigate, args=(page,))
    if not has_api_key():
        st.warning("AI features are unavailable right now. All other pages work as usual.")

dict(zip(PAGES, (tracker, discovery, matching, tailoring, interview)))[state.nav]()
