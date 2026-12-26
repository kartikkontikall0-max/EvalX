import re
from typing import Dict, Any, List
from sympy import sympify

_BIG_O_RE = re.compile(r"(?i)\bO\s*\(\s*([^)]+)\s*\)")
_EQUATION_RE = re.compile(r"([A-Za-z0-9_\^\*\+\-\/\(\)\.\s]+=[A-Za-z0-9_\^\*\+\-\/\(\)\.\s]+)")
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])(-?\d+(?:\.\d+)?)\s*(%|ms|s|kb|mb|gb|tb|hz|khz|mhz|ghz|kg|g|m|cm|km|j|w|v|a|ohm)?\b", re.I)


def _norm_complexity(expr: str) -> str:
    return re.sub(r"\s+", "", expr.lower()).replace("**", "^")


def _try_solve_linear_or_simplify(eq: str):
    if "=" not in eq:
        return None
    lhs, rhs = eq.split("=", 1)
    try:
        expr = sympify(lhs.replace("^", "**")) - sympify(rhs.replace("^", "**"))
        return expr
    except Exception:
        return None


def verify_math_and_numeric_claims(model_answer: str, student_answer: str) -> Dict[str, Any]:
    """
    Verify algorithmic complexities (O(...)), numeric answers, and algebraic expressions
    so factually wrong formulas (e.g. O(n^2) vs O(log n)) are penalized instead of rewarded.
    """
    m_txt = model_answer or ""
    s_txt = student_answer or ""

    m_bigo = [_norm_complexity(x) for x in _BIG_O_RE.findall(m_txt)]
    s_bigo = [_norm_complexity(x) for x in _BIG_O_RE.findall(s_txt)]

    mismatches: List[str] = []
    matches: List[str] = []
    has_math_claims = False

    if m_bigo:
        has_math_claims = True
        for exp in m_bigo:
            if exp in s_bigo:
                matches.append(f"O({exp})")
            else:
                if s_bigo:
                    mismatches.append(f"Expected complexity O({exp}), student wrote {', '.join('O(' + c + ')' for c in s_bigo)}")
                else:
                    mismatches.append(f"Missing expected complexity O({exp})")

    # Check explicit numeric values when model answer contains short quantitative facts
    # (Skip list item numbers like "1. Education", "2) Business")
    def _clean_nums(txt: str):
        cleaned = re.sub(r"(?<!\()\b\d+[\.\)]\s+(?=[A-Za-z])", "", txt)
        vals = []
        for num, unit in _NUMBER_RE.findall(cleaned):
            vals.append((float(num), (unit or "").lower()))
        return vals

    m_nums = _clean_nums(m_txt)
    s_nums = _clean_nums(s_txt)
    if m_nums and len(m_txt.split()) <= 45:
        has_math_claims = True
        s_vals_only = [v[0] for v in s_nums]
        for mv, mu in m_nums:
            if any(abs(mv - sv) <= max(1e-4, abs(mv) * 0.01) for sv in s_vals_only):
                matches.append(f"{mv:g}{mu}")
            else:
                mismatches.append(f"Expected numeric value {mv:g}{mu}")

    # Check equation equivalence via SymPy when model answer contains equations
    m_eqs = [e.strip() for e in _EQUATION_RE.findall(m_txt) if any(ch.isdigit() or ch in "+-*/^" for ch in e)]
    s_eqs = [e.strip() for e in _EQUATION_RE.findall(s_txt) if any(ch.isdigit() or ch in "+-*/^" for ch in e)]
    if m_eqs and s_eqs:
        has_math_claims = True
        for meq in m_eqs:
            m_sym = _try_solve_linear_or_simplify(meq)
            if m_sym is None:
                continue
            eq_ok = False
            for seq in s_eqs:
                s_sym = _try_solve_linear_or_simplify(seq)
                if s_sym is not None:
                    try:
                        if (m_sym - s_sym).simplify() == 0 or (m_sym + s_sym).simplify() == 0:
                            eq_ok = True
                            break
                    except Exception:
                        pass
            if eq_ok:
                matches.append(meq)

    accuracy = 1.0
    if has_math_claims:
        total = len(matches) + len(mismatches)
        accuracy = (len(matches) / total) if total > 0 else 1.0

    return {
        "has_math_claims": has_math_claims,
        "matches": matches,
        "mismatches": mismatches,
        "math_accuracy": round(accuracy, 3),
    }
