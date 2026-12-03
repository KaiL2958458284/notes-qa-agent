"""评估：检索 hit@3 + 要点覆盖（前缀粗判 / LLM judge 双通道），输出 eval/report.md。

用法：
    python eval/eval.py
每题消耗 3 次 API 调用（embedding 检索 1 次 + 生成 1 次 + 判分 1 次）。
"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from app.retrieve import retrieve
from app.rag import rag_answer, client, MODEL

pairs = json.loads((Path(__file__).parent / "qa_pairs.json")
                   .read_text(encoding="utf-8"))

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


rows, hits = [], 0
for i, p in enumerate(pairs, 1):
    top = retrieve(p["question"], top_k=3)
    hit = any(all(kw.lower() in h["text"].lower() for kw in p["expect_keywords"])
              for h in top)
    hits += hit

    answer = rag_answer(p["question"])
    covered = [pt for pt in p["expect_points"] if pt[:4] in answer]   # 前缀粗判（对照组）
    llm_cov = judge_coverage(p["question"], answer, p["expect_points"])  # LLM judge

    rows.append({
        "idx": i, "question": p["question"], "hit": hit,
        "top1": f"{top[0]['source']} > {top[0]['title']} ({top[0]['score']})",
        "expect_source": p["expect_source"], "answer": answer,
        "n": len(p["expect_points"]),
        "prefix": len(covered),
        "llm": llm_cov,
    })
    llm_disp = "?" if llm_cov is None else f"{llm_cov}/{len(p['expect_points'])}"
    print(f"[{i}/{len(pairs)}] hit={hit} | prefix={len(covered)}/{len(p['expect_points'])} "
          f"| llm={llm_disp} | {rows[-1]['top1']}")

hit3 = hits / len(pairs)
n_all = sum(r["n"] for r in rows)
pre_ok = sum(r["prefix"] for r in rows)
judged = [r for r in rows if r["llm"] is not None]
n_judged = sum(r["n"] for r in judged)
llm_ok = sum(r["llm"] for r in judged)

report = [
    "# 评估报告\n",
    f"- 样本数: {len(pairs)} 题 / 要点总数: {n_all}",
    f"- **检索 hit@3: {hit3:.0%}**",
    f"- 要点覆盖（前缀粗判）: {pre_ok}/{n_all} = {pre_ok / n_all:.0%}",
]
if n_judged == n_all:
    report.append(f"- **要点覆盖（LLM judge）: {llm_ok}/{n_all} = {llm_ok / n_all:.0%}**")
else:
    report.append(f"- 要点覆盖（LLM judge）: {llm_ok}/{n_judged} "
                  f"（仅 {len(judged)} 题判分成功，{len(pairs) - len(judged)} 题失败）")
report.append(f"- 判分器差异: LLM judge 相对前缀粗判净增 {llm_ok - pre_ok} 条"
              f"（正数=前缀粗判漏判了实际已覆盖的要点）\n")

report += [
    "## 明细\n",
    "| # | 问题 | hit@3 | top-1 命中 | 期望来源 | 前缀判 | LLM判 | 差值 |",
    "|---|------|-------|-----------|---------|--------|-------|------|",
]
for r in rows:
    llm_disp = "?" if r["llm"] is None else f"{r['llm']}/{r['n']}"
    diff = "—" if r["llm"] is None else f"{r['llm'] - r['prefix']:+d}"
    report.append(
        f"| {r['idx']} | {r['question']} | {'✅' if r['hit'] else '❌'} "
        f"| {r['top1']} | {r['expect_source']} | {r['prefix']}/{r['n']} | {llm_disp} | {diff} |")

report += ["\n## 判分器说明\n",
           "- 前缀粗判：取期望要点前 4 个字做子串匹配，实现简单但对措辞重排敏感（假阴性）",
           "- LLM judge：裁判模型按语义逐条判定 0/1，temperature=0；解析失败重试一次，仍失败记 `?`",
           "- 两列差值即前缀粗判的误伤量；若 judge 分数明显偏低，应人工抽检仲裁，不可盲信任一方\n"]

(Path(__file__).parent / "report.md").write_text(
    "\n".join(report) + "\n## 完整答案\n\n" +
    "\n\n".join(f"### Q{r['idx']}: {r['question']}\n\n{r['answer']}" for r in rows),
    encoding="utf-8")

print(f"\nhit@3 = {hit3:.0%}｜前缀判 {pre_ok}/{n_all}｜LLM判 {llm_ok}/{n_judged}"
      f"（净差 {llm_ok - pre_ok:+d}）｜报告已写入 eval/report.md")