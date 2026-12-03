# 笔记知识问答 Agent（RAG + 工具调用）

一句话：基于大模型 API 的本地笔记问答 Agent，覆盖文档解析 → 分块 → 向量化 →
检索 → RAG 生成 → function calling 工具调用 → 多轮对话的完整链路，附自建评估集。

## 架构

```
data/*.md → ingest 解析 → 标题感知分块(500+100重叠) → text-embedding-v3
→ Chroma(cosine, 本地持久化) → retrieve top-3 → qwen-plus 生成
                                    ↘ function calling: calculator / get_current_time（最多3轮）
```

## 快速开始

1. `git clone` 本仓库
2. 创建虚拟环境：
   ```powershell
   python -m venv .venv
   ```
3. 激活（三选一，Windows 用户注意）：
   - PowerShell：`. .venv\Scripts\Activate.ps1`（若被执行策略拦截，见下方踩坑记录，或改用下面两种方式）
   - cmd：`.venv\Scripts\activate.bat`
   - 完全不激活：始终用 `.\.venv\Scripts\python.exe` 替代 `python`，效果等价
4. `pip install -r requirements.txt`
5. `cp .env.example .env`，填入你的 DashScope API-KEY
6. 把自己的 md 笔记放进 `data/`
7. `python -m app.embed_store` 建索引
8. `python -m app.main` 开始对话

> Windows 提示：本仓库所有 `python -m app.xxx` 命令均需**在项目根目录**执行，
> 直接 `python app/retrieve.py` 会因包路径报 ModuleNotFoundError。

## 工具列表

| 工具 | 功能 | 触发示例 |
|---|---|---|
| calculator | AST 白名单安全求值（编译 AST → 逐节点白名单检查 → 才允许求值，全程无 eval） | "123*456 等于多少" |
| get_current_time | 当前时间 | "现在几点" |

Agent 循环：`LLM → tool_calls? → 本地执行(异常转文字) → role=tool+tool_call_id 回填 → 再请求 LLM → 直到无 tool_calls`，封顶 3 轮。

## 评估结果

- 自建 10 条 QA 集（问题措辞全部区别于笔记原文，专测语义检索），检索 **hit@3 = 100%**，一轮通过未调参（详见 eval/report.md）
- 要点覆盖采用**双通道判分**：前缀粗判（期望要点前 4 字子串匹配）15/30 = 50%，LLM judge（裁判模型按语义逐条判 0/1，temperature=0，输出格式受约）25/30 = 83%
- 差值经人工逐题仲裁全部成立：+10 全为前缀粗判的假阴性（答案已实质覆盖、仅措辞重排，典型如 Q1 三要点前缀判 0/3 而 judge 判 3/3，答案逐条搬运了 Q/K/V 职责原文）。judge 同时**没有放水**——在答案确实缺内容的 Q3、Q6 上仍坚持判 1/3，与粗判同分，说明其分数跟踪真实覆盖度而非一味宽松
- judge 顺带暴露一个真问题：Q3 未覆盖的两个要点（并行计算、复杂度平方增长）恰好被模型用笔记外知识（RNN 梯度消失/爆炸）替换掉了——要点覆盖指标定量捕捉到了"事实性正确、忠实性失败"这类幻觉
- 也暴露评测集自身缺陷：Q6 的 expect_points 把修复方案（Scope/RemoteSigned）列为必答要点，但问题只问原因，判未覆盖其实是对的，属标注过宽

## 环境版本

qwen-plus / text-embedding-v3（DashScope OpenAI 兼容接口）
chromadb==1.5.9 / openai==3.55.0 / python-dotenv==1.2.4 / Python 3.12.4 / Windows 11

## 踩坑记录（开发期实测）

| 现象 | 根因 | 修复 |
|---|---|---|
| embedding 接口 400：`batch size is invalid, should not be larger than 10` | 照抄 OpenAI 原生接口惯例设 BATCH=20，DashScope 兼容网关单次 input 上限实为 10 | BATCH=10。教训：兼容接口参数上限以服务商为准 |
| 上述 400 错误重试 3 次结果完全相同 | 指数退避适用于 429/超时等瞬时错误，对 4xx 确定性错误应快速失败 | 重试逻辑区分错误类型 |
| 冒烟测试 429 `Allocated quota exceeded` | 免费配额限流窗口，等待后自愈 | 非代码问题；生产策略见上一条 |
| `.env` 存在但 `KeyError: OPENAI_API_KEY` | dotenv 只认文件名为 `.env` 的文件（当时叫 qa-agent.env）；且 PowerShell Out-File 默认带 BOM 会破坏解析 | 改名 `.env`、保存为无 BOM UTF-8 |
| "展开讲讲"类开放式追问会混入笔记外知识 | "展开"指令与"仅依据资料"约束天然冲突 | 记录为防幻觉灰色地带，未强行收紧 prompt |

防幻觉三层设计：检索层 top-k 固定 3（宁缺毋滥）／提示词层拒答单一出口／采样层 temperature 0.1。实测"食堂菜单"类无据问题稳定拒答。

## 运行示例

```
你> 我笔记里 Transformer 部分讲了什么？
Agent> 1. 自注意力机制：通过 Q/K/V 三向量计算注意力权重…（来源：transformer笔记.md > 自注意力机制）
       2. FFN、残差与 LayerNorm：…（来源：transformer笔记.md > FFN、残差与 LayerNorm）
你> 那第二点呢？展开讲讲
Agent> （正确定位到上一轮第 2 点展开——检索对指代句无效，全靠 history 机制）
```

## V2 规划

- rerank（bge-reranker）二次排序，缓解 top-k 硬截断
- 分层检索：小 chunk 命中后回捞整节喂给模型（metadata 已带 title，改造成本低）
- chunk 大小/重叠参数对比实验（300/50 vs 500/100）
- ~~评测升级：LLM judge 替换前缀匹配判分~~（已完成，现为前缀粗判 + LLM judge 双通道对照）
- Streamlit Web UI；PDF、Word 解析接入
- 删除笔记后清理库中残留向量的同步机制

## 调参记录

- temperature 0.1 → 0：要点覆盖 15/30 → 15/30，逐题无变化；
  检索分数恒定（embedding 不受生成温度影响）。保留 0（可复现性更好）。
