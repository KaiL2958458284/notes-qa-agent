import os, time
from dotenv import load_dotenv
from openai import OpenAI, APIConnectionError, APIStatusError
import chromadb
from app.chunk import chunk_documents
from app.ingest import load_documents

load_dotenv()
CHROMA_DIR = os.path.join(os.path.dirname(__file__), "..", "chroma_db")
BATCH, MAX_RETRY = 10, 3

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                base_url=os.environ["OPENAI_BASE_URL"], 
                max_retries=0)  # 关闭 SDK 的内部重试
chroma = chromadb.PersistentClient(path=CHROMA_DIR)
col = chroma.get_or_create_collection(
    "notes", metadata={"hnsw:space": "cosine"})

def embed_with_retry(texts: list[str]) -> list[list[float]]:
    for i in range(MAX_RETRY):
        try:
            resp = client.embeddings.create(
                model=os.environ.get("EMBED_MODEL", "text-embedding-v3"),
                input=texts)
            return [d.embedding for d in resp.data]
        except APIStatusError as e:
            if e.status_code not in (408, 409, 429) and e.status_code < 500: # 非瞬时 HTTP 错误
                 raise
            if i == MAX_RETRY - 1: # 最后一次尝试失败，抛出异常
                 raise
            print(f"[retry {i+1}/{MAX_RETRY}] embedding 失败: {e}")
            time.sleep(2 ** i) # 指数退避
        except APIConnectionError as e: # 网络连接异常或请求超时
            if i == MAX_RETRY - 1:
                 raise
            print(f"[retry {i+1}/{MAX_RETRY}] embedding 连接失败: {e}")
            time.sleep(2 ** i)

def build_index():
    chunks = chunk_documents(load_documents())
    for i in range(0, len(chunks), BATCH):
        batch = chunks[i:i + BATCH]
        vectors = embed_with_retry([c["text"] for c in batch])
        col.upsert(                       # 重跑不产生重复向量
            ids=[c["id"] for c in batch],
            embeddings=vectors,
            documents=[c["text"] for c in batch],
            metadatas=[c["metadata"] for c in batch],
        )
        print(f"入库 {min(i+BATCH, len(chunks))}/{len(chunks)}")
    print(f"完成，库内向量总数: {col.count()}")

if __name__ == "__main__":
    build_index()