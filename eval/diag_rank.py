"""检索名次诊断（只读）：定位"正确节"在候选池里排第几名。

用来决定下一步该做哪个优化：
  - 正确节落在 top-4 ~ top-N      → 按节补齐能救（改 build_context 即可）
  - 正确节已在前 3 名内           → 漏检是被切碎的片段害的，整节回捞就该救回来
  - 正确节排在 N 名开外 / 不在库内 → 补齐救不了，得靠 rerank 或查询改写

口径与 eval.py 完全一致：某节"正确" = 该 chunk 原文包含 expect_keywords 的每个关键词（小写包含）。
额外多算一层"节级归属"——片段本身不含关键词、但它所属的整节含关键词，
这种名次只有整节回捞或按节补齐才吃得到，是最关键的判据。

成本：每题 1 次 embedding，不调用生成、不调用 judge。
用法：
    python eval/diag_rank.py --only 26
    python eval/diag_rank.py --only 26,27 --n 12
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from app.retrieve import retrieve, col

ap = argparse.ArgumentParser()
ap.add_argument("--only", default="26", help="逗号分隔题号，如 26,27")
ap.add_argument("--n", type=int, default=10, help="看前几名（默认 10）")
A = ap.parse_args()

pairs = json.loads((Path(__file__).parent / "qa_pairs.json")
                   .read_text(encoding="utf-8"))
keep = sorted({int(x) for x in A.only.split(",") if x.strip()})

# 全库普查：把每个 chunk 及其所属节列出来，用于反查"正确节"
_all = col.get()
CHUNKS = [{"source": m.get("source", "?"), "title": m.get("title", "?"), "text": d}
          for m, d in zip(_all["metadatas"], _all["documents"])]
print(f"库内 chunk 总数 = {len(CHUNKS)}，去重后节数 = {len({(c['source'], c['title']) for c in CHUNKS})}\n")


def has_all(text: str, kws: list[str]) -> bool:
    t = text.lower()
    return bool(kws) and all(k in t for k in kws)


def has_any(text: str, kws: list[str]) -> bool:
    t = text.lower()
    return bool(kws) and any(k in t for k in kws)


for idx in keep:
    if idx < 1 or idx > len(pairs):
        print(f"[Q{idx}] 题号越界（共 {len(pairs)} 题），跳过\n")
        continue
    p = pairs[idx - 1]
    kws = [k.lower() for k in p.get("expect_keywords", [])]
    print("=" * 72)
    print(f"[Q{idx}] {p['question']}")
    print(f"       期望来源：{p.get('expect_source')}")
    print(f"       判定关键词：{p.get('expect_keywords')}")

    # 1. 反查：库里到底哪些节能判为"正确"
    full_secs: set[tuple] = set()
    part_secs: set[tuple] = set()
    for c in CHUNKS:
        key = (c["source"], c["title"])
        if has_all(c["text"], kws):
            full_secs.add(key)
        elif has_any(c["text"], kws):
            part_secs.add(key)

    print(f"\n  【全库反查】完整含全部关键词的节 = {len(full_secs)} 个")
    for s, t in sorted(full_secs):
        print(f"      ✅ {s} > {t}")
    if not full_secs:
        print("      ⚠️ 库内没有任何节同时含全部关键词——本题的关键词标注可能比原文用词更严，")
        print("         此时 hit@k 无论怎么优化都上不去，属于尺子的问题而非检索的问题。")
    if part_secs:
        print(f"  只含部分关键词的节 = {len(part_secs)} 个（半份资料，跨文档题的典型形态）")
        for s, t in sorted(part_secs):
            miss = [k for k in kws if not any(
                k in c["text"].lower() for c in CHUNKS
                if (c["source"], c["title"]) == (s, t))]
            print(f"      ◐ {s} > {t}（缺：{'、'.join(miss)}）")

    # 2. 检索前 N 名，逐名标注
    top = retrieve(p["question"], top_k=A.n)
    print(f"\n  【检索前 {len(top)} 名】（1 次 embedding）")
    first_chunk, first_sec = None, None
    seen_secs: list[tuple] = []
    for r, h in enumerate(top, 1):
        key = (h["source"], h["title"])
        if key not in seen_secs:
            seen_secs.append(key)
        chunk_ok = has_all(h["text"], kws)
        sec_ok = key in full_secs
        if chunk_ok and first_chunk is None:
            first_chunk = r
        if sec_ok and first_sec is None:
            first_sec = r
        mark = "✅完整" if chunk_ok else ("◐同节含" if sec_ok else
                                         ("◑含部分" if has_any(h["text"], kws) else "—"))
        star = "  ← 首个正确节" if (sec_ok and r == first_sec) else ""
        print(f"      {r:>2}. {h['score']:.4f} | {mark:<6} | {h['source']} > {h['title']}{star}")

    # 3. 名额账：top-3 去重后实际进上下文的节数
    top3_secs = seen_secs[:3]
    print(f"\n  【名额账】top-3 去重后有效节数 = {len(top3_secs)} / 3"
          f"{'（有名额被同节重复命中占掉）' if len(top3_secs) < 3 else ''}")

    # 4. 结论
    print("\n  【判据】")
    print(f"      片段级首个正确名次 = {first_chunk if first_chunk else f'>{len(top)}（前 {len(top)} 名内无）'}")
    print(f"      节级首个正确名次   = {first_sec if first_sec else f'>{len(top)}（前 {len(top)} 名内无）'}")
    if first_sec is None:
        print("      → 正确节不在候选池前排，按节补齐救不了；需要 rerank（若它在 top-10 外但语义相关）"
              "或查询改写（若用词与原文差异大）。")
    elif first_sec <= 3:
        print(f"      → 正确节已在 top-3 内（第 {first_sec} 名）"
              + ("，但片段本身不含关键词，靠整节回捞补齐。"
                 if first_chunk is None or first_chunk > 3
                 else "，top-3 本应命中，若报告仍判失败需查关键词口径。"))
    else:
        print(f"      → 正确节在第 {first_sec} 名，落在 4~{len(top)} 区间：**按节补齐能救**，"
              "这正是 rerank 做不到、必须扩大实际输入才能拿到的分。")
    print()
