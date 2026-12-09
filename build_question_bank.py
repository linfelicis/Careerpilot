"""Build sourced interview question bank via Tavily + LLM, with manual review before DB import."""

import json
import os
import sys
from datetime import date
from pathlib import Path
from uuid import uuid4


def _load_secrets_to_env():
    secrets_path = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"
    if not secrets_path.exists():
        return
    try:
        import tomllib
        data = tomllib.loads(secrets_path.read_text(encoding="utf-8"))
        for k, v in data.items():
            if isinstance(v, str) and not os.getenv(k):
                os.environ[k] = v
    except Exception:
        pass


_load_secrets_to_env()

from llm_client import call_llm_json  # noqa: E402
from services import save_record, source_url  # noqa: E402
from tavily_jobs import get_tavily_key  # noqa: E402

DRAFT_PATH = Path(__file__).resolve().parent / "eval" / "question_bank_draft.json"

# 1. 按职位建主题库（company 留空）+ 2. 大公司真题（打上 company 标签）
# 可根据你抓到的 200 条岗位里的常见公司自由增减
SEARCH_TARGETS = [
    # 计算机/科技类职位题库
    {"role": "Data Analyst", "company": "", "query": "data analyst interview questions Singapore"},
    {"role": "Software Engineer", "company": "", "query": "software engineer interview questions Singapore"},
    {"role": "AI Engineer", "company": "", "query": "machine learning AI engineer interview questions"},
    {"role": "Blockchain Developer", "company": "", "query": "blockchain smart contract developer interview questions"},
    {"role": "Product Manager", "company": "", "query": "product manager interview questions Singapore"},
    # 其他行业常见职位题库
    {"role": "Financial Analyst", "company": "", "query": "financial analyst interview questions Singapore"},
    {"role": "Marketing Manager", "company": "", "query": "digital marketing interview questions Singapore"},
    {"role": "Human Resources", "company": "", "query": "HR executive interview questions Singapore"},
    # 大公司真题（优先匹配）
    {"role": "Data Analyst", "company": "DBS", "query": "DBS bank data analyst interview questions Singapore"},
    {"role": "Software Engineer", "company": "DBS", "query": "DBS bank software engineer interview questions Singapore"},
    {"role": "Software Engineer", "company": "Maybank", "query": "Maybank software engineer interview questions Singapore"},
    {"role": "Software Engineer", "company": "Shopee", "query": "Shopee software engineer interview questions Singapore"},
    {"role": "Data Analyst", "company": "Grab", "query": "Grab data analyst interview questions Singapore"},
]


def fetch_draft():
    api_key = get_tavily_key()
    if not api_key:
        print("Error: TAVILY_API_KEY not found in .streamlit/secrets.toml or environment.")
        return

    from tavily import TavilyClient
    client = TavilyClient(api_key=api_key)

    all_questions = []
    seen_q = set()

    for target in SEARCH_TARGETS:
        print(f"[Search] {target['query']} ...")
        try:
            resp = client.search(query=target["query"], max_results=4)
        except Exception as e:
            print(f"  [Error] Tavily search failed: {e}")
            continue

        for item in resp.get("results", []):
            url = (item.get("url") or "").strip()
            content = (item.get("content") or "")[:3000]
            if not source_url(url) or not content.strip():
                continue

            prompt = f"""
Extract real interview questions from the text below.
Ignore navigation menus, ads, login prompts, or garbled text.
Return ONLY a valid JSON object:
{{"questions": [{{"question": "...", "category": "Behavioral|Technical|Situational"}}]}}

Role: {target['role']}
Company: {target['company'] or 'General'}
Text:
{content}
"""
            data, _, _ = call_llm_json("extract_interview_qs", prompt, temperature=0.1)
            for q in (data or {}).get("questions", []):
                q_text = str(q.get("question", "")).strip()
                cat = str(q.get("category", "Technical")).strip()
                if cat not in ("Behavioral", "Technical", "Situational"):
                    cat = "Technical"
                sig = f"{target['company'].casefold()}|{q_text.casefold()}"
                if q_text and len(q_text) > 12 and sig not in seen_q:
                    seen_q.add(sig)
                    all_questions.append({
                        "role": target["role"],
                        "company": target["company"],
                        "category": cat,
                        "question": q_text,
                        "url": url,
                        "collected_date": date.today().isoformat(),
                        "kind": "Candidate Report",
                    })

    DRAFT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DRAFT_PATH.write_text(json.dumps(all_questions, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[Done] 共抓取 {len(all_questions)} 道候选题目 -> {DRAFT_PATH}")
    print("下一步：请先人工打开该 JSON 文件，删掉乱码或无效题目，再运行：python build_question_bank.py import")


def import_reviewed():
    if not DRAFT_PATH.exists():
        print(f"Draft file not found: {DRAFT_PATH}. Run 'python build_question_bank.py fetch' first.")
        return

    items = json.loads(DRAFT_PATH.read_text(encoding="utf-8"))
    count = 0
    for item in items:
        q_text = (item.get("question") or "").strip()
        url = (item.get("url") or "").strip()
        if not q_text or not source_url(url):
            continue
        company = (item.get("company") or "").strip()
        role = (item.get("role") or "General").strip()
        job_key = f"{role} · {company}" if company else role

        save_record("question", {
            "id": uuid4().hex,
            "job": job_key,
            "role": role,
            "company": company,
            "category": item.get("category", "Technical"),
            "question": q_text,
            "kind": item.get("kind", "Candidate Report"),
            "url": url,
            "collected_date": item.get("collected_date") or date.today().isoformat(),
        })
        count += 1
    print(f"[Imported] 成功将 {count} 道审核后的题目导入 careerpilot.sqlite3！")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        fetch_draft()
    elif cmd == "import":
        import_reviewed()
    else:
        print("Usage:\n  python build_question_bank.py fetch   # 抓取面经草稿供人工审核\n  python build_question_bank.py import  # 将审核后的草稿导入数据库")