"""
GATE-style scoring: MCQ (negative marking), MSQ/NAT (full or 0).
Output: total_score, statistics, sections, per_question_scores (standardized keys).
"""
from __future__ import annotations

from typing import Any

LETTER_TO_IDX = {"A": 0, "B": 1, "C": 2, "D": 3}


def compute_score(
    mapped_attempts: list[dict[str, Any]],
    answer_key: list[dict[str, Any]],
    question_paper: list[dict[str, Any]],
    negative_marking_divisor: int = 3,
    wrong_2mark_mcq_numerator: int = 2,
) -> dict[str, Any]:
    """
    Compute per-question score, total, statistics, and sections.
    Uses master_qno, correct_options (MCQ: string, MSQ: list, NAT: {min,max}).
    """
    ak_by_qno = {r["master_qno"]: r for r in answer_key}
    qp_by_qno = {q["master_qno"]: q for q in question_paper}
    per_question: list[dict[str, Any]] = []
    total = 0.0
    for m in mapped_attempts:
        master_qno = m["master_qno"]
        ak = ak_by_qno.get(master_qno, {})
        qp = qp_by_qno.get(master_qno, {})
        marks = qp.get("marks", 1)
        qtype = ak.get("type", m.get("type", "MCQ"))
        score = _score_one(m, ak, qtype, marks, negative_marking_divisor, wrong_2mark_mcq_numerator)
        total += score
        per_question.append({
            "master_qno": master_qno,
            "type": qtype,
            "marks": marks,
            "score": round(score, 2),
            "attempted": m.get("attempted", False),
        })

    # Statistics
    total_questions = len(mapped_attempts)
    attempted = sum(1 for m in mapped_attempts if m.get("attempted"))
    total_marks = sum(qp.get("marks", 1) for qp in question_paper)
    correct = sum(1 for p in per_question if p["score"] > 0)
    wrong = sum(1 for p in per_question if p["attempted"] and p["score"] <= 0 and p["type"] == "MCQ")
    not_attempted = total_questions - attempted
    statistics = {
        "total_questions": total_questions,
        "attempted": attempted,
        "not_attempted": not_attempted,
        "correct": correct,
        "wrong": wrong,
        "total_marks": total_marks,
        "total_score": round(total, 2),
    }
    # Sections: by type (MCQ, MSQ, NAT)
    by_type: dict[str, dict[str, Any]] = {}
    for p in per_question:
        t = p["type"]
        if t not in by_type:
            by_type[t] = {"count": 0, "attempted": 0, "correct": 0, "score": 0.0, "marks": 0}
        by_type[t]["count"] += 1
        by_type[t]["marks"] += p["marks"]
        by_type[t]["score"] += p["score"]
        if p["attempted"]:
            by_type[t]["attempted"] += 1
        if p["score"] > 0:
            by_type[t]["correct"] += 1
    sections = [{"name": k, **v} for k, v in sorted(by_type.items())]

    return {
        "total_score": round(total, 2),
        "statistics": statistics,
        "sections": sections,
        "per_question_scores": per_question,
    }


def _score_one(
    m: dict[str, Any],
    ak: dict[str, Any],
    qtype: str,
    marks: int,
    div: int,
    two_mark_num: int,
) -> float:
    correct_options = ak.get("correct_options", ak.get("key"))
    attempted = m.get("attempted", False)
    if qtype == "MCQ":
        if not attempted:
            return 0.0
        chosen = m.get("chosen_option_indices", [])
        key = correct_options if isinstance(correct_options, str) else (correct_options[0] if correct_options else "A")
        correct_idx = LETTER_TO_IDX.get((key or "A").upper(), 0)
        if len(chosen) != 1:
            return -_wrong_penalty(marks, div, two_mark_num)
        if chosen[0] == correct_idx:
            return float(marks)
        return -_wrong_penalty(marks, div, two_mark_num)
    if qtype == "MSQ":
        if not attempted:
            return 0.0
        correct_set = set()
        key_list = correct_options if isinstance(correct_options, list) else [correct_options] if correct_options else []
        for k in key_list:
            correct_set.add(LETTER_TO_IDX.get((str(k).strip().upper() or "A")[0], 0))
        chosen_set = set(m.get("chosen_option_indices", []))
        if chosen_set == correct_set:
            return float(marks)
        return 0.0
    if qtype == "NAT":
        if not attempted:
            return 0.0
        val = m.get("master_given_answer", m.get("nat_value"))
        if val is None:
            return 0.0
        key = correct_options if isinstance(correct_options, dict) else {}
        if isinstance(key, dict):
            lo, hi = key.get("min", 0), key.get("max", 0)
            if lo <= val <= hi:
                return float(marks)
        return 0.0
    return 0.0


def _wrong_penalty(marks: int, div: int, two_mark_num: int) -> float:
    if marks >= 2:
        return two_mark_num / div
    return 1.0 / div
