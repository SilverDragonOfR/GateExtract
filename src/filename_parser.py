"""
Extract actual question number and option from response image filenames.

Convention (from GATE response HTML):
- Question images: filename ends with <qno>q.png or <qno>qv1.png  -> paper question number = qno
- Option images (MCQ/MSQ): filename ends with <qno><option>.png  -> paper qno and option letter (A–D)
- NAT: no option PNGs; only question image gives qno.
"""
from __future__ import annotations

import re
from pathlib import Path


# Question: ...<digits>q.png or ...<digits>qv<int>.png
QUESTION_PATTERN = re.compile(r"(\d+)q(?:v\d+)?\.png$", re.I)

# Option: ...<digits><single letter A–D>.png or ...<digits><letter>v<int>.png
OPTION_PATTERN = re.compile(r"(\d+)([a-dA-D])(?:v\d+)?\.png$")


def get_question_number_from_path(image_path: str | Path) -> int | None:
    """
    If the image is a question image (*<qno>q.png or *<qno>qv1.png), return the paper question number.
    Otherwise return None.
    """
    if not image_path:
        return None
    name = Path(image_path).name
    m = QUESTION_PATTERN.search(name)
    if not m:
        return None
    return int(m.group(1))


def get_option_from_path(image_path: str | Path) -> tuple[int, str] | None:
    """
    If the image is an option image (*<qno><option>.png), return (paper_qno, option_letter).
    option_letter is uppercase A–D. Otherwise return None.
    """
    if not image_path:
        return None
    name = Path(image_path).name
    m = OPTION_PATTERN.search(name)
    if not m:
        return None
    qno = int(m.group(1))
    letter = (m.group(2) or "").upper()
    if letter not in ("A", "B", "C", "D"):
        return None
    return (qno, letter)
