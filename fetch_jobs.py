"""Batch pre-fetch 200 Tech jobs + 200 Other-industry jobs from MyCareersFuture via Tavily."""

import json
import os
import time
from datetime import datetime
from pathlib import Path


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

from tavily import TavilyClient  # noqa: E402
from tavily_jobs import (  # noqa: E402
    SNAPSHOT_DIR, _parse_jd_with_llm, get_tavily_key, snapshot_path,
)

TARGET_TECH = 300
TARGET_OTHER = 300

# 计算机相关（AI / 数据分析 / 区块链 / 软件工程）细分搜索词
TECH_QUERIES = [
    "AI engineer Singapore",
    "machine learning engineer Singapore",
    "LLM generative AI engineer Singapore",
    "data analyst Singapore",
    "business intelligence analyst SQL Tableau Singapore",
    "data scientist Python Singapore",
    "data engineer ETL Spark Singapore",
    "blockchain developer Solidity Singapore",
    "web3 smart contract engineer Singapore",
    "crypto quantitative developer Singapore",
    "software engineer backend Singapore",
    "software engineer frontend React Singapore",
    "full stack developer Singapore",
    "cloud DevOps engineer AWS Kubernetes Singapore",
    "cybersecurity engineer Singapore",
    "mobile app developer iOS Android Singapore",
    "QA automation engineer Singapore",
    "technical product manager software Singapore",
    "site reliability engineer SRE Singapore",
    "embedded systems firmware engineer Singapore",
    "database administrator DBA Singapore",
    "UI UX designer product designer Singapore",
]

# 其他各行业细分搜索词
OTHER_QUERIES = [
    "financial analyst banking Singapore",
    "accountant audit tax Singapore",
    "risk compliance officer finance Singapore",
    "digital marketing manager Singapore",
    "brand marketing communications Singapore",
    "human resources HR executive Singapore",
    "talent acquisition recruiter Singapore",
    "supply chain logistics manager Singapore",
    "procurement buyer operations Singapore",
    "business development sales executive Singapore",
    "account manager B2B sales Singapore",
    "management consultant strategy Singapore",
    "legal counsel paralegal Singapore",
    "registered nurse healthcare Singapore",
    "clinical research pharmaceutical Singapore",
    "civil mechanical engineer construction Singapore",
    "teacher lecturer education Singapore",
    "hospitality hotel operations manager Singapore",
    "operations manager retail Singapore",
    "customer success manager Singapore",
    "architect interior designer Singapore",
    "pharmacist allied health Singapore",
    "public relations PR corporate communications Singapore",
]


def load_existing_urls():
    """读取已有快照中的所有 URL，用于断点续传和全局去重"""
    seen = set()
    counts = {"tech": 0, "other": 0}
    if not SNAPSHOT_DIR.exists():
        return seen, counts
    for path in SNAPSHOT_DIR.glob("*.json"):
        try:
            snap = json.loads(path.read_text(encoding="utf-8"))
            cat = snap.get("category", "")
            for job in snap.get("parsed_jobs", []):
                url = (job.get("url") or "").strip().casefold()
                if url and url not in seen:
                    seen.add(url)
                    if cat in counts:
                        counts[cat] += 1
        except Exception:
            continue
    return seen, counts


def collect_category(client, category, queries, target, seen_urls, current_count):
    print(f"\n========== Collecting [{category.upper()}] (current: {current_count}/{target}) ==========")
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)

    for q in queries:
        if current_count >= target:
            print(f"[{category.upper()}] Target {target} reached!")
            break

        snap_file = snapshot_path(q)
        if snap_file.exists():
            print(f"  [Skip] Snapshot already exists: {snap_file.name}")
            continue

        print(f"  [Search] '{q}' ...")
        try:
            search_resp = client.search(
                query=q,
                include_domains=["mycareersfuture.gov.sg"],
                max_results=20,
            )
        except Exception as e:
            print(f"  [Error] Tavily search failed: {e}")
            continue

        results = search_resp.get("results", [])
        # 只保留具体岗位页 URL（含 /job/）并排除已抓取过的 URL
        fresh_results = []
        for r in results:
            u = (r.get("url") or "").strip()
            if not u or "/job/" not in u.lower():
                continue
            if u.casefold() in seen_urls:
                continue
            fresh_results.append(r)

        if not fresh_results:
            print("  [Info] No new job URLs found for this query.")
            continue

        # 截断到刚好不超过目标数量
        needed = target - current_count
        fresh_results = fresh_results[:needed]
        urls = [r["url"] for r in fresh_results]

        extracted = []
        try:
            ext_resp = client.extract(urls=urls)
            extracted = ext_resp.get("results", [])
        except Exception as e:
            print(f"  [Warning] Tavily extract failed, using search snippets: {e}")

        by_url = {item.get("url"): item for item in extracted}
        parsed_jobs = []
        for r in fresh_results:
            u = r["url"]
            item = dict(r)
            if u in by_url and by_url[u].get("raw_content"):
                item["raw_content"] = by_url[u]["raw_content"]

            job = _parse_jd_with_llm(item)
            if job:
                job["category"] = category
                parsed_jobs.append(job)
                seen_urls.add(u.casefold())
                current_count += 1

        snapshot_payload = {
            "query": q,
            "category": category,
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
            "search_results": fresh_results,
            "extracted": extracted,
            "parsed_jobs": parsed_jobs,
        }
        snap_file.write_text(json.dumps(snapshot_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  [Saved] +{len(parsed_jobs)} jobs -> {snap_file.name} (total {category}: {current_count}/{target})")
        time.sleep(0.5)

    return current_count


def main():
    api_key = get_tavily_key()
    if not api_key:
        print("Error: TAVILY_API_KEY not found in .streamlit/secrets.toml or environment.")
        return

    client = TavilyClient(api_key=api_key)
    seen_urls, counts = load_existing_urls()
    print(f"Loaded existing snapshots: {len(seen_urls)} unique URLs (tech={counts['tech']}, other={counts['other']})")

    tech_total = collect_category(client, "tech", TECH_QUERIES, TARGET_TECH, seen_urls, counts["tech"])
    other_total = collect_category(client, "other", OTHER_QUERIES, TARGET_OTHER, seen_urls, counts["other"])

    print(f"\n========== Summary ==========")
    print(f"Tech jobs:  {tech_total} / {TARGET_TECH}")
    print(f"Other jobs: {other_total} / {TARGET_OTHER}")
    print(f"Total unique jobs saved in {SNAPSHOT_DIR}: {len(seen_urls)}")


if __name__ == "__main__":
    main()