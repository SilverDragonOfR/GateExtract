"""
Match response sheet to question paper using HTML and image filenames only.

Filenames encode actual question number and option:
- Question image: *<qno>q.png or *<qno>qv1.png  -> paper question number
- Option image (MCQ/MSQ): *<qno><option>.png    -> paper qno and option letter (A–D)
No OCR; mapping is purely from parsed HTML + filename conventions.
"""
from __future__ import annotations

import logging
from typing import Any

from .filename_parser import get_question_number_from_path, get_option_from_path

logger = logging.getLogger(__name__)

LETTER_TO_IDX = {"A": 0, "B": 1, "C": 2, "D": 3}


def match_response_to_paper(
    parsed: dict[str, Any],
    question_paper: list[dict[str, Any]],
    answer_key: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Build mapped attempts from parsed HTML using image filenames only.

    For each response question block:
    - Question image path (e.g. ...6q.png) -> paper question number 6
    - Selected option image path (e.g. ...6b.png) -> candidate chose option B for Q6

    Returns list in question paper order: { paper_qno, type, attempted,
    chosen_option_indices or nat_value }.
    """
    response_questions = parsed.get("questions", [])
    ak_by_qno = {r["master_qno"]: r for r in answer_key}

    qno_to_chosen_indices: dict[int, list[int]] = {}
    qno_to_chosen_letters: dict[int, list[str]] = {}
    qno_to_nat: dict[int, Any] = {}
    qno_attempted_from_question_img: set[int] = set()

    for r_idx, rq in enumerate(response_questions):
        q_img = rq.get("question_image_path") or ""
        master_qno = get_question_number_from_path(q_img)
        if master_qno is not None:
            qno_attempted_from_question_img.add(master_qno)
            logger.debug(
                "Response block %d: question image '%s' maps to paper question number %d.",
                r_idx + 1,
                q_img,
                master_qno,
            )
        if rq.get("type") == "NAT" and master_qno is not None and rq.get("given_answer") is not None:
            qno_to_nat[master_qno] = rq["given_answer"]
            logger.debug(
                "Response block %d: NAT numerical answer %.2f mapped to paper question %d.",
                r_idx + 1,
                rq["given_answer"],
                master_qno,
            )

        for opt in rq.get("options", []):
            if not opt.get("selected"):
                continue
            img_path = opt.get("image_path") or ""
            parsed_opt = get_option_from_path(img_path)
            if parsed_opt is None:
                continue
            qno, letter = parsed_opt
            idx = LETTER_TO_IDX.get(letter, 0)
            if qno not in qno_to_chosen_indices:
                qno_to_chosen_indices[qno] = []
                qno_to_chosen_letters[qno] = []
            if idx not in qno_to_chosen_indices[qno]:
                qno_to_chosen_indices[qno].append(idx)
                qno_to_chosen_letters[qno].append(letter)
            logger.debug(
                "Response block %d: selected option image '%s' maps to paper question %d, option %s.",
                r_idx + 1,
                img_path,
                qno,
                letter,
            )

    result: list[dict[str, Any]] = []
    for qp in question_paper:
        master_qno = qp["master_qno"]
        ak = ak_by_qno.get(master_qno, {})
        qtype = ak.get("type", qp.get("type", "MCQ"))

        chosen_indices = sorted(set(qno_to_chosen_indices.get(master_qno, [])))
        chosen_letters = sorted(set(qno_to_chosen_letters.get(master_qno, [])))
        attempted = bool(chosen_indices) or (master_qno in qno_attempted_from_question_img and qtype == "NAT")
        master_given_answer = qno_to_nat.get(master_qno) if qtype == "NAT" else None

        result.append({
            "master_qno": master_qno,
            "type": qtype,
            "attempted": attempted,
            "master_chosen_option": chosen_letters,
            "master_given_answer": master_given_answer,
            "chosen_option_indices": chosen_indices,
        })

    n_attempted = sum(1 for r in result if r["attempted"])
    logger.info("Mapped %d questions; %d attempted (from filenames).", len(result), n_attempted)
    return result
