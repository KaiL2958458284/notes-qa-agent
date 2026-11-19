import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.retrieve import retrieve
from app.rag import rag_answer

pairs = json.loads((Path(__file__).parent / "qa_pairs.json")
                   .read_text(encoding="utf-8"))

rows, hits = [], 0
for i, p in enumerate(pairs, 1):
    top = retrieve(p["question"], top_k=3)
    hit = any(all(kw.lower() in h["text"].lower() for kw in p["expect_keywords"])
              for h in top)
    hits += hit
    answer = rag_answer(p["question"])
    covered = [pt for pt in p["expect_points"] if pt[:4] in answer]  # 粗判，可换 LLM judge
    rows.append({
        "idx": i, "question": p["question"], "hit": hit,
        "top1": f"{top[0]['source']} > {top[0]['title']} ({top[0]['score']})",
        "expect_source": p["expect_source"],
        "answer": answer, "points_covered": f"{len(covered)}/{len(p['expect_points'])}",
    })
    print(f"[{i}/10] hit={hit} | top1={rows[-1]['top1']}")

hit3 = hits / len(pairs)
report = [f"# 评估报告\n",
          f"- 样本数: {len(pairs)}",
          f"- **检索 hit@3: {hit3:.0%}**",
          f"- 答案要点平均覆盖: {sum(int(r['points_covered'].split('/')[0]) for r in rows)}/{sum(int(r['points_covered'].split('/')[1]) for r in rows)}\n",
          "## 明细\n",
          "| # | 问题 | hit@3 | top-1 命中 | 期望来源 | 要点覆盖 |",
          "|---|------|-------|-----------|---------|---------|"]
for r in rows:
    report.append(f"| {r['idx']} | {r['question']} | {'✅' if r['hit'] else '❌'} "
                  f"| {r['top1']} | {r['expect_source']} | {r['points_covered']} |")
(Path(__file__).parent / "report.md").write_text(
    "\n".join(report) + "\n\n## 完整答案\n\n" +
    "\n\n".join(f"### Q{r['idx']}: {r['question']}\n{r['answer']}" for r in rows),
    encoding="utf-8")
print(f"\nhit@3 = {hit3:.0%}，报告已写入 eval/report.md")
