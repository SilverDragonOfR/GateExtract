"""
Extract from questionPaper.pdf and answerKey.pdf (per candidate folder).
- questionPaper.pdf: only marks are extracted (parsing "Q.x – Q.y Carry ONE/TWO marks Each" lines).
  No question text, stems, or options are extracted.
- answerKey.pdf: full answer key parsing (Q. No., type, key).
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

# Junk to remove from full question paper text (before parsing marks and blocks):
# - END OF QUESTION PAPER, Organizing Institute, Page N of M (also in _STEM_CLEAN)
# - Q.x – Q.y MCQ / MSQ / NAT lines that do NOT carry marks info
# - GATE subject/paper names e.g. Biotechnology (BT), Psychology (XH-C5), General Aptitude (GA)
_QP_FULLTEXT_CLEAN_PATTERNS = [
    re.compile(r"END\s+OF\s+QUESTION\s+PAPER", re.I),
    re.compile(r"Organizing\s+Institute\s*:\s*[^\n]+", re.I),
    re.compile(r"Page\s+\d+\s+of\s+\d+(?:\s+of\s+\d+)?", re.I),
    # Q.36 – Q.40 MCQ, Q.41 – Q.65 MSQ / NAT, Q.41 – Q.45 MSQ (range + type only, no "Carry")
    re.compile(r"Q\.\s*\d+\s*[–\-]\s*Q\.\s*\d+\s+(?:MCQ|MSQ(?:\s*/\s*NAT)?)\s*(?:\s*/\s*NAT)?\s*\n?", re.I),
    # GATE subject/paper names e.g. "Biotechnology (BT)", "General Aptitude (GA)" - exclude (MCQ)/(MSQ)/(NAT)
    re.compile(
        r"[A-Za-z][A-Za-z0-9\s&'\-]+\(\s*(?!MCQ|MSQ|NAT)(?:[A-Z]{2}(?:\s*-\s*[A-Z0-9]+)?)\s*\)",
        re.I,
    ),
]
_OPTION_JUNK = re.compile(r"Organizing\s+Institute|Page\s+\d+\s+of", re.I)


def _clean_question_paper_full_text(text: str) -> str:
    """Remove junk lines from full question paper text before parsing marks and blocks."""
    if not text:
        return ""
    for pat in _QP_FULLTEXT_CLEAN_PATTERNS:
        text = pat.sub("\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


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
    # Section range: full line "Q.1 – Q.5 Carry ONE mark Each" or continuation "– Q.5 Carry ..." or "Carry TWO marks Each"
    if re.match(r"^Q\.\s*\d+\s*[–\-]\s*Q\.\s*\d+\s+Carry\s+(ONE|TWO)\s+marks?\s+Each(?:\s*\((?:MCQ|MSQ)\))?\s*$", s, re.I):
        return True
    if re.match(r"^[–\-]\s*Q\.\s*\d+\s+Carry\s+(ONE|TWO)\s+marks?\s+Each(?:\s*\((?:MCQ|MSQ)\))?\s*$", s, re.I):
        return True
    if re.match(r"^Carry\s+(ONE|TWO)\s+marks?\s+Each(?:\s*\((?:MCQ|MSQ)\))?\s*$", s, re.I):
        return True
    if re.match(r"^[–\-]\s*$", s):
        return True
    return False


def _strip_leading_section_headers(block: str) -> str:
    """Remove leading lines that are section headers (Q.x – Q.y Carry ... Each or ... Each (MCQ)/(MSQ))."""
    lines = block.split("\n")
    out = []
    for line in lines:
        s = line.strip()
        if re.match(r"^Q\.\s*\d+\s*[–\-]\s*Q\.\s*\d+\s+Carry\s+(ONE|TWO)\s+marks?\s+Each(?:\s*\((?:MCQ|MSQ)\))?\s*$", s, re.I):
            continue
        if re.match(r"^[–\-]\s*Q\.\s*\d+\s+Carry\s+(ONE|TWO)\s+marks?\s+Each(?:\s*\((?:MCQ|MSQ)\))?\s*$", s, re.I):
            continue
        if re.match(r"^Carry\s+(ONE|TWO)\s+marks?\s+Each(?:\s*\((?:MCQ|MSQ)\))?\s*$", s, re.I):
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


def extract_marks_from_question_paper(pdf_path: Path) -> dict[int, int]:
    """
    Extract only question marks from questionPaper.pdf by parsing lines like:
    Q.36 – Q.65 Carry TWO marks Each
    Q.1 – Q.5 Carry ONE mark Each
    Q.11 – Q.35 Carry ONE mark Each (MCQ)
    Q.27 – Q.30 Carry ONE mark Each (MSQ)
    Returns dict mapping question number -> marks (1 or 2). Questions not found default to 1.
    """
    marks_map: dict[int, int] = {}
    if not pdf_path or not pdf_path.exists():
        return marks_map
    with pdfplumber.open(pdf_path) as pdf:
        full_text = ""
        for page in pdf.pages:
            full_text += page.extract_text() or ""
            full_text += "\n"
    full_text = _clean_question_paper_full_text(full_text)
    for m in re.finditer(
        r"Q\.\s*(\d+)\s*[–\-]\s*Q\.\s*(\d+)\s+Carry\s+(ONE|TWO)\s+marks?\s+Each(?:\s*\((?:MCQ|MSQ)\))?",
        full_text,
        re.I,
    ):
        start_q, end_q = int(m.group(1)), int(m.group(2))
        mark = 1 if "ONE" in m.group(3).upper() else 2
        for qno in range(start_q, end_q + 1):
            marks_map[qno] = mark
    return marks_map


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
        # Correct options are in the last column only (e.g. "A" or "B;C"). Do not take letters from
        # earlier columns like category "BT", which would wrongly add "B" for "30 MSQ BT A".
        tokens = rest.split()
        key = []
        if tokens:
            last = tokens[-1].upper().strip(".,;")
            for part in last.replace(";", " ").split():
                part = part.strip(".,;")
                if len(part) == 1 and part in "ABCD":
                    key.append(part)
            key = list(dict.fromkeys(key))  # unique, order preserved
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
    Questions/answers come from answerKey.pdf; marks come from questionPaper.pdf only
    (parsing lines like "Q.1 – Q.5 Carry ONE mark Each"). No question text is extracted from questionPaper.pdf.
    Returns (question_paper, answer_key). question_paper has one row per answer_key with marks from QP PDF.
    """
    folder = Path(folder)
    qp_path, ak_path = find_pdfs(folder, qp_pattern, ak_pattern)
    marks_map = extract_marks_from_question_paper(qp_path) if qp_path else {}
    answer_key = extract_answer_key(ak_path) if ak_path and ak_path.exists() else []
    question_paper = []
    for a in answer_key:
        qno = a["master_qno"]
        qtype = a["type"]
        neg = qtype == "MCQ"
        question_paper.append({
            "master_qno": qno,
            "stem": "",
            "master_options": [],
            "marks": marks_map.get(qno, 1),
            "type": qtype,
            "negative_true": neg,
        })
    return question_paper, answer_key
