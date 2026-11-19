import ast, operator as op
from datetime import datetime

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

TOOL_FUNCS = {"calculator": calculator, "get_current_time": get_current_time}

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
}]