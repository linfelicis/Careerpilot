"""Tavily job search (MyCareersFuture) with LLM extraction and local JSON snapshot loading."""

import json
import os
import re
from datetime import datetime
from pathlib import Path

import streamlit as st

from llm_client import call_llm_json
from services import DEGREES

SNAPSHOT_DIR = Path(__file__).resolve().parent / "eval" / "testset" / "tavily"

ENABLE_LIVE_SEARCH = False

def get_tavily_key():
    key = os.getenv("TAVILY_API_KEY")
    if not key:
        try:
            key = st.secrets.get("TAVILY_API_KEY")
        except Exception:
            key = None
    return key


def _query_slug(query):
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "_", (query or "default").strip().lower()).strip("_")
    return slug[:60] or "default"


def snapshot_path(query):
    return SNAPSHOT_DIR / f"{_query_slug(query)}.json"


def _parse_jd_with_llm(raw_item):
    """Use LLM to extract structured job fields matching services.FIELDS."""
    url = raw_item.get("url", "")
    raw_text = (raw_item.get("raw_content") or raw_item.get("content") or "")[:6000]
    if not raw_text.strip():
        return None

    prompt = f"""
Extract structured job information from this MyCareersFuture job posting.
Return ONLY a valid JSON object with these exact keys:
- "title": job title (string)
- "company": company name (string)
- "location": city/country, default "Singapore" (string)
- "currency": 3-letter currency code, default "SGD" (string)
- "salary": estimated monthly salary as integer (0 if not stated)
- "sponsor": boolean, true if visa/EP sponsorship is mentioned or open to foreigners, else false
- "degree": one of {list(DEGREES)}
- "years": minimum years of experience as integer (0 if not stated)
- "skills": comma-separated list of 3-8 key technical/domain skills
- "description": 2-4 concise sentences summarizing the role and requirements

URL: {url}
Job Posting Text:
{raw_text}
"""
    data, _, _ = call_llm_json("extract_tavily_job", prompt, temperature=0.1)
    if not data:
        return None

    degree = data.get("degree", "Any")
    if degree not in DEGREES:
        degree = "Any"

    return {
        "title": str(data.get("title") or "Untitled Role").strip(),
        "company": str(data.get("company") or "Unknown Company").strip(),
        "location": str(data.get("location") or "Singapore").strip(),
        "currency": str(data.get("currency") or "SGD").upper().strip()[:3],
        "salary": int(data.get("salary") or 0),
        "sponsor": bool(data.get("sponsor", False)),
        "degree": degree,
        "years": int(data.get("years") or 0),
        "skills": str(data.get("skills") or "").strip(),
        "description": str(data.get("description") or raw_text[:400]).strip(),
        "url": url,
    }


def search_jobs_tavily(query, max_results=5, freeze=True):
    """Search MyCareersFuture via Tavily, extract structured jobs, and freeze to JSON."""
    q = (query or "").strip()
    if not q:
        return []

    snap_file = snapshot_path(q)
    if os.getenv("CAREERPILOT_EVAL_MODE") == "1" and snap_file.exists():
        snap = json.loads(snap_file.read_text(encoding="utf-8"))
        return snap.get("parsed_jobs", [])

    api_key = get_tavily_key()
    if not api_key:
        if snap_file.exists():
            snap = json.loads(snap_file.read_text(encoding="utf-8"))
            return snap.get("parsed_jobs", [])
        return []

    try:
        from tavily import TavilyClient
        client = TavilyClient(api_key=api_key)
        search_resp = client.search(
            query=q,
            include_domains=["mycareersfuture.gov.sg"],
            max_results=max_results,
        )
        results = search_resp.get("results", [])
        urls = [r["url"] for r in results if r.get("url")]

        extracted = []
        if urls:
            ext_resp = client.extract(urls=urls)
            extracted = ext_resp.get("results", [])

        by_url = {item.get("url"): item for item in extracted}
        merged_raw = []
        for r in results:
            u = r.get("url", "")
            item = dict(r)
            if u in by_url and by_url[u].get("raw_content"):
                item["raw_content"] = by_url[u]["raw_content"]
            merged_raw.append(item)

        parsed_jobs = []
        for item in merged_raw:
            job = _parse_jd_with_llm(item)
            if job:
                parsed_jobs.append(job)

        if freeze and merged_raw:
            SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
            snapshot_payload = {
                "query": q,
                "fetched_at": datetime.now().isoformat(timespec="seconds"),
                "search_results": results,
                "extracted": extracted,
                "parsed_jobs": parsed_jobs,
            }
            snap_file.write_text(json.dumps(snapshot_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        return parsed_jobs
    except Exception:
        if snap_file.exists():
            snap = json.loads(snap_file.read_text(encoding="utf-8"))
            return snap.get("parsed_jobs", [])
        return []


def load_saved_tavily_jobs():
    """Load and deduplicate all pre-fetched jobs from eval/testset/tavily/*.json."""
    if not SNAPSHOT_DIR.exists():
        return []
    seen = set()
    jobs = []
    for path in sorted(SNAPSHOT_DIR.glob("*.json")):
        try:
            snap = json.loads(path.read_text(encoding="utf-8"))
            for job in snap.get("parsed_jobs", []):
                key = (job.get("url") or f"{job.get('title')}|{job.get('company')}").strip().casefold()
                if key and key not in seen:
                    seen.add(key)
                    jobs.append(job)
        except Exception:
            continue
    return jobs

LIVE_POOL_FILE = SNAPSHOT_DIR / "_live_web_pool.json"


def live_search_and_merge(query, max_results=5):
    """Live search MyCareersFuture via Tavily, deduplicate against local pool, and append new jobs."""
    q = (query or "").strip()
    if not q:
        return [], 0, "Please enter a search keyword."

    api_key = get_tavily_key()
    if not api_key:
        return [], 0, "TAVILY_API_KEY is not configured in .streamlit/secrets.toml."

    # 1. Load existing URLs and (title|company) signatures for deduplication
    existing_jobs = load_saved_tavily_jobs()
    seen_urls = {
        (j.get("url") or "").split("?")[0].rstrip("/").casefold()
        for j in existing_jobs if j.get("url")
    }
    seen_sigs = {
        f"{(j.get('title') or '').casefold()}|{(j.get('company') or '').casefold()}"
        for j in existing_jobs
    }

    try:
        from tavily import TavilyClient
        client = TavilyClient(api_key=api_key)
        search_resp = client.search(
            query=q,
            include_domains=["mycareersfuture.gov.sg"],
            max_results=max_results,
        )
        results = search_resp.get("results", [])

        fresh_items = []
        for r in results:
            u = (r.get("url") or "").strip()
            norm_u = u.split("?")[0].rstrip("/").casefold()
            if not u or "/job/" not in u.lower() or norm_u in seen_urls:
                continue
            fresh_items.append(r)

        if not fresh_items:
            return [], 0, "No new unique jobs found (all results are already in your local library)."

        extracted = []
        try:
            ext_resp = client.extract(urls=[r["url"] for r in fresh_items])
            extracted = ext_resp.get("results", [])
        except Exception:
            pass

        by_url = {item.get("url"): item for item in extracted}
        new_jobs = []
        for r in fresh_items:
            u = r["url"]
            item = dict(r)
            if u in by_url and by_url[u].get("raw_content"):
                item["raw_content"] = by_url[u]["raw_content"]
            job = _parse_jd_with_llm(item)
            if not job:
                continue
            sig = f"{job['title'].casefold()}|{job['company'].casefold()}"
            if sig in seen_sigs:
                continue
            seen_sigs.add(sig)
            job["category"] = "live"
            new_jobs.append(job)

        # 2. Append to _live_web_pool.json (keeps frozen eval snapshots untouched)
        if new_jobs:
            SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
            pool_data = {"query": "live_web_pool", "parsed_jobs": []}
            if LIVE_POOL_FILE.exists():
                try:
                    pool_data = json.loads(LIVE_POOL_FILE.read_text(encoding="utf-8"))
                except Exception:
                    pass
            pool_data["updated_at"] = datetime.now().isoformat(timespec="seconds")
            pool_data["parsed_jobs"] = new_jobs + pool_data.get("parsed_jobs", [])
            LIVE_POOL_FILE.write_text(json.dumps(pool_data, ensure_ascii=False, indent=2), encoding="utf-8")

        return new_jobs, len(new_jobs), None
    except Exception as e:
        return [], 0, f"Live search failed: {e}"

    # 后台总开关：True = 搜索时自动联网抓新岗位并入库；False = 仅搜索本地岗位库

LIVE_SEARCH_MAX_RESULTS = 5
_QUERIED_IN_PROCESS = set()


def is_live_search_enabled():
    """后台控制是否开启实时联网搜索（评估模式下强制关闭）。"""
    if os.getenv("CAREERPILOT_EVAL_MODE") == "1":
        return False
    env_val = os.getenv("LIVE_JOB_SEARCH")
    if env_val is not None:
        return env_val.strip().lower() in ("1", "true", "yes", "on")
    try:
        sec_val = st.secrets.get("LIVE_JOB_SEARCH")
        if sec_val is not None:
            return str(sec_val).strip().lower() in ("1", "true", "yes", "on")
    except Exception:
        pass
    return ENABLE_LIVE_SEARCH


def maybe_live_search_and_merge(query):
    """开启后台开关时，对未搜过的新关键词静默联网抓取并合并进 _live_web_pool.json。"""
    q = (query or "").strip()
    if not q or not is_live_search_enabled():
        return 0
    q_key = q.casefold()
    if q_key in _QUERIED_IN_PROCESS:
        return 0
    _QUERIED_IN_PROCESS.add(q_key)
    _, added, _ = live_search_and_merge(q, max_results=LIVE_SEARCH_MAX_RESULTS)
    return added