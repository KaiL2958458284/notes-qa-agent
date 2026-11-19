from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"

def extract_headings(text: str) -> list[str]: #提取标题
    return [ln.strip() for ln in text.splitlines()
            if ln.lstrip().startswith("#")]

def load_documents(data_dir: Path = DATA_DIR) -> list[dict]:
    docs = []
    for p in sorted(data_dir.iterdir()):
        if not p.is_file(): # 忽略目录
            continue
        if p.suffix.lower() not in (".md", ".txt"):
            print(f"[skip] 非 md/txt 文件: {p.name}")
            continue
        text = p.read_text(encoding="utf-8").strip() # 读取文件
        if not text:
            print(f"[skip] 空文件: {p.name}")
            continue
        docs.append({
            "filename": p.name,
            "text": text,
            "char_count": len(text),
            "headings": extract_headings(text),
        })
    return docs

if __name__ == "__main__":
    docs = load_documents()
    print(f"共解析 {len(docs)} 份文档")
    for d in docs:
        print(f"- {d['filename']} | {d['char_count']} 字 | 标题 {len(d['headings'])} 个")
        for h in d["headings"][:5]:
            print(f"    {h}")