"""Safe AST-based mathematical calculator tool (no eval/exec)."""

from __future__ import annotations

import ast
import math
import operator
from typing import Any

from safety.validator import ValidationError

_BINARY_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCTIONS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": lambda *args: sum(args),
    "sqrt": math.sqrt,
    "pow": pow,
    "log": math.log,
    "log10": math.log10,
    "ceil": math.ceil,
    "floor": math.floor,
}

_SAFE_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}


def _eval_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        raise ValidationError(f"Unsupported literal in expression: {node.value!r}")

    if isinstance(node, ast.Name):
        if node.id in _SAFE_CONSTANTS:
            return _SAFE_CONSTANTS[node.id]
        raise ValidationError(f"Unknown identifier '{node.id}' in mathematical expression.")

    if isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in _BINARY_OPS:
            raise ValidationError(f"Unsupported operator: {op_type.__name__}")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if op_type in (ast.Div, ast.FloorDiv, ast.Mod) and right == 0:
            raise ValidationError("Division by zero is not allowed.")
        if op_type is ast.Pow and abs(right) > 1000:
            raise ValidationError("Exponent exceeds safe limit (max 1000).")
        return _BINARY_OPS[op_type](left, right)

    if isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type not in _UNARY_OPS:
            raise ValidationError(f"Unsupported unary operator: {op_type.__name__}")
        return _UNARY_OPS[op_type](_eval_node(node.operand))

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCTIONS:
            func_name = getattr(node.func, "id", type(node.func).__name__)
            raise ValidationError(f"Function '{func_name}' is not permitted in calculator.")
        if node.keywords:
            raise ValidationError("Keyword arguments are not supported in calculator.")
        args = [_eval_node(arg) for arg in node.args]
        return _SAFE_FUNCTIONS[node.func.id](*args)

    raise ValidationError(f"Unsupported syntax element: {type(node).__name__}")


def run_calculator(expression: str, **_: Any) -> dict[str, Any]:
    """Safely evaluate a mathematical expression using an AST whitelist."""
    raw = (expression or "").strip()
    if not raw:
        raise ValidationError("Calculator requires a non-empty mathematical expression.")
    if len(raw) > 250:
        raise ValidationError("Expression is too long (max 250 characters).")

    # Normalize common human symbols
    normalized = raw.replace("^", "**").replace(",", "")
    try:
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise ValidationError(f"Invalid mathematical syntax: {exc.msg}") from exc

    result = _eval_node(tree)
    if isinstance(result, float):
        result_display = round(result, 6)
        if result_display.is_integer():
            result_display = int(result_display)
    else:
        result_display = result

    return {
        "status": "success",
        "tool": "calculator",
        "summary": f"Calculated `{raw}` = **{result_display}**",
        "data": {
            "expression": raw,
            "normalized_expression": normalized,
            "result": result_display,
        },
        "charts": [],
        "artifacts": [],
    }
