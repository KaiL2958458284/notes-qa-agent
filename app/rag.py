import os
from dotenv import load_dotenv
from openai import OpenAI
from app.retrieve import retrieve, fetch_section

load_dotenv()
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                base_url=os.environ["OPENAI_BASE_URL"])
MODEL = os.environ.get("CHAT_MODEL", "qwen-plus")

SYSTEM_PROMPT = """你是笔记问答助手。严格规则：
1. 只依据【参考资料】回答，禁止使用资料之外的知识补全。
2. 每个要点后标注来源，格式：（来源：文件名 > 标题）。
3. 若参考资料与问题无关或不足以回答，只回复："笔记中未找到相关内容"，不得编造。"""

CONTEXT_CHAR_BUDGET = 3000  # 上下文字数上限（真正的护栏，节数只是名义窗口）
TOP_K = 3                   # 默认检索候选数；A/B 时由调用方传入更大值覆盖

def build_context(hits: list[dict]) -> str:
    """把每个命中片段扩展成整节原文（同节去重合并）。"""
    blocks, seen, used = [], set(), 0
    for h in hits:
        key = (h["source"], h["title"])
        if key in seen:
            continue             # 同一节可能被 top-k 命中两次，只保留一次
        seen.add(key)
        try:
            section = fetch_section(h["source"], h["title"]) or h["text"]
        except Exception as e:
            # 退回原片段，但必须打印——静默兜底会让"优化没生效"看不出来
            print(f"[fetch_section 失败，退回片段] {h['source']} > {h['title']}: "
                  f"{type(e).__name__}: {e}")
            section = h["text"]
        if used + len(section) > CONTEXT_CHAR_BUDGET:
            section = section[:max(0, CONTEXT_CHAR_BUDGET - used)]
        if not section:
            break
        used += len(section)
        blocks.append(
            f"【片段{len(blocks)+1}｜来源：{h['source']} > {h['title']}"
            f"｜相关度：{h['score']}】\n{section}")
    return "\n\n".join(blocks)

def rag_answer(question: str, top_k: int = TOP_K) -> str:
    hits = retrieve(question, top_k)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content":
            f"【参考资料】\n{build_context(hits)}\n\n【问题】{question}"},
    ]
    resp = client.chat.completions.create(model=MODEL, messages=messages,
                                          temperature=0)  # 低温度减少发挥
    return resp.choices[0].message.content

if __name__ == "__main__":
    import sys
    print(rag_answer(" ".join(sys.argv[1:])))