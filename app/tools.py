import ast, operator as op
from datetime import datetime

from app.retrieve import retrieve
from app.rag import build_context

_ALLOWED = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul,
            ast.Div: op.truediv, ast.Pow: op.pow, ast.Mod: op.mod,
            ast.USub: op.neg}

def _safe_eval(node):
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED:
        return _ALLOWED[type(node.op)](_safe_eval(node.left),
                                       _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED:
        return _ALLOWED[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"不支持的表达式节点: {ast.dump(node)}")

def calculator(expression: str) -> str:
    return str(_safe_eval(ast.parse(expression, mode="eval")))

def get_current_time() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S %A")

def search_notes(query: str, top_k: int = 3) -> str:
    """第二跳检索：模型自己决定关键词再查一次，用于首轮资料不足时补证。"""
    hits = retrieve(query, top_k=max(1, min(int(top_k), 8)))
    if not hits:
        return "没有检索到任何内容，请换一组关键词再试。"
    return f"检索词「{query}」命中 {len(hits)} 段：\n\n{build_context(hits)}"

TOOL_FUNCS = {"calculator": calculator, "get_current_time": get_current_time,
              "search_notes": search_notes}

TOOL_SCHEMAS = [{
    "type": "function",
    "function": {
        "name": "calculator",
        "description": "计算数学表达式。当用户的问题涉及任何数值计算（加减乘除、幂、取余）时必须调用本工具，不要自己心算。",
        "parameters": {
            "type": "object",
            "properties": {"expression": {
                "type": "string",
                "description": "合法的数学表达式，如 '123*456' 或 '(2+3)**4'"}},
            "required": ["expression"],
        },
    },
}, {
    "type": "function",
    "function": {
        "name": "get_current_time",
        "description": "获取当前日期和时间。当用户问到'今天几号''现在几点'等时间问题时调用。",
        "parameters": {"type": "object", "properties": {}},
    },
}, {
    "type": "function",
    "function": {
        "name": "search_notes",
        "description": (
            "在笔记库中按关键词再检索一次资料。"
            "仅当你已经拿到的【参考资料】不足以完整回答问题时调用——"
            "换成更具体的关键词、子话题词或另一份笔记里可能出现的措辞再查。"
            "资料已经够用就不要调用；不要用同一批关键词重复查询。"),
        "parameters": {
            "type": "object",
            "properties": {"query": {
                "type": "string",
                "description": "新的检索关键词，应不同于已用过的提问原句"},
                "top_k": {"type": "integer", "description": "返回段数，1~8，默认 3"}},
            "required": ["query"],
        },
    },
}]

BASE_TOOL_SCHEMAS = [
    tool for tool in TOOL_SCHEMAS
    if tool["function"]["name"] != "search_notes"
]