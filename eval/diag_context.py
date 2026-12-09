"""上下文容量诊断（零生成成本）：验证扩大候选窗口后，第 4~6 名到底能不能真进上下文。

动机：检索诊断显示正确节排在第 4 名，被 top-3 硬截断切掉。但"捞回候选"不等于"进了上下文"——
build_context 有 3000 字熔断，整节回捞后一节可能上千字，6 个候选很可能撑爆预算被截断。
整节回捞那次就踩过"看着生效、实际没执行"的坑，所以先把长度算清楚，再决定是否花额度跑全量 A/B。

直接调用生产代码 app.rag.build_context，不重写一遍逻辑（重写就等于没验到真东西）。
每题只花 1 次 embedding，不调生成、不调 judge。

用法：
    python eval/diag_context.py --only 26
    python eval/diag_context.py --only 26,27,3,20 --wide 6
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from app.retrieve import retrieve
from app.rag import build_context, CONTEXT_CHAR_BUDGET

ap = argparse.ArgumentParser()
ap.add_argument("--only", default="26", help="逗号分隔题号")
ap.add_argument("--wide", type=int, default=6, help="扩窗后的候选数（默认 6）")
A = ap.parse_args()

pairs = json.loads((Path(__file__).parent / "qa_pairs.json")
                   .read_text(encoding="utf-8"))
keep = sorted({int(x) for x in A.only.split(",") if x.strip()})
print(f"上下文字数上限 = {CONTEXT_CHAR_BUDGET}\n")

for idx in keep:
    if idx < 1 or idx > len(pairs):
        print(f"[Q{idx}] 题号越界（共 {len(pairs)} 题），跳过")
        continue
    p = pairs[idx - 1]
    if p.get("expect_refuse"):
        print(f"[Q{idx}] 拒答题，跳过\n")
        continue

    q = p["question"]
    kws = [k.lower() for k in p.get("expect_keywords", [])]
    hits_wide = retrieve(q, top_k=max(A.wide, 3))     # 1 次 embedding
    narrow = build_context(hits_wide[:3])
    wide = build_context(hits_wide[:A.wide])

    def secs_of(ctx):
        return [seg.split("｜来源：")[1].split("｜相关度")[0]
                for seg in ctx.split("\n\n") if "｜来源：" in seg]

    print("=" * 72)
    print(f"[Q{idx}] {q}")
    print(f"  旧窗口 top-3 → 上下文 {len(narrow)} 字，进 {len(secs_of(narrow))} 节")
    print(f"  新窗口 top-{A.wide} → 上下文 {len(wide)} 字，进 {len(secs_of(wide))} 节")

    got = secs_of(wide)
    old = secs_of(narrow)
    added = [s for s in got if s not in old]
    print(f"  新增进入上下文：{added if added else '（无新增——扩窗无效）'}")

    if len(wide) >= CONTEXT_CHAR_BUDGET - 5:
        print("  ⚠️ 已触顶熔断：后面的节被切掉了，需同时考虑提高预算或压缩整节")

    hit_old = any(all(k in seg.lower() for k in kws) for seg in narrow.split("\n\n"))
    hit_new = any(all(k in seg.lower() for k in kws) for seg in wide.split("\n\n"))
    print(f"  关键词是否出现在上下文：旧={hit_old} → 新={hit_new}"
          + ("   ★ 扩窗确实把答案带进来了" if (hit_new and not hit_old) else ""))
    if not hit_new and kws:
        print("     → 扩窗后仍不含关键词：正确节没进上下文，或被熔断切掉，先解决这个再谈跑分")
    print()
