import json, os
from dotenv import load_dotenv
from openai import OpenAI
from app.rag import SYSTEM_PROMPT, build_context
from app.retrieve import retrieve
from app.tools import TOOL_FUNCS, TOOL_SCHEMAS

load_dotenv()
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                base_url=os.environ["OPENAI_BASE_URL"])
MODEL = os.environ.get("CHAT_MODEL", "qwen-plus")
MAX_ROUNDS = 3

def run_agent(question: str, history: list[dict] | None = None) -> str:
    hits = retrieve(question)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history or []
    messages.append({"role": "user", "content":
        f"【参考资料】\n{build_context(hits)}\n\n【问题】{question}"})

    for _ in range(MAX_ROUNDS):
        resp = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS,
            temperature=0.1)
        msg = resp.choices[0].message
        if not msg.tool_calls:                    # 模型给出答案
            messages.append({"role": "assistant", "content": msg.content})
            return msg.content
        
        messages.append(msg)                      # 记录 assistant 的 tool_calls
        for tc in msg.tool_calls:                 # 逐个执行并回填
            fn = TOOL_FUNCS.get(tc.function.name)
            try:
                args = json.loads(tc.function.arguments or "{}")
                result = fn(**args) if fn else f"未知工具: {tc.function.name}"
            except Exception as e:                # 工具异常 → 错误信息回填，不崩溃
                result = f"工具执行出错: {type(e).__name__}: {e}"
            messages.append({"role": "tool",
                             "tool_call_id": tc.id, "content": str(result)})
    return "（达到最大工具调用轮数，未能得到最终答案）"

if __name__ == "__main__":
    import sys
    print(run_agent(" ".join(sys.argv[1:])))