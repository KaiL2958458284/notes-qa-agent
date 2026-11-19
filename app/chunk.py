import re

MAX_LEN, OVERLAP = 500, 100

def split_by_heading(text: str) -> list[tuple[str, str]]:
    sections, cur_title, cur_lines = [], "（开头）", []
    for line in text.splitlines():
        if re.match(r"^#{1,2}\s", line): # 标题
            if cur_lines:
                sections.append((cur_title, "\n".join(cur_lines).strip()))
            cur_title = line.lstrip("#").strip()
            cur_lines = []
        else:
            cur_lines.append(line)
    if cur_lines: # 尾巴处理
        sections.append((cur_title, "\n".join(cur_lines).strip()))
    return [(t, c) for t, c in sections if c] # 过滤空

def sliding_window(text: str) -> list[str]:
    if len(text) <= MAX_LEN:
        return [text]
    pieces, start = [], 0
    while start < len(text):
        pieces.append(text[start:start + MAX_LEN])
        start += MAX_LEN - OVERLAP
    return pieces

def chunk_documents(docs: list[dict]) -> list[dict]: # 文档切分
    chunks = []
    for d in docs:
        idx = 0
        for title, body in split_by_heading(d["text"]):
            for piece in sliding_window(body):
                chunks.append({
                    "id": f"{d['filename']}#{idx}",
                    "text": f"【{title}】\n{piece}",   # 提升检索语义
                    "metadata": {"source": d["filename"], "title": title},
                })
                idx += 1
    return chunks

if __name__ == "__main__":
    from app.ingest import load_documents
    chunks = chunk_documents(load_documents())
    lens = sorted(len(c["text"]) for c in chunks)
    print(f"chunk 总数: {len(chunks)}")
    print(f"长度 min/median/max: {lens[0]}/{lens[len(lens)//2]}/{lens[-1]}")
    for c in chunks[:3]:
        print("=" * 40)
        print(c["id"], c["metadata"])
        print(c["text"][:120], "...")