import os
from dotenv import load_dotenv
from openai import OpenAI
import chromadb
from app.embed_store import CHROMA_DIR, embed_with_retry

load_dotenv()
col = chromadb.PersistentClient(path=CHROMA_DIR).get_collection("notes")

def retrieve(query: str, top_k: int = 3) -> list[dict]:
    qvec = embed_with_retry([query])[0]
    res = col.query(query_embeddings=[qvec], n_results=top_k)
    hits = []
    for doc, meta, dist in zip(res["documents"][0],
                               res["metadatas"][0],
                               res["distances"][0]):
        hits.append({
            "text": doc,
            "source": meta["source"],
            "title": meta["title"],
            "score": round(1 - dist, 4),   # cosine distance → similarity
        })
    return hits

def fetch_section(source: str, title: str) -> str:
    """
    整节回捞：把同一文件、同一标题下的所有 chunk 按原文顺序拼回整节。
    命中片段可能正好落在长段落中间，要点被切掉一半；用 metadata 定位整节，
    再靠 chunk id 的数字后缀（入库时的顺序编号）还原原文顺序。
    """
    res = col.get(where={"$and": [{"source": source}, {"title": title}]})
    if not res["ids"]:
        return ""
    pairs = []
    for cid, doc in zip(res["ids"], res["documents"]):
        try:
            order = int(cid.rsplit("#", 1)[1])
        except (IndexError, ValueError):
            order = 0
        pairs.append((order, doc))
    return "\n".join(doc for _, doc in sorted(pairs))

if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "这个项目讲了什么"
    for i, h in enumerate(retrieve(q), 1):
        print(f"[top-{i}] score={h['score']} | {h['source']} > {h['title']}")
        print(h["text"][:100], "...\n")