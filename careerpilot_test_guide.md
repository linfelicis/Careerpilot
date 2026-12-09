# CareerPilot AI 全流程测试手册

本手册用于端到端验证系统的核心业务流、真实岗位快照与后台实时搜岗、溯源面试题库分级匹配、AI 容错降级、防编造拦截、重复投递拦截及 Track 4 埋点数据完整性。

---

## 阶段 0：前置数据准备与无 Key 降级测试

在启动应用前，请确认项目根目录已具备冻结的岗位快照目录 `eval/testset/tavily/`（550+ 条 MyCareersFuture 真实岗位）与审核后的题库文件 `eval/question_bank_draft.json`。

| 编号 | 测试操作 | 预期结果 |
| :--- | :--- | :--- |
| T0-1 | 在终端执行 `python build_question_bank.py import` | 终端提示成功将审核后的溯源面试题导入本地 `careerpilot.sqlite3`。 |
| T0-2 | 临时将 `.streamlit/secrets.toml` 重命名为 `secrets.toml.bak`，执行 `python -m streamlit run app.py` | 页面正常打开无崩溃；左侧边栏底部出现黄色降级提示；5 个英文导航页面均可正常切换，本地岗位快照照常加载。 |
| T0-3 | 将文件名改回 `.streamlit/secrets.toml`，按 `Ctrl + C` 重启服务（如需跑正式评估，先执行 `$env:CAREERPILOT_EVAL_MODE="1"`） | 左侧边栏黄色警告消失；确认 `.gitignore` 已包含 `.streamlit/secrets.toml`、`careerpilot.sqlite3` 与 `.venv/`。 |

---

## 阶段 1：档案上传、结构化条目编辑与确认（Job Discovery）

| 编号 | 测试操作 | 预期结果 |
| :--- | :--- | :--- |
| T1-1 | 进入 **Job Discovery**，点击 **Load Sample Resume** | 表单自动填充 `Alex Chen`、`Bachelor’s`、核心技能及示例简历文本，右侧搜索偏好卡片同步更新。 |
| T1-2 | 上传演示简历 `Mock_Resume_Candidate_A_v3.docx`（或本地 PDF/TXT），点击 **Read Resume** | 自动解析文本并拆分为结构化经历条目（Resume Entries）；若上传空白/扫描件 PDF，出现黄色提示引导手动粘贴。 |
| T1-3 | 在经历条目或文本编辑区修改 1 行内容，点击 **Confirm Profile** | 页面弹出绿色确认提示（显示较原文修改条数），触发 `profile_confirmed` 埋点。 |

---

## 阶段 2：真实岗位快照检索、手动导入与 AI 匹配（Job Discovery & Job Matching）

| 编号 | 测试操作 | 预期结果 |
| :--- | :--- | :--- |
| T2-1 | 打开 **Job Discovery**，在右侧搜索框输入 `Python` 或 `Data Analyst`，点击 **Search Jobs** | 直接从 `eval/testset/tavily/` 加载 550+ 条 MyCareersFuture 真实岗位并即时筛选（无联网等待），触发 `jobs_ranked` 埋点。 |
| T2-2 | 展开 **Import a Job**，粘贴一段真实 JD 导入；随后再次粘贴相同 JD 尝试导入 | 首次导入成功并出现在岗位库中；第二次触发去重拦截，不产生重复岗位。 |
| T2-3 | **（可选）后台实时搜岗验证**：在 `tavily_jobs.py` 中将 `ENABLE_LIVE_SEARCH = True`，在搜索框输入冷门自定义词（如 `quantitative researcher`）回车 | 等待约 5–10 秒后，新抓到的真实岗位自动去重追加至 `eval/testset/tavily/_live_web_pool.json`（不修改原有冻结快照）并出现在下方列表；测完后改回 `False`。 |
| T2-4 | 点击任意真实岗位卡片的 **View Match** 进入 **Job Matching** | 展示确定性基础分 + AI 语义匹配分数（0–100）、Matched Requirements、Skill Gaps、Missing Qualifications 与推荐理由，无降级报错。 |
| T2-5 | 展开底部 **Keyword Search Baseline**，输入 `AI Product` | 展示按关键词命中数排序的基线列表，便于与智能匹配排序对比。 |

---

## 阶段 3：简历改写、防编造校验、导出拦截与一键投递（CV Tailoring）

| 编号 | 测试操作 | 预期结果 |
| :--- | :--- | :--- |
| T3-1 | 在 **Job Matching** 点击 **Tailor Resume** 进入 **CV Tailoring** | 顶部显示 AI 改写模式及原版 → 改写版的 JD 技能覆盖率变化，下方自动填充各板块草稿，触发 `resume_tailored` 埋点。 |
| T3-2 | 切去 **Application Tracker** 再切回 **CV Tailoring** | 输入框内的简历草稿依然保留，不会清空，且不重复消耗 AI 调用。 |
| T3-3 | 在 `Experience` 编辑框故意追加编造行：`- Used Kubernetes to boost revenue by 45% at Google Inc.`，点击 **Save & Verify Changes** | 1. 下方出现红色告警框，精准标出无依据数字（`45%`）、技术词（`kubernetes`）与机构名（`Google Inc.`）。<br>2. 底部 **Download Resume** 按钮变为**灰色禁用状态**。<br>3. 触发 `claim_flagged` 埋点。 |
| T3-4 | 勾选 **仅导出通过校验的行（Export verified lines only）** | **Download Resume** 按钮恢复可点击状态。 |
| T3-5 | 预览排版后点击 **Download Resume** 下载 `resume.html` 并用浏览器打开 | 1. 浏览器中排版整洁，且刚才编造的那一行**未出现在导出简历中**。<br>2. 触发 `resume_exported` 埋点（记录导出前手改行数）。 |
| T3-6 | 删除编造行、取消勾选过滤项并点击 **Save & Verify Changes**；在页面底部选择投递渠道点击一键投递 | 红色告警消失变为绿色校验通过；一键投递成功生成 Receipt ID 并自动同步至 **Application Tracker**。 |

---

## 阶段 4：溯源题库分级匹配与 STAR 模拟（Interview Preparation）

| 编号 | 测试操作 | 预期结果 |
| :--- | :--- | :--- |
| T4-1 | 进入 **Interview Preparation → Sourced Questions**，只填题目不填 URL（或填 `abc`），点击 **Save Question** | 弹出红色错误提示，拦截保存。 |
| T4-2 | 填写题目、Source Type、Collected Date 及有效链接（如 `https://www.glassdoor.com`），点击 **Save Question** | 保存成功并展示在列表中，附带来源类型、收集日期与 **Open Source** 跳转按钮。 |
| T4-3 | 切换至 **Mock Interview**，分别测试 3 类岗位：<br>1. `DBS` / `Maybank` / `Shopee` / `Grab` 岗位<br>2. 其他公司的 `Data Analyst` / `Software Engineer` 岗位<br>3. 题库中无对应职位的冷门岗位 | 下拉列表自动凑齐 3 题，且严格按三级优先级匹配：<br>1. 优先展示 `Company sourced` 真题与来源链接；<br>2. 无本公司真题时退回 `Role bank` 职位题库；<br>3. 仍不足 3 题时由 AI 补齐并标注 `AI generated`（选中时弹出黄色提示）。 |
| T4-4 | 在 **Your Answer** 输入回答（或使用语音录音转写），点击 **Get STAR Feedback** | 返回 AI 生成的总体评价及 Situation / Task / Action / Result 四维逐条点评，保存至练习历史并触发 `mock_answered` 埋点。 |

---

## 阶段 5：投递追踪与重复投递拦截（Application Tracker）

| 编号 | 测试操作 | 预期结果 |
| :--- | :--- | :--- |
| T5-1 | 进入 **Application Tracker**，展开 **Add or Update an Application**，选一个未投岗位设为 `Applied`，填今天为投递日、3 天后为跟进日，点击 **Save Application** | 保存成功，顶部 `Applied` 指标与漏斗条 +1，右侧提醒区显示 `Due in 3 days`，触发 `application_submitted`（`success: true`）。 |
| T5-2 | 保持选中该已投岗位，将 **Follow-up Date** 改为明天，点击 **Save Application** | 正常更新跟进日期，不误拦截。 |
| T5-3 | 选择 **Add a Job Manually**，输入与 T5-1 完全相同的 Job Title 和 Company，点击 **Save Application** | 弹出红色重复投递拦截提示，阻止重复提交，触发 `application_submitted`（`success: false`, `reason: duplicate_application`）。 |
| T5-4 | 选中已投岗位，状态保持 `Applied`，修改 **Application Date** 为另一日期后点击 **Save Application** | 同样触发红色重复投递拦截。 |

---

## 阶段 6：AI 异常重试与兜底验证（可选）

| 编号 | 测试操作 | 预期结果 |
| :--- | :--- | :--- |
| T6-1 | 临时将 `llm_client.py` 中 `call_llm_json` 的默认 `model` 改为不存在的名称（如 `"invalid-model"`），进入 **Job Matching** 切换岗位 | 1. 界面出现黄色降级提示（已自动重试 1 次，当前显示本地规则匹配结果）。<br>2. 页面仍正常展示本地计算的匹配分与理由，不崩溃。<br>3. 触发 `llm_error` 埋点（测完记得改回正常模型名）。 |

---

## 阶段 7：Track 4 评估汇总与 CSV 数据核验

在项目根目录终端运行：
```bash
python export_eval.py
```

| 检查项 | 核验标准 |
| :--- | :--- |
| 终端输出 | 成功打印 JSON 格式的 Track 4 汇总指标（`llm_total`、`llm_success_rate`、`avg_tailored_cov`、`total_flagged_lines`、`mock_real_ratio` 等数值均非全 0）。 |
| `careerpilot_events.csv` | 用 Excel 打开无乱码；包含 T1–T6 触发的 8 类事件（`profile_confirmed`、`jobs_ranked`、`resume_tailored`、`claim_flagged`、`resume_exported`、`mock_answered`、`application_submitted`，若执行了 T6 还包含 `llm_error`）。 |
| `careerpilot_llm_log.csv` | 用 Excel 打开可见每次 AI 调用的任务名、模型名、毫秒级耗时、Prompt/Completion Token 数及 `ok` / `retry_x_failed` 状态。 |