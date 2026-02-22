"""
Extract text from questionPaper.pdf and answerKey.pdf (per candidate folder).
Filters section headers and header/footer text; robust answer-key line parsing.
"""
from __future__ import annotations

import re
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import pdfplumber

# Header/footer and junk to strip from question paper text
_STEM_CLEAN_PATTERNS = [
    re.compile(r"Organizing\s+Institute\s*:\s*[^\n]+", re.I),
    re.compile(r"Page\s+\d+\s+of\s+\d+", re.I),
    re.compile(r"Page\s+\d+\s+of\s+\d+\s+of\s+\d+", re.I),
    re.compile(r"Humanities\s+&\s+Social\s+Sciences\s*\(\s*XH\s*\)", re.I),
    re.compile(r"\d+\s+of\s+\d+", re.I),  # "2 of 48" etc.
]
_OPTION_JUNK = re.compile(r"Organizing\s+Institute|Page\s+\d+\s+of", re.I)


def _clean_stem(text: str) -> str:
    """Remove header/footer and common PDF junk from stem text."""
    if not text:
        return ""
    for pat in _STEM_CLEAN_PATTERNS:
        text = pat.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _is_section_header_only(block: str) -> bool:
    """True if block is only a section header (e.g. 'Q.1 – Q.5 Carry ONE mark Each') or empty."""
    s = block.strip()
    if not s or len(s) < 3:
        return True
    # Section range line: "– Q.5 Carry ONE mark Each" or "Carry TWO marks Each"
    if re.match(r"^[–\-]?\s*Q\.\s*\d+\s+Carry\s+(ONE|TWO)\s+mark", s, re.I):
        return True
    if re.match(r"^Carry\s+(ONE|TWO)\s+marks?\s+Each\s*$", s, re.I):
        return True
    if re.match(r"^[–\-]\s*$", s):
        return True
    return False


def _strip_leading_section_headers(block: str) -> str:
    """Remove leading lines that are section headers (Q.x – Q.y Carry ... / Carry ... Each)."""
    lines = block.split("\n")
    out = []
    for line in lines:
        s = line.strip()
        if re.match(r"^[–\-]?\s*Q\.\s*\d+\s+Carry\s+(ONE|TWO)\s+mark", s, re.I):
            continue
        if re.match(r"^Carry\s+(ONE|TWO)\s+marks?\s+Each\s*$", s, re.I):
            continue
        if s == "–" or s == "-":
            continue
        out.append(line)
    return "\n".join(out).strip()


def find_pdfs(folder: str | Path, qp_pattern: str = "*questionPaper*.pdf", ak_pattern: str = "*answerKey*.pdf") -> tuple[Path | None, Path | None]:
    """Return (question_paper_path, answer_key_path) or (None, None)."""
    folder = Path(folder)
    qp = ak = None
    for f in folder.iterdir():
        if not f.suffix.lower() == ".pdf":
            continue
        name = f.name
        if fnmatch(name, qp_pattern) or ("question" in name.lower() and "paper" in name.lower()):
            qp = f
        if fnmatch(name, ak_pattern) or ("answer" in name.lower() and "key" in name.lower()):
            ak = f
    return (qp, ak)


def extract_question_paper(pdf_path: Path) -> list[dict[str, Any]]:
    """
    Extract questions in paper order. Excludes section headers and cleans stems/options.
    Returns list of { qno, stem, options, marks, type }.
    """
    questions: list[dict[str, Any]] = []
    marks_map: dict[int, int] = {}
    current_marks = 1
    with pdfplumber.open(pdf_path) as pdf:
        full_text = ""
        for page in pdf.pages:
            full_text += page.extract_text() or ""
            full_text += "\n"
    # Marks from "Q.x – Q.y Carry ONE mark" / "Carry TWO marks Each"
    for m in re.finditer(r"Q\.\s*(\d+)\s*[–\-]\s*Q\.\s*(\d+)\s+Carry\s+(ONE|TWO)\s+mark", full_text, re.I):
        start_q, end_q = int(m.group(1)), int(m.group(2))
        current_marks = 1 if "ONE" in m.group(3).upper() else 2
        for qno in range(start_q, end_q + 1):
            marks_map[qno] = current_marks
    for m in re.finditer(r"Carry\s+(ONE|TWO)\s+marks?\s+Each", full_text, re.I):
        current_marks = 1 if "ONE" in m.group(1).upper() else 2
    # Question blocks: "Q.1" ... until next "Q.2"
    q_pattern = re.compile(r"Q\.\s*(\d+)\s*(.*?)(?=Q\.\s*\d+|$)", re.S | re.I)
    for m in q_pattern.finditer(full_text):
        qno = int(m.group(1))
        block = m.group(2).strip()
        block = _strip_leading_section_headers(block)
        if _is_section_header_only(block):
            continue
        # Options (A) (B) (C) (D) or A. B. C. D. When option has image only, PDF may give header/footer as "text" -> use ""
        options = re.findall(r"\(([A-D])\)\s*([^\n(]+)|([A-D])\.\s*([^\n]+)", block)
        opt_texts = []
        for g in options:
            if g[0]:
                raw = g[1].strip()
                txt = _clean_stem(raw)
                if _OPTION_JUNK.search(txt) or _OPTION_JUNK.search(raw):
                    txt = ""
                opt_texts.append({"key": g[0], "text": txt or ""})
            elif g[2]:
                raw = g[3].strip()
                txt = _clean_stem(raw)
                if _OPTION_JUNK.search(txt) or _OPTION_JUNK.search(raw):
                    txt = ""
                opt_texts.append({"key": g[2], "text": txt or ""})
        stem = block
        for o in opt_texts:
            stem = stem.replace(f"({o['key']})", "").replace(o["text"], "").strip()
        stem = _clean_stem(stem)
        if not stem and not opt_texts:
            continue
        questions.append({
            "master_qno": qno,
            "stem": stem or block[:300],
            "master_options": opt_texts,
            "marks": marks_map.get(qno, current_marks),
            "type": "MCQ",
            "negative_true": True,
        })
    questions.sort(key=lambda x: x["master_qno"])
    if not questions and full_text:
        max_q = 0
        for m in re.finditer(r"Q\.\s*(\d+)", full_text):
            max_q = max(max_q, int(m.group(1)))
        for qno in range(1, max_q + 1):
            questions.append({"master_qno": qno, "stem": "", "master_options": [], "marks": 1, "type": "MCQ", "negative_true": True})
    return questions


def _parse_answer_key_line(line: str) -> dict[str, Any] | None:
    """
    Parse one answer key line. Returns { qno, type, key } or None.
    Tolerates extra columns and varying whitespace; key is last meaningful column.
    """
    line = line.strip()
    if not line or len(line) < 5:
        return None
    # Skip header/footer
    if re.match(r"^(Q\.\s*No\.|--+|Page\s+\d+|Answer\s+Key)", line, re.I):
        return None
    # Require: leading digits, then MCQ|MSQ|NAT (allow flexible spacing and extra columns)
    m = re.match(r"^\s*(\d+)\s+(MCQ|MSQ|NAT)\s+(.+)$", line, re.I)
    if not m:
        return None
    qno = int(m.group(1))
    qtype = m.group(2).upper()
    rest = m.group(3).strip()
    # Key: last token or last part. MCQ: single A-D. MSQ: A;C;D. NAT: "25 to 25" or "25.5 to 30"
    key: Any
    if qtype == "MCQ":
        # Last non-empty token that is a single letter A-D
        tokens = rest.split()
        key = "A"
        for t in reversed(tokens):
            t = t.upper().strip(".,;")
            if len(t) == 1 and t in "ABCD":
                key = t
                break
    elif qtype == "MSQ":
        # All letters A-D found in rest (handles "Sec2 A;C" or "A;C;D")
        key = re.findall(r"[A-Da-d]", rest)
        key = list(dict.fromkeys([c.upper() for c in key]))  # unique, order preserved
        if not key:
            key = []
    else:  # NAT
        range_m = re.search(r"([\d.-]+)\s+to\s+([\d.-]+)", rest)
        if range_m:
            try:
                key = {"min": float(range_m.group(1)), "max": float(range_m.group(2))}
            except ValueError:
                key = {"min": 0, "max": 0}
        else:
            key = {"min": 0, "max": 0}
    # Standardized output: correct_options (MCQ: string, MSQ: list, NAT: {min, max})
    correct_options: Any = key
    return {"master_qno": qno, "type": qtype, "correct_options": correct_options}


def extract_answer_key(pdf_path: Path) -> list[dict[str, Any]]:
    """
    Parse answer key table: Q. No., Q. Type, Section, Key/Range.
    MCQ: single letter. MSQ: semicolon-separated (A;C). NAT: "25 to 25" -> {min, max}.
    Uses permissive parsing to avoid losing rows.
    """
    rows: list[dict[str, Any]] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.splitlines():
                parsed = _parse_answer_key_line(line)
                if parsed:
                    rows.append(parsed)
    rows.sort(key=lambda x: x["master_qno"])
    return rows


def load_question_paper_and_answer_key(
    folder: str | Path,
    qp_pattern: str = "*questionPaper*.pdf",
    ak_pattern: str = "*answerKey*.pdf",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Find and load question paper + answer key from folder.
    Returns (question_paper, answer_key). Merge type from answer_key into question_paper.
    """
    folder = Path(folder)
    qp_path, ak_path = find_pdfs(folder, qp_pattern, ak_pattern)
    raw_paper = extract_question_paper(qp_path) if qp_path and qp_path.exists() else []
    answer_key = extract_answer_key(ak_path) if ak_path and ak_path.exists() else []
    # Align question_paper to answer_key: one question per answer_key row (dedupe by master_qno)
    question_paper = []
    if answer_key:
        seen_qno: set[int] = set()
        by_qno: dict[int, dict[str, Any]] = {}
        for q in raw_paper:
            qno = q.get("master_qno")
            if qno is not None and qno not in seen_qno:
                seen_qno.add(qno)
                by_qno[qno] = dict(q)
        for a in answer_key:
            qno = a["master_qno"]
            qtype = a["type"]
            neg = qtype == "MCQ"
            if qno in by_qno:
                q = by_qno[qno]
                q["type"] = qtype
                q["negative_true"] = neg
                question_paper.append(q)
            else:
                question_paper.append({
                    "master_qno": qno,
                    "stem": "",
                    "master_options": [],
                    "marks": 1,
                    "type": qtype,
                    "negative_true": neg,
                })
    elif raw_paper:
        question_paper = raw_paper
    return question_paper, answer_key
