from typing import Dict, Any, List, Optional


def compute_combined_score(
    written_eval: Dict[str, Any],
    diagram_evals: Optional[List[Dict[str, Any]]],
    max_marks: float,
    diagram_expected: bool = False,
    diagram_max_marks: float = 0.0,
) -> Dict[str, Any]:
    """
    Combine written explanation marks and diagram marks without exceeding max_marks
    or double-counting overlapping concepts.
    """
    max_marks = max(0.0, float(max_marks or 0.0))
    diagram_evals = diagram_evals or []

    # Determine effective split between written & diagram marks
    eff_diag_max = float(diagram_max_marks or 0.0)
    if eff_diag_max <= 0 and (diagram_expected or diagram_evals) and max_marks >= 5:
        eff_diag_max = round(max_marks * 0.30, 2)
    eff_diag_max = min(eff_diag_max, max_marks)
    eff_written_max = max(0.0, round(max_marks - eff_diag_max, 2))

    written_ratio = (
        float(written_eval.get("ai_suggested_marks", 0.0)) / float(written_eval.get("max_marks") or 1.0)
        if written_eval.get("max_marks", 0) > 0
        else 0.0
    )
    written_marks = round(written_ratio * eff_written_max, 2) if eff_diag_max > 0 else float(written_eval.get("ai_suggested_marks", 0.0))

    diagram_marks = 0.0
    if eff_diag_max > 0 and diagram_evals:
        # Average across diagrams if multiple diagrams support the same answer, capped at eff_diag_max
        diag_ratios = []
        for de in diagram_evals:
            dmax = float(de.get("max_diagram_marks") or eff_diag_max or 1.0)
            diag_ratios.append(min(1.0, float(de.get("suggested_marks", 0.0)) / max(dmax, 1e-6)))
        best_diag_ratio = max(diag_ratios) if len(diag_ratios) == 1 else (sum(diag_ratios) / len(diag_ratios))
        diagram_marks = round(min(eff_diag_max, best_diag_ratio * eff_diag_max), 2)

    combined = round(min(max_marks, written_marks + diagram_marks), 2)
    return {
        "written_max_marks": eff_written_max,
        "written_marks": written_marks,
        "diagram_max_marks": eff_diag_max,
        "diagram_marks": diagram_marks,
        "combined_marks": combined,
        "max_marks": max_marks,
    }
