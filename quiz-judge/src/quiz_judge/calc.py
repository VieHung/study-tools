"""`qj calc` — máy tính biểu thức an toàn (không exec/eval) để tính đáp án số thay vì tính nhẩm.

Hỗ trợ: + - * / // % ** ^ (= mũ), so sánh, số nguyên lớn, hằng pi e, và các hàm toán/số học
thường gặp trong đề (log2, log10, ln, sqrt, inv(a, m), gcd, powmod, comb, db/undb…).
"""
from __future__ import annotations

import ast
import math
import operator
import sys

MAX_POW = 10_000
MAX_BITS = 100_000   # số nguyên kết quả tối đa ~30 000 chữ số


def _inv(a: int, m: int) -> int:
    return pow(int(a), -1, int(m))


def _powmod(a, b, m):
    return pow(int(a), int(b), int(m))


def _log(x, base=None):
    return math.log(x) if base is None else math.log(x, base)


FUNCS = {
    "sqrt": math.sqrt, "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x), "exp": math.exp,
    "ln": math.log, "log": _log, "log2": math.log2, "log10": math.log10,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "atan2": math.atan2, "deg": math.degrees, "rad": math.radians,
    "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil, "min": min, "max": max, "sum": lambda *a: sum(a),
    "gcd": math.gcd, "lcm": math.lcm, "factorial": math.factorial, "comb": math.comb, "perm": math.perm,
    "inv": _inv, "powmod": _powmod, "int": int, "float": float,
    "db": lambda x: 10 * math.log10(x), "undb": lambda d: 10 ** (d / 10),
}
CONSTS = {"pi": math.pi, "e": math.e, "inf": math.inf}

BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
       ast.LShift: operator.lshift, ast.RShift: operator.rshift,
       ast.BitAnd: operator.and_, ast.BitOr: operator.or_}
UN = {ast.UAdd: operator.pos, ast.USub: operator.neg}
CMP = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
       ast.Gt: operator.gt, ast.GtE: operator.ge}


class CalcError(ValueError):
    pass


def _ev(n):
    if isinstance(n, ast.Expression):
        return _ev(n.body)
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
        return n.value
    if isinstance(n, ast.Name):
        if n.id in CONSTS:
            return CONSTS[n.id]
        raise CalcError(f"không biết tên “{n.id}”")
    if isinstance(n, ast.BinOp) and type(n.op) in BIN:
        a, b = _ev(n.left), _ev(n.right)
        if type(n.op) is ast.Pow and isinstance(b, (int, float)):
            if abs(b) > MAX_POW:
                raise CalcError("số mũ quá lớn")
            if isinstance(a, int) and isinstance(b, int) and b > 0 and abs(a) > 1 and a.bit_length() * b > MAX_BITS:
                raise CalcError("kết quả quá lớn")
        if type(n.op) is ast.LShift and isinstance(a, int) and isinstance(b, int) and (
                b > MAX_POW or a.bit_length() + b > MAX_BITS):
            raise CalcError("dịch bit quá lớn")
        v = BIN[type(n.op)](a, b)
        if isinstance(v, int) and v.bit_length() > MAX_BITS:
            raise CalcError("kết quả quá lớn")
        return v
    if isinstance(n, ast.UnaryOp) and type(n.op) in UN:
        return UN[type(n.op)](_ev(n.operand))
    if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in CMP:
        return CMP[type(n.ops[0])](_ev(n.left), _ev(n.comparators[0]))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
        args = [_ev(a) for a in n.args]
        if n.func.id in ("factorial", "comb", "perm") and any(abs(a) > MAX_POW for a in args):
            raise CalcError("đối số quá lớn")
        return FUNCS[n.func.id](*args)
    if isinstance(n, ast.Tuple):
        return tuple(_ev(e) for e in n.elts)
    raise CalcError(f"không hỗ trợ: {ast.dump(n)[:60]}")


def calc(expr: str):
    """Tính biểu thức. `^` là luỹ thừa (như máy tính bỏ túi), không phải XOR."""
    try:
        # `^` là luỹ thừa với đúng độ ưu tiên của `**` (Python coi ^ là XOR, ưu tiên thấp hơn +)
        tree = ast.parse(expr.strip().replace("^", "**"), mode="eval")
    except SyntaxError as e:
        raise CalcError(f"sai cú pháp: {e.msg}") from None
    try:
        return _ev(tree)
    except CalcError:
        raise
    except OverflowError:
        raise CalcError("tràn số (kết quả quá lớn)") from None
    except (ArithmeticError, ValueError, TypeError) as e:
        raise CalcError(str(e) or e.__class__.__name__) from None


def fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.12g}"
    if isinstance(v, int) and v.bit_length() > 13_000:   # > ~4000 chữ số: str() mặc định bị Python chặn
        lim = sys.get_int_max_str_digits()
        sys.set_int_max_str_digits(0)
        try:
            return str(v)
        finally:
            sys.set_int_max_str_digits(lim)
    return str(v)
