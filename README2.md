# CareerPilot AI

基于 Streamlit、OpenAI API、Tavily 与 SQLite 构建的本地化全英文 AI 求职助手工作台，覆盖真实岗位检索、语义匹配、防编造简历定制、溯源面试题库与投递进度追踪，并内置 Track 4 评估埋点与日志导出工具。

---

## 核心功能

1. **Application Tracker（投递进度看板）**
   - **看板与漏斗**：支持拖拽更新投递阶段（Saved / Applied / Interview / Offer / Rejected），实时展示各阶段统计与进度条。
   - **跟进与停滞提醒**：自动提醒逾期/即将到期的跟进日期，并支持自定义“无进展停滞提醒天数”。
   - **重复投递拦截与回执留痕**：提交前自动校验历史记录，拦截重复投递，并记录投递渠道（Channel）与回执编号（Receipt ID）。

2. **Job Discovery（真实岗位库与档案管理）**
   - **本地真实岗位快照 + 可选实时联网搜岗**：内置通过 Tavily 从新加坡政府招聘网（MyCareersFuture）离线采集并去重的 **550+ 条真实岗位**（涵盖 AI、数据分析、区块链、软件工程等科技类及其他多行业岗位），冻结保存在 `eval/testset/tavily/`。默认直接读取本地快照（零延迟、评估可复现）；如需按自定义关键词实时联网搜岗，可在后台开启开关，抓到的新岗位会自动去重并追加至 `eval/testset/tavily/_live_web_pool.json`（不修改原有冻结快照）。
   - **多格式简历解析**：支持上传 PDF、DOCX、TXT 简历（最大 10 MB）或一键加载示例档案，自动拆分为结构化经历条目（Resume Entries）供逐条编辑与确认。
   - **JD 粘贴导入与去重**：支持直接粘贴岗位描述（JD）导入个人岗位库，自动跳过重复岗位。

3. **Job Matching（岗位匹配分析）**
   - **确定性评分 + AI 解释**：学历、工作年限、签证赞助、地点、薪资及基础分数由 Python 精确计算；AI 负责补充语义等价技能命中项并生成推荐理由，不可用时自动降级为本地规则。
   - **基线对比**：内置 **Keyword Search Baseline**，便于对比关键词检索与智能匹配的排序效果。

4. **CV Tailoring（防编造简历定制、导出与投递）**
   - **AI 改写与覆盖率对比**：针对目标岗位生成定制简历与求职信（Cover Letter），实时显示原版与改写版的 JD 技能覆盖率变化。
   - **独立代码防编造校验**：不依赖模型自检，使用 Python 逐行核对数字、技术/技能词（兼容常见同义词形）与机构/公司名（兼容括号注释与横线符号差异）。
   - **显式保存、拦截与预览导出**：提供 **Save & Verify Changes** 按钮；发现无依据内容时标红并禁用导出，支持修改后重试或勾选“仅导出通过校验的行”；支持导出前网页预览与 UTF-8 HTML 导出（浏览器打开后打印即可另存为 PDF）。
   - **一键投递**：校验通过后可直接在页面底部选择投递渠道并生成回执，自动同步至 Application Tracker。

5. **Interview Preparation（溯源题库与 STAR 模拟）**
   - **合规溯源题库**：内置经人工审核去噪的真实面试题库（`eval/question_bank_draft.json`），按职位主题（Behavioral / Technical / Situational）与新加坡热门公司（DBS、Maybank、Shopee、Grab 等）分类，每道题均附带有效 `http/https` 来源链接与收集日期；同时支持在网页端单条录入或批量导入。
   - **分级补题兜底**：模拟面试优先抽取本公司真实题（`Company sourced`）；不足 3 题时依次使用同类岗位主题题库（`Role bank`）、AI 补题补齐，AI 题目统一标注 `AI generated`。
   - **语音转写与 STAR 点评**：支持录音并通过 Whisper 转写为文字（可修改后再评分），由 AI 按 Situation / Task / Action / Result 四个维度打分并保存至练习历史。

---

## 项目目录结构

项目保留了核心前后端主文件结构，并将扩展功能与离线数据脚本按职责拆分为独立模块：

```text
careerpilot/
├── app.py                          # Streamlit 前端主入口与 5 个核心页面
├── services.py                     # 核心基础逻辑、SQLite 存取、本地快照读取与匹配/排版
├── llm_client.py                   # OpenAI API 封装（自动重试 1 次）与 Whisper 语音转写
├── resume_verify.py                # 结构化经历条目、AI 简历改写与独立防编造校验
├── interview_ai.py                 # 溯源题库分级匹配（公司 -> 职位 -> AI 补题）与 STAR 评估
├── job_tracker_ext.py              # JD 粘贴导入去重、看板状态更新、停滞提醒与一键投递
├── ui_extensions.py                # 抽离的新增前端交互组件（条目编辑器、JD 导入面板等）
├── tavily_jobs.py                  # Tavily 搜岗、JD 字段抽取与本地冻结快照加载
├── fetch_jobs.py                   # 离线批量抓取 MyCareersFuture 真实岗位（支持断点续传）
├── build_question_bank.py          # 离线抓取面经草稿 & 导入审核后题库到 SQLite
├── telemetry.py                    # events 埋点表、llm_log 日志表与 Track 4 指标汇总
├── export_eval.py                  # 开发者专用：打印 Track 4 汇总并导出两个 CSV 文件
├── eval/
│   ├── testset/tavily/             # 冻结保存的 MyCareersFuture 真实岗位 JSON 快照
│   └── question_bank_draft.json    # 经人工清洗审核的溯源面试题库
├── pyproject.toml                  # 项目依赖声明（支持 uv）
├── uv.lock                         # uv 依赖锁定文件
├── requirements.txt                # pip 依赖清单
├── test-guide.md                   # 端到端全流程测试手册
├── Mock_Resume_Candidate_A_v3.docx # 演示与测试用虚构简历样本
├── careerpilot.sqlite3             # 本地 SQLite 数据库（自动生成，勿提交到 Git）
└── .streamlit/
    ├── config.toml                 # 界面主题配置
    └── secrets.toml                # 本地 API Keys（勿提交到 Git）
```

---

## 快速启动

### 1. 安装依赖（任选一种方式）

**方式 A：使用 `venv` + `pip`（Windows PowerShell）**
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

**方式 B：使用 `uv`**
```bash
uv sync
```

### 2. 配置 API Key

在 `.streamlit/` 目录下创建 `secrets.toml`：
```toml
OPENAI_API_KEY = "sk-你的OpenAI_Key"
# 仅在需要离线抓取或开启实时联网搜岗时配置 Tavily Key
TAVILY_API_KEY = "tvly-你的Tavily_Key"
```

> **降级与开关说明**：若未配置 `OPENAI_API_KEY`，非 AI 页面照常可用，AI 功能自动切换为本地规则兜底。默认仅搜索本地冻结岗位快照；如需开启自定义关键词实时联网搜岗，可在 `tavily_jobs.py` 中将 `ENABLE_LIVE_SEARCH` 设为 `True`（评估模式 `CAREERPILOT_EVAL_MODE=1` 下会自动强制锁定为纯本地模式）。

### 3. 首次运行前导入预置面试题库

由于 `careerpilot.sqlite3` 不会随代码仓库分发，首次拉取项目后请运行一次导入命令，将 `eval/question_bank_draft.json` 中已审核的题目写入本地数据库：

```bash
python build_question_bank.py import
```

### 4. 启动应用

```bash
# 使用 venv
python -m streamlit run app.py

# 或使用 uv
uv run streamlit run app.py
```

启动后浏览器将自动打开 `http://localhost:8501`。

---

## 离线数据更新（可选）

仅在需要扩充或更新本地数据集时运行以下脚本（无需启动 Streamlit 网页）：

- **增量补抓真实岗位快照**（支持断点续传，已抓取的搜索词和 URL 会自动跳过）：
  ```bash
  python fetch_jobs.py
  ```
- **重新抓取面经草稿**（生成草稿后请人工检查 `eval/question_bank_draft.json` 再执行 `import`）：
  ```bash
  python build_question_bank.py fetch
  python build_question_bank.py import
  ```

---

## Track 4 评估数据导出

系统在用户操作过程中自动记录 8 类埋点事件（`events` 表）及每次 LLM 调用的耗时、Token 与错误状态（`llm_log` 表）。

在项目根目录终端运行：
```bash
python export_eval.py
# 若未激活虚拟环境（Windows）：
.\.venv\Scripts\python.exe export_eval.py
```

脚本会在终端输出 Track 4 核心评估汇总，并在当前目录生成两个 UTF-8-SIG 编码的 CSV 文件（Excel 直接打开无乱码）：
- `careerpilot_events.csv`
- `careerpilot_llm_log.csv`

---

## 测试与协作规范

- **全流程测试**：请参考根目录的 `test-guide.md`，可使用 `Mock_Resume_Candidate_A_v3.docx` 进行上传、匹配、防编造拦截、模拟面试与导出验证。
- **Git 忽略项**：请确保 `.gitignore` 包含以下内容，避免上传密钥、虚拟环境、本地数据库与可执行文件：
  ```text
  __pycache__/
  *.pyc
  .venv/
  *.exe
  .streamlit/secrets.toml
  careerpilot.sqlite3
  ```