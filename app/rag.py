import os
from dotenv import load_dotenv
from openai import OpenAI
from app.retrieve import retrieve

load_dotenv()
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                base_url=os.environ["OPENAI_BASE_URL"])
MODEL = os.environ.get("CHAT_MODEL", "qwen-plus")

SYSTEM_PROMPT = """你是笔记问答助手。严格规则：
1. 只依据【参考资料】回答，禁止使用资料之外的知识补全。
2. 每个要点后标注来源，格式：（来源：文件名 > 标题）。
3. 若参考资料与问题无关或不足以回答，只回复："笔记中未找到相关内容"，不得编造。"""

def build_context(hits: list[dict]) -> str:
    return "\n\n".join(
        f"【片段{i+1}｜来源：{h['source']} > {h['title']}｜相关度：{h['score']}】\n{h['text']}"
        for i, h in enumerate(hits))

def rag_answer(question: str, top_k: int = 3) -> str:
    hits = retrieve(question, top_k)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content":
            f"【参考资料】\n{build_context(hits)}\n\n【问题】{question}"},
    ]
    resp = client.chat.completions.create(model=MODEL, messages=messages,
                                          temperature=0.1)  # 低温度减少发挥
    return resp.choices[0].message.content

if __name__ == "__main__":
    import sys
    print(rag_answer(" ".join(sys.argv[1:])))