import json, os
from dotenv import load_dotenv
from openai import OpenAI
from app.rag import SYSTEM_PROMPT, TOP_K, build_context
from app.retrieve import retrieve
from app.tools import TOOL_FUNCS, TOOL_SCHEMAS, BASE_TOOL_SCHEMAS

load_dotenv()
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                base_url=os.environ["OPENAI_BASE_URL"])
MODEL = os.environ.get("CHAT_MODEL", "qwen-plus")
MAX_ROUNDS = 3

AGENT_ADDENDUM = """
补充规则——按此顺序决策，不要跳步：
1. 先判断【参考资料】是否足以完整回答问题。够用就直接作答，不必调用工具。
2. 若判断为"不够"，**先调用 search_notes**（换更具体的关键词、子话题词，或问题
   涉及不同方面时分多次查询），再基于补查结果重新判断。
3. 只有执行过补查、结果仍不相关时，才允许使用"笔记中未找到相关内容"这一出口。
未调用过 search_notes 就直接回复未找到，属于违规跳步。
4. 最终回复只写结论与来源标注（格式：来源：文件名 > 标题）。不要复述检索过程，
   不要出现"现在我们有了新片段""片段2 与本问题无关可忽略"这类内部工作汇报。"""

def run_agent(question: str, history: list[dict] | None = None,
              stats: dict | None = None, top_k: int = TOP_K, enable_search_notes: bool = False) -> str:
    """stats 传入空字典则回填工具调用明细，验证补检是否真的发生。"""
    hits = retrieve(question, top_k=top_k)
    if enable_search_notes:
        system_prompt = SYSTEM_PROMPT + AGENT_ADDENDUM
    else:
        system_prompt = SYSTEM_PROMPT + """
    当前为默认模式，仅开放 calculator 和 get_current_time。
    不具备二次笔记检索能力。
    如果参考资料不足以回答问题，必须按照系统规则拒答，
    不要声称已经执行过二次检索。
    """
    
    messages = [{"role": "system", "content": system_prompt}]
    messages += history or []
    messages.append({"role": "user", "content":
        f"【参考资料】\n{build_context(hits)}\n\n【问题】{question}"})

    available_tools = (
        TOOL_SCHEMAS if enable_search_notes
        else BASE_TOOL_SCHEMAS)

    for _ in range(MAX_ROUNDS):
        resp = client.chat.completions.create(
            model=MODEL, messages=messages, tools=available_tools,
            temperature=0)
        msg = resp.choices[0].message
        if not msg.tool_calls:                    # 模型给出答案
            messages.append({"role": "assistant", "content": msg.content})
            return msg.content
        
        messages.append(msg)                      # 记录 assistant 的 tool_calls
        for tc in msg.tool_calls:                 # 逐个执行并回填
            fn = TOOL_FUNCS.get(tc.function.name)
            if stats is not None:                 # 留痕：证明模型真的调过工具
                stats.setdefault("tool_calls", []).append(
                    {"name": tc.function.name,
                     "args": tc.function.arguments})
            try:
                args = json.loads(tc.function.arguments or "{}")
                result = fn(**args) if fn else f"未知工具: {tc.function.name}"
            except Exception as e:                # 工具异常 → 错误信息回填
                result = f"工具执行出错: {type(e).__name__}: {e}"
            messages.append({"role": "tool",
                             "tool_call_id": tc.id, "content": str(result)})
    return "（达到最大工具调用轮数，未能得到最终答案）"

if __name__ == "__main__":
    import sys
    print(run_agent(" ".join(sys.argv[1:])))