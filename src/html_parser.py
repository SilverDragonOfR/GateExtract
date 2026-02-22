"""
Parse GATE response sheet HTML: candidate details and questions with image refs.
Uses filename convention (*<qno>q.png, *<qno><option>.png) to separate question image from options.
Extracts per-question metadata: Q number, Question Type, Question ID, Status, Chosen Option.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from .filename_parser import get_question_number_from_path, get_option_from_path


def parse_response_html(html_path: str | Path) -> dict[str, Any]:
    """
    Parse the response HTML file. Extract candidate details and questions
    (question image path, option image paths, selected/attempted state).
    """
    html_path = Path(html_path)
    folder = html_path.parent
    with open(html_path, "r", encoding="utf-8", errors="replace") as f:
        soup = BeautifulSoup(f.read(), "lxml")

    candidate_details = _extract_candidate_details(soup)
    questions = _extract_questions(soup, folder, html_path)
    return {
        "candidate_details": candidate_details,
        "questions": questions,
        "html_path": str(html_path),
    }


def _extract_candidate_details(soup: BeautifulSoup) -> dict[str, str]:
    """Extract candidate info from main-info-pnl / main-info-tbl."""
    details: dict[str, str] = {}
    pnl = soup.find(class_=re.compile(r"main-info-pnl"))
    if not pnl:
        return details
    # Exam title often in a span/strong
    title_el = pnl.find("span") or pnl.find("strong")
    if title_el:
        details["exam_title"] = title_el.get_text(strip=True)
    tbl = pnl.find("table", class_=re.compile(r"main-info-tbl")) or pnl.find("table")
    if not tbl:
        return details
    for row in tbl.find_all("tr"):
        cells = row.find_all(["td", "th"])
        if len(cells) >= 2:
            key = cells[0].get_text(strip=True).rstrip(":").strip() or f"field_{len(details)}"
            val = cells[1].get_text(strip=True)
            if key:
                details[key] = val
        elif len(cells) == 1:
            text = cells[0].get_text(strip=True)
            if text and ":" in text:
                k, _, v = text.partition(":")
                details[k.strip()] = v.strip()
    return details


def _extract_questions(soup: BeautifulSoup, folder: Path, html_path: Path) -> list[dict[str, Any]]:
    """Extract question blocks: type, question image path, options (image path, selected)."""
    questions: list[dict[str, Any]] = []
    # Question blocks can be in .question-pnl, .qstn-row, or inside .grp-cntnr
    question_containers = soup.find_all(class_=re.compile(r"question-pnl|qstn-row"))
    if not question_containers:
        # Fallback: look for grp-cntnr (section) and then any table or div that has qstn/ans
        for grp in soup.find_all(class_=re.compile(r"grp-cntnr")):
            for row in grp.find_all(class_=re.compile(r"rw|qstn-row|questionRowTbl")):
                q = _parse_question_block(row, folder, html_path)
                if q:
                    questions.append(q)
        if questions:
            return questions
        # Last fallback: find all tables that look like question rows
        for tbl in soup.find_all("table", class_=re.compile(r"questionRowTbl|menu-tbl")):
            for row in tbl.find_all("tr"):
                q = _parse_question_block(row, folder, html_path)
                if q:
                    questions.append(q)
        return questions

    for block in question_containers:
        q = _parse_question_block(block, folder, html_path)
        if q:
            questions.append(q)
    if not questions:
        # Fallback: any tr with at least one img (e.g. question row table)
        for tr in soup.find_all("tr"):
            if tr.find("img"):
                q = _parse_question_block(tr, folder, html_path)
                if q and (q.get("question_image_path") or q.get("options")):
                    questions.append(q)
    return questions


# Metadata patterns: Q.1, Question Type, Chosen Option (A or A,D for MSQ), Given Answer (NAT)
_RE_RESPONSE_QNO = re.compile(r"Q\.\s*(\d+)", re.I)
_RE_QUESTION_TYPE = re.compile(r"Question\s+Type\s*:\s*(\w+)", re.I)
_RE_QUESTION_ID = re.compile(r"Question\s+ID\s*:\s*(\S+)", re.I)
_RE_STATUS = re.compile(r"Status\s*:\s*(\w+)", re.I)
# Chosen Option: A (MCQ) or A,D / A, D (MSQ)
_RE_CHOSEN_OPTION = re.compile(r"Chosen\s+Option\s*:\s*([A-Da-d\s,]+)", re.I)
# Given Answer: 30 (NAT)
_RE_GIVEN_ANSWER = re.compile(r"Given\s+Answer\s*:\s*([\d.-]+)", re.I)


def _extract_question_metadata(block) -> dict[str, Any]:
    """Extract Q number, Question Type, Question ID, Status, Chosen Option, Given Answer from block text."""
    text = block.get_text(separator=" ", strip=True)
    out: dict[str, Any] = {
        "response_qno": None,
        "question_type_label": None,
        "question_id": None,
        "status": None,
        "chosen_option": None,  # list of "A","B","C","D" (one for MCQ, multiple for MSQ)
        "given_answer": None,   # float for NAT
    }
    m = _RE_RESPONSE_QNO.search(text)
    if m:
        out["response_qno"] = int(m.group(1))
    m = _RE_QUESTION_TYPE.search(text)
    if m:
        out["question_type_label"] = m.group(1).strip().upper()
    m = _RE_QUESTION_ID.search(text)
    if m:
        out["question_id"] = m.group(1).strip()
    m = _RE_STATUS.search(text)
    if m:
        out["status"] = m.group(1).strip()
    m = _RE_CHOSEN_OPTION.search(text)
    if m:
        letters = [x.strip().upper() for x in m.group(1).split(",") if x.strip().upper() in ("A", "B", "C", "D")]
        out["chosen_option"] = letters if letters else None
    m = _RE_GIVEN_ANSWER.search(text)
    if m:
        try:
            out["given_answer"] = float(m.group(1).strip())
        except ValueError:
            out["given_answer"] = None
    return out


def _is_question_image_path(path: str) -> bool:
    """True if path looks like *<qno>q.png or *<qno>qv1.png."""
    return get_question_number_from_path(path) is not None


def _is_option_image_path(path: str) -> bool:
    """True if path looks like *<qno><option>.png (option A–D)."""
    return get_option_from_path(path) is not None


def _parse_question_block(block, folder: Path, html_path: Path) -> dict[str, Any] | None:
    """Parse one question block: question_image_path (by filename), options (option images only), metadata."""
    metadata = _extract_question_metadata(block)
    chosen_option_from_html = metadata.get("chosen_option")

    # Collect all imgs in block with resolved path and selected-from-CSS
    all_imgs: list[tuple[str, bool]] = []
    for img in block.find_all("img"):
        if not img.get("src"):
            continue
        src = _resolve_src(img["src"], html_path, folder)
        selected = False
        for ancestor in list(img.parents) + ([img.parent] if img.parent else []):
            if ancestor == block:
                break
            if ancestor is None:
                continue
            cls = " ".join((ancestor.get("class") or [])).lower()
            if any(x in cls for x in ("rightans", "wrngans", "selected", "marked", "chosen", "tick", "cross", "check")):
                selected = True
                break
        all_imgs.append((src, selected))

    # Question image: first img that matches *<qno>q.png or *<qno>qv1.png (don't put in options)
    q_img_src = None
    for src, _ in all_imgs:
        if _is_question_image_path(src):
            q_img_src = src
            break
    # Also try structural hint (qstnImg / qstn-body) if we still don't have one
    if not q_img_src:
        for cls in ("qstnImg", "qstn-body", "qstn-lbl"):
            el = block.find(class_=re.compile(re.escape(cls)))
            if el:
                img = el.find("img")
                if img and img.get("src"):
                    q_img_src = _resolve_src(img["src"], html_path, folder)
                    break
        if not q_img_src and block.name == "tr":
            for cell in block.find_all(["td", "div"]):
                img = cell.find("img")
                if img and img.get("src") and "qstn" in (img.get("class") or []):
                    q_img_src = _resolve_src(img["src"], html_path, folder)
                    break

    # Options: only imgs that match *<qno><option>.png; exclude question image (keep DOM order = response A,B,C,D)
    options: list[dict[str, Any]] = []
    for src, selected_css in all_imgs:
        if _is_question_image_path(src):
            continue
        if not _is_option_image_path(src):
            continue
        options.append({"image_path": src, "selected": selected_css})
    # Chosen Option in HTML = option(s) as shown to candidate: A = 1st, B = 2nd, etc. (MCQ: one; MSQ: e.g. A,D)
    chosen_list = chosen_option_from_html if isinstance(chosen_option_from_html, list) else ([chosen_option_from_html] if chosen_option_from_html in ("A", "B", "C", "D") else [])
    for letter in chosen_list:
        if letter in ("A", "B", "C", "D"):
            idx = ord(letter) - ord("A")
            if 0 <= idx < len(options):
                options[idx]["selected"] = True

    # Type: prefer metadata "Question Type : MCQ/MSQ/NAT", then section label
    qtype = (metadata.get("question_type_label") or "").strip() or "MCQ"
    if qtype not in ("MCQ", "MSQ", "NAT"):
        qtype = "MCQ"
    section = block.find_parent(class_=re.compile(r"grp-cntnr|section-cntnr"))
    if section and qtype == "MCQ":
        lbl = section.find(class_=re.compile(r"grp-lbl|section-lbl"))
        if lbl:
            t = lbl.get_text(strip=True).upper()
            if "MSQ" in t:
                qtype = "MSQ"
            elif "NAT" in t:
                qtype = "NAT"
    given_answer = metadata.get("given_answer")
    attempted = any(o.get("selected") for o in options) or (qtype == "NAT" and ((metadata.get("status") or "").lower() == "answered" or given_answer is not None))
    if not q_img_src and not options and not (qtype == "NAT" and given_answer is not None):
        return None
    return {
        "type": qtype,
        "question_image_path": q_img_src or "",
        "options": options,
        "attempted": attempted,
        "response_qno": metadata.get("response_qno"),
        "question_id": metadata.get("question_id"),
        "status": metadata.get("status"),
        "chosen_option": metadata.get("chosen_option"),
        "given_answer": given_answer,
    }


def _resolve_src(src: str, html_path: Path, folder: Path) -> str:
    """Resolve image src to absolute path; return path as string for JSON."""
    src = src.strip()
    if not src:
        return ""
    if src.startswith("http"):
        return src
    if src.startswith("file://"):
        return src
    # Relative to HTML file
    base = html_path.parent
    resolved = (base / src).resolve()
    try:
        return str(resolved.relative_to(folder))
    except ValueError:
        return str(resolved)
