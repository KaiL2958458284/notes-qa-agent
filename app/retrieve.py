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

if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "这个项目讲了什么"
    for i, h in enumerate(retrieve(q), 1):
        print(f"[top-{i}] score={h['score']} | {h['source']} > {h['title']}")
        print(h["text"][:100], "...\n")