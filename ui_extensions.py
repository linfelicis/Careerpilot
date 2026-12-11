"""Newly added Streamlit UI components extracted out of app.py."""

import re

import streamlit as st

from job_tracker_ext import import_job_paste
from resume_verify import ENTRY_SECTIONS, next_entry_id, parse_entries
from services import DEGREES, delete_record, search_jobs

BOARD_STYLE = """
.sortable-container{background:#fff;border:1px solid #e1e7f0;border-radius:12px;padding:8px;min-height:110px}
.sortable-container-header{font-size:.78rem;color:#586b86;letter-spacing:.04em;text-transform:uppercase}
.sortable-item{background:#f5f7f9;border:1px solid #e1e7f0;border-radius:8px;padding:8px 10px;font-size:.85rem}
.sortable-item, .sortable-item:hover {
    background-color: #334155 !important;   /* 深蓝灰底色，清晰突出 */
    color: #ffffff !important;              /* 纯白文字 */
    border-radius: 8px;
    padding: 8px 12px;
    font-weight: 500;
}
.sortable-item:hover {
    background-color: #1e293b !important;   /* 鼠标移上去时再加深一点 */
}
"""


def reload_entries(resume_text):
    """Re-parse resume text and clear stale entry widget keys."""
    state = st.session_state
    for key in [k for k in state.keys() if k.startswith(("entry_text_", "entry_sec_", "entry_ok_"))]:
        state.pop(key, None)
    state.edit_entries = parse_entries(resume_text)


def delete_entry(entry_id):
    state = st.session_state
    state.edit_entries = [e for e in state.get("edit_entries", []) if e["id"] != entry_id]


def collect_entries():
    state = st.session_state
    rows = []
    for entry in state.get("edit_entries", []):
        eid = entry["id"]
        text = (state.get(f"entry_text_{eid}", entry["text"]) or "").strip()
        if not text:
            continue
        rows.append({
            "id": eid,
            "section": state.get(f"entry_sec_{eid}", entry["section"]),
            "text": text,
            "numbers": re.findall(r"\d+(?:[.,]\d+)?%?", text),
            "confirmed": bool(state.get(f"entry_ok_{eid}", entry.get("confirmed", False))),
        })
    return rows


def entries_editor():
    state = st.session_state
    entries = state.setdefault("edit_entries", [])
    st.markdown(f"**Resume Entries ({len(entries)})**")
    if not entries:
        st.info("Upload a resume and click Read Resume, or paste the resume text below and re-parse it.")
    for entry in entries:
        eid = entry["id"]
        state.setdefault(f"entry_text_{eid}", entry["text"])
        state.setdefault(f"entry_sec_{eid}", entry["section"])
        state.setdefault(f"entry_ok_{eid}", entry.get("confirmed", False))
        with st.expander(f"{entry['section']} · {entry['text'][:46]}", expanded=False):
            st.text_area("Entry", key=f"entry_text_{eid}", height=90)
            c1, c2 = st.columns([1, 1])
            c1.selectbox("Section", ENTRY_SECTIONS, key=f"entry_sec_{eid}")
            c2.checkbox("Confirmed", key=f"entry_ok_{eid}")
            st.button("Delete Entry", key=f"entry_del_{eid}", on_click=delete_entry, args=(eid,))
    if st.button("Add Entry", use_container_width=True):
        eid = next_entry_id(entries)
        entries.append({"id": eid, "section": "Experience", "text": "", "numbers": [], "confirmed": False})
        state[f"entry_text_{eid}"] = ""
        state[f"entry_sec_{eid}"] = "Experience"
        state[f"entry_ok_{eid}"] = False
        st.rerun()


def import_job_panel(job_label_fn):
    """Paste JD to import a job with duplicate detection."""
    state = st.session_state
    with st.expander("Import a Job (paste the JD)"):
        st.caption("Paste a job description to add it to your library. Duplicate postings are skipped automatically.")
        with st.form("import_job", clear_on_submit=True):
            raw = st.text_area("JD Text", height=110)
            a, b = st.columns(2)
            title = a.text_input("Job Title (optional)")
            company = b.text_input("Company (optional)")
            a, b, c = st.columns(3)
            location = a.text_input("Location", value=state.profile.get("location", ""))
            currency = b.text_input("Currency", value=state.profile.get("currency") or "SGD", max_chars=3)
            salary = c.number_input("Monthly Salary", min_value=0, value=0)
            a, b, c = st.columns(3)
            sponsor = a.checkbox("Visa sponsorship", value=True)
            degree = b.selectbox("Education Required", DEGREES, index=0)
            years = c.number_input("Years Required", min_value=0, value=0)
            skills = st.text_input("Required Skills (comma-separated)")
            url = st.text_input("Source URL (http/https, optional)")
            if st.form_submit_button("Add to Job Library", type="primary"):
                job, error = import_job_paste(
                    title, company, raw, location, currency, salary,
                    sponsor, degree, years, skills, url,
                )
                if error:
                    st.error(error)
                else:
                    state.discovery_results = search_jobs(state.profile, "")
                    by_label = {job_label_fn(item): item for item in [*state.jobs, *state.discovery_results]}
                    state.jobs = list(by_label.values())
                    st.success(f"Imported {job['title']} · {job['company']}.")


def edit_question(question_id):
    st.session_state.edit_question = question_id


def delete_question(question_id):
    delete_record("question", question_id)
