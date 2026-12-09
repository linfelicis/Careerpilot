import json
from pathlib import Path
from telemetry import compute_eval_summary, export_csv_bytes, load_events, load_llm_logs

summary = compute_eval_summary()
print("=== Track 4 评估指标汇总 ===")
print(json.dumps(summary, ensure_ascii=False, indent=2))

Path("careerpilot_events.csv").write_bytes(
    export_csv_bytes(load_events(2000), ["id", "ts", "event", "payload"])
)
Path("careerpilot_llm_log.csv").write_bytes(
    export_csv_bytes(
        load_llm_logs(2000),
        ["id", "ts", "task", "model", "latency_ms", "prompt_tokens", "completion_tokens", "status", "error"],
    )
)
print("\n导出成功：careerpilot_events.csv 与 careerpilot_llm_log.csv")
