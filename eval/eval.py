"""评估：检索 hit@3 + 要点覆盖（前缀粗判 / LLM judge 双通道）+ 无答案拒答率。

用法：
    python eval/eval.py                      # 默认：固定检索的 RAG 基线，全量
    python eval/eval.py --mode agent         # Agent 模式（可自主补检），全量
    python eval/eval.py --mode agent --only 26,27   # 只跑指定题号（单题省额度验证）
两类题目分别计分：
  - 有答案题（默认）：每题 3 次调用（embedding 检索 + 生成 + judge 判分）
  - 拒答题（expect_refuse=true）：每题 2 次调用（检索 + 生成），只判是否正确拒答
Agent 模式每题额外增加 Agent 内部检索与可能的第二跳调用，成本见末尾统计。
"""
import argparse, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from app.retrieve import retrieve
from app.rag import rag_answer, client, MODEL

ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["rag", "agent"], default="rag")
ap.add_argument("--only", default="", help="逗号分隔题号，如 26,27；默认全量")
ap.add_argument("--out", default="report.md", help="报告文件名，便于 A/B 留档")
ARGS = ap.parse_args()

pairs = json.loads((Path(__file__).parent / "qa_pairs.json")
                   .read_text(encoding="utf-8"))
all_pairs = [(i, p) for i, p in enumerate(pairs, 1)]
if ARGS.only:
    keep = {int(x) for x in ARGS.only.split(",") if x.strip()}
    all_pairs = [(i, p) for i, p in all_pairs if i in keep]
else:
    keep = None

REFUSE_MARK = "笔记中未找到相关内容"

JUDGE_SYSTEM = """你是严格但公允的评测裁判。给定一个问题、一份回答、若干条"应覆盖要点"，
逐条判断该回答是否实质覆盖了这条要点：
- 同义改写、换措辞但意思一致 → 算覆盖
- 只是沾边、未真正提及、或与要点矛盾 → 算未覆盖
只输出一行以逗号分隔的 0/1（1=覆盖，0=未覆盖），个数必须等于要点条数。
禁止输出任何解释、空格以外的其他字符。"""


def judge_coverage(question: str, answer: str, points: list[str]) -> int | None:
    """让模型逐条判覆盖，返回覆盖条数；解析失败重试一次，仍失败返回 None。"""
    user = (f"【问题】{question}\n\n【回答】\n{answer}\n\n【应覆盖要点】\n"
            + "\n".join(f"{i + 1}. {pt}" for i, pt in enumerate(points)))
    for _ in range(2):
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": JUDGE_SYSTEM},
                          {"role": "user", "content": user}],
                temperature=0, max_tokens=20)
            text = resp.choices[0].message.content or ""
            bits = re.findall(r"[01]", text)
            if len(bits) >= len(points):
                return sum(int(b) for b in bits[:len(points)])
        except Exception as e:
            print(f"    [judge 重试] {type(e).__name__}: {e}")
    return None


rows, hits, ans_rows = [], 0, []      # ans_rows: 有答案题
refuse_rows = []
tool_events = []
if ARGS.mode == "agent":
    from app.agent import run_agent
for i, p in all_pairs:
    is_refuse = bool(p.get("expect_refuse"))
    top = retrieve(p["question"], top_k=3)
    stats: dict = {}
    if ARGS.mode == "agent":
        answer = run_agent(p["question"], stats=stats)
        if stats.get("tool_calls"):
            tool_events.append({"idx": i, "calls": stats["tool_calls"]})
    else:
        answer = rag_answer(p["question"])
    row = {
        "idx": i, "question": p["question"], "answer": answer,
        "refuse": is_refuse,
        "tools": [c["name"] for c in stats.get("tool_calls", [])],
        "expect_source": p.get("expect_source", "—"),
        "top1": f"{top[0]['source']} > {top[0]['title']} ({top[0]['score']})",
    }
    if is_refuse:
        row["refused"] = REFUSE_MARK in answer
        refuse_rows.append(row)
        print(f"[Q{i}] 拒答题 | 正确拒答={row['refused']} | 工具={row['tools'] or '—'}")
    else:
        hit = any(all(kw.lower() in h["text"].lower() for kw in p["expect_keywords"])
                  for h in top)
        hits += hit
        row["hit"] = hit
        pts = p["expect_points"]
        row["n"] = len(pts)
        row["prefix"] = len([pt for pt in pts if pt[:4] in answer])   # 前缀粗判（对照组）
        row["llm"] = judge_coverage(p["question"], answer, pts)       # LLM judge
        ans_rows.append(row)
        disp = "?" if row["llm"] is None else f"{row['llm']}/{row['n']}"
        tools = f" | 工具={row['tools']}" if ARGS.mode == "agent" else ""
        print(f"[Q{i}] hit={hit} | prefix={row['prefix']}/{row['n']} "
              f"| llm={disp} | {row['top1']}{tools}")
    rows.append(row)

n_ans = len(ans_rows)
n_all = sum(r["n"] for r in ans_rows)
hit3 = hits / n_ans if n_ans else 0.0
pre_ok = sum(r["prefix"] for r in ans_rows)
judged = [r for r in ans_rows if r["llm"] is not None]
n_judged = sum(r["n"] for r in judged)
llm_ok = sum(r["llm"] for r in judged)
n_ref = len(refuse_rows)
ref_ok = sum(r["refused"] for r in refuse_rows)
n_search = sum(1 for e in tool_events
               if any(c["name"] == "search_notes" for c in e["calls"]))

report = [
    f"# 评估报告（模式：{ARGS.mode}）\n",
    f"- 样本数: {len(all_pairs)} 题（有答案 {n_ans} 题 / 要点总数 {n_all}；无答案拒答题 {n_ref} 题）",
    f"- **检索 hit@3（仅有答案题）: {hit3:.0%}**",
    f"- 要点覆盖（前缀粗判）: {pre_ok}/{n_all} = "
    + (f"{pre_ok / n_all:.0%}" if n_all else "—"),
]
if n_judged == n_all:
    report.append(f"- **要点覆盖（LLM judge）: {llm_ok}/{n_all} = {llm_ok / n_all:.0%}**")
else:
    report.append(f"- 要点覆盖（LLM judge）: {llm_ok}/{n_judged} "
                  f"（仅 {len(judged)} 题判分成功，{n_ans - len(judged)} 题失败）")
if n_ref:
    report.append(f"- **无答案题正确拒答率: {ref_ok}/{n_ref} = {ref_ok / n_ref:.0%}**"
                  f"（防幻觉的直接指标，未拒答即视为幻觉泄漏）")
report.append(f"- 判分器差异: LLM judge 相对前缀粗判净增 {llm_ok - pre_ok} 条"
              f"（正数=前缀粗判漏判了实际已覆盖的要点）\n")

show_tools = ARGS.mode == "agent"
report += [
    "## 明细：有答案题\n",
    ("| # | 问题 | hit@3 | top-1 命中 | 期望来源 | 前缀判 | LLM判 | 差值 | 补检 |"
     if show_tools else
     "| # | 问题 | hit@3 | top-1 命中 | 期望来源 | 前缀判 | LLM判 | 差值 |"),
    ("|---|------|-------|-----------|---------|--------|-------|------|------|"
     if show_tools else
     "|---|------|-------|-----------|---------|--------|-------|------|"),
]
for r in ans_rows:
    llm_disp = "?" if r["llm"] is None else f"{r['llm']}/{r['n']}"
    diff = "—" if r["llm"] is None else f"{r['llm'] - r['prefix']:+d}"
    line = (f"| {r['idx']} | {r['question']} | {'✅' if r['hit'] else '❌'} "
            f"| {r['top1']} | {r['expect_source']} "
            f"| {r['prefix']}/{r['n']} | {llm_disp} | {diff}")
    if show_tools:
        line += f" | {','.join(r['tools']) or '—'}"
    report.append(line + " |")

if refuse_rows:
    report += ["\n## 明细：无答案题（期望行为＝回复\u201c未找到\u201d）\n",
               "| # | 问题 | 正确拒答 | 实际检索到的最相关片段 |",
               "|---|------|---------|----------------------|"]
    for r in refuse_rows:
        report.append(f"| {r['idx']} | {r['question']} "
                      f"| {'✅' if r['refused'] else '❌ 幻觉泄漏'} | {r['top1']} |")

if show_tools:
    report += ["\n## 补检行为（Agent 模式专属）\n",
               f"- 触发过 search_notes 的题数：**{n_search}/{len(rows)}**",
               "- 若某题 hit@3 失败但触发了补检且要点覆盖上升，说明多跳检索生效；"
               "若全量为 0，说明模型根本没调用工具，此时 Agent 与 RAG 的差异仅来自提示词。",
               "- 调用明细："]
    for e in tool_events:
        report.append(f"  - Q{e['idx']}: " + "; ".join(
            f"`{c['name']}({c['args']})`" for c in e["calls"]))
    if not tool_events:
        report.append("  - （本次没有任何题触发工具调用）")

report += ["\n## 判分器说明\n",
           "- 前缀粗判：取期望要点前 4 个字做子串匹配，实现简单但对措辞重排敏感（假阴性）",
           "- LLM judge：裁判模型按语义逐条判定 0/1，temperature=0；解析失败重试一次，仍失败记 `?`",
           "- 两列差值即前缀粗判的误伤量；若 judge 分数明显偏低，应人工抽检仲裁，不可盲信任一方",
           "- 拒答题以字符串匹配判定（答案含固定拒答语即算通过），不经 judge——裁判无法判断\u201c笔记里没有\u201d这一事实",
           "- **hit@3 只看脚本的首轮 top-3**，Agent 模式的补检不改变该列；补检的增益只体现在要点覆盖列上\n"]

(Path(__file__).parent / ARGS.out).write_text(
    "\n".join(report) + "\n## 完整答案\n\n" +
    "\n\n".join(f"### Q{r['idx']}: {r['question']}\n\n{r['answer']}" for r in rows),
    encoding="utf-8")

print(f"\n[{ARGS.mode}] hit@3 = {hit3:.0%}（{n_ans} 题/{n_all} 要点）"
      f"｜前缀判 {pre_ok}/{n_all}｜LLM判 {llm_ok}/{n_judged}"
      f"（净差 {llm_ok - pre_ok:+d}）｜拒答 {ref_ok}/{n_ref}"
      + (f"｜触发补检 {n_search} 题" if ARGS.mode == "agent" else "")
      + f"｜报告已写入 eval/{ARGS.out}")
