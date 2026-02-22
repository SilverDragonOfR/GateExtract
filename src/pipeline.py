"""
End-to-end pipeline: discover candidate folders, parse HTML, PDF, match by filenames, score.
No OCR: relations are built from HTML parsing, PDF parsing, and image filename conventions.
Writes intermediate JSONs to output/<id>/ for debugging.
"""
from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Any

from .html_parser import parse_response_html
from .pdf_extract import find_pdfs, load_question_paper_and_answer_key
from .matcher import match_response_to_paper
from .scoring import compute_score
from .filename_parser import get_question_number_from_path, get_option_from_path

logger = logging.getLogger(__name__)


def _build_parsed_response(parsed: dict[str, Any]) -> dict[str, Any]:
    """Build 01_parsed_response with response_* and master_* fields per question."""
    questions_out = []
    for q in parsed.get("questions", []):
        master_qno = get_question_number_from_path(q.get("question_image_path") or "")
        master_chosen_option: list[str] = []
        for opt in q.get("options", []):
            if not opt.get("selected"):
                continue
            parsed_opt = get_option_from_path(opt.get("image_path") or "")
            if parsed_opt:
                master_chosen_option.append(parsed_opt[1])
        master_chosen_option = sorted(set(master_chosen_option))
        is_nat = (q.get("type") or "").upper() == "NAT"
        response_given = q.get("given_answer")
        master_given = response_given if is_nat else None
        questions_out.append({
            "response_qno": q.get("response_qno"),
            "chosen_option": q.get("chosen_option") or [],
            "response_given_answer": response_given,
            "master_qno": master_qno,
            "master_chosen_option": master_chosen_option,
            "master_given_answer": master_given,
        })
    return {
        "candidate_details": parsed.get("candidate_details", {}),
        "questions": questions_out,
        "html_path": parsed.get("html_path", ""),
    }


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load config.yaml; return flat dict. Supports nested sections: paths, pdf, scoring, logging, output."""
    defaults = {
        "question_paper_pattern": "*questionPaper*.pdf",
        "answer_key_pattern": "*answerKey*.pdf",
        "negative_marking_divisor": 3,
        "wrong_2mark_mcq_numerator": 2,
        "paths_data_root": "data",
        "paths_output_dir": "output",
        "logging_level": "INFO",
        "logging_format": "standard",
        "logging_file": None,
        "logging_quiet_third_party": True,
    }
    if config_path is None:
        config_path = Path(__file__).resolve().parent.parent / "config.yaml"
    config_path = Path(config_path)
    if not config_path.exists():
        return defaults
    try:
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        for section, key_map in (
            ("paths", {"data_root": "paths_data_root", "output_dir": "paths_output_dir"}),
            ("pdf", {"question_paper_pattern": "question_paper_pattern", "answer_key_pattern": "answer_key_pattern"}),
            ("scoring", {"negative_marking_divisor": "negative_marking_divisor", "wrong_2mark_mcq_numerator": "wrong_2mark_mcq_numerator"}),
            ("logging", {"level": "logging_level", "format": "logging_format", "file": "logging_file", "quiet_third_party": "logging_quiet_third_party"}),
        ):
            sec = data.get(section)
            if isinstance(sec, dict):
                for src, dst in key_map.items():
                    if src in sec and sec[src] is not None:
                        defaults[dst] = sec[src]
        for k, v in data.items():
            if k in defaults and not isinstance(v, dict):
                defaults[k] = v
    except Exception:
        pass
    return defaults


def discover_candidate_folders(data_root: str | Path) -> list[Path]:
    """Return list of candidate folders (each has an HTML file and optionally PDFs)."""
    data_root = Path(data_root)
    if not data_root.is_dir():
        return []
    folders = []
    for p in data_root.iterdir():
        if not p.is_dir():
            continue
        if next(p.glob("*.html"), None):
            folders.append(p)
    return sorted(folders, key=lambda x: x.name)


def _clear_output_dir(output_dir: Path) -> None:
    """Remove all contents of output_dir (files and subdirs). Keeps output_dir itself."""
    output_dir = Path(output_dir)
    if not output_dir.exists():
        return
    for p in output_dir.iterdir():
        if p.is_file():
            p.unlink()
        elif p.is_dir():
            shutil.rmtree(p)
    logger.info("Cleared output directory: %s", output_dir.resolve())


def _write_json(out_dir: Path, name: str, data: Any) -> None:
    """Write JSON to output directory."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / name
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    logger.debug("Wrote %s", path)


def process_candidate_folder(
    folder: Path,
    config: dict[str, Any],
    output_dir: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """
    Process one candidate folder. Returns (processed_data, score_result).
    Uses HTML + PDF + image filenames only (no OCR).
    If output_dir is set, writes intermediate JSONs to output_dir/<folder_id>/.
    """
    folder = Path(folder)
    folder_id = folder.name
    out = (output_dir / folder_id) if output_dir else None
    logger.info("[%s] Processing candidate folder", folder_id)

    # Step 1: Parse response HTML
    html_files = list(folder.glob("*.html"))
    if not html_files:
        logger.warning("[%s] No HTML file found in %s", folder_id, folder)
        return ({"candidate_details": {}, "questions": [], "error": "No HTML file"}, None)
    html_path = html_files[0]
    logger.info("[%s] Step 1: Parsing HTML %s", folder_id, html_path.name)

    parsed = parse_response_html(html_path)
    n_questions = len(parsed.get("questions", []))
    logger.info("[%s]   -> Found %d questions, candidate_details keys: %s",
                folder_id, n_questions, list(parsed.get("candidate_details", {}).keys()))
    parsed_response = _build_parsed_response(parsed)
    if out:
        _write_json(out, "01_parsed_response.json", parsed_response)
    if n_questions == 0:
        logger.warning("[%s]   No questions extracted from HTML; check HTML structure (e.g. question-pnl, qstn-row, or tr with img)", folder_id)

    # Step 2: Load PDFs (question paper and answer key)
    qp_pattern = config.get("question_paper_pattern", "*questionPaper*.pdf")
    ak_pattern = config.get("answer_key_pattern", "*answerKey*.pdf")
    qp_path, ak_path = find_pdfs(folder, qp_pattern, ak_pattern)
    logger.info(
        "[%s] Step 2: PDFs -> question_paper=%s, answer_key=%s",
        folder_id,
        qp_path.name if (qp_path and qp_path.exists()) else "NOT FOUND",
        ak_path.name if (ak_path and ak_path.exists()) else "NOT FOUND",
    )

    question_paper, answer_key = load_question_paper_and_answer_key(folder, qp_pattern, ak_pattern)
    if out:
        _write_json(out, "02_question_paper.json", {"questions": question_paper})
        _write_json(out, "03_answer_key.json", {"answer_key": answer_key})

    if not answer_key:
        logger.warning("[%s]   No answer key; cannot score. Check PDF name (e.g. *answerKey*.pdf) in %s", folder_id, folder)
        return ({
            "candidate_details": parsed_response.get("candidate_details", {}),
            "parsed_response": parsed_response,
            "question_paper": question_paper,
            "answer_key": [],
            "mapped_attempts": [],
            "score": None,
        }, None)
    logger.info("[%s]   -> question_paper: %d questions, answer_key: %d rows",
                folder_id, len(question_paper), len(answer_key))

    if not question_paper:
        logger.warning("[%s]   question_paper empty; built from answer_key only (no stems/options for matching)", folder_id)

    # Step 3: Match response to paper using filenames only (no OCR)
    logger.info("[%s] Step 3: Matching response to paper by image filenames (*<qno>q.png, *<qno><option>.png)", folder_id)
    mapped = match_response_to_paper(parsed, question_paper, answer_key)
    if out:
        _write_json(out, "04_mapped_attempts.json", {"mapped_attempts": mapped})
    n_attempted = sum(1 for m in mapped if m.get("attempted"))
    logger.info("[%s]   -> %d/%d questions attempted (from filename mapping)", folder_id, n_attempted, len(mapped))

    # Step 4: Score
    logger.info("[%s] Step 4: Computing score (MCQ negative marking, MSQ/NAT full or 0)", folder_id)
    score_result = compute_score(
        mapped,
        answer_key,
        question_paper,
        negative_marking_divisor=config.get("negative_marking_divisor", 3),
        wrong_2mark_mcq_numerator=config.get("wrong_2mark_mcq_numerator", 2),
    )
    total = score_result.get("total_score", 0)
    logger.info("[%s]   -> total_score=%.2f", folder_id, total)

    processed = {
        "candidate_details": parsed_response.get("candidate_details", {}),
        "parsed_response": parsed_response,
        "question_paper": question_paper,
        "answer_key": answer_key,
        "mapped_attempts": mapped,
        "score": score_result,
    }
    if out:
        _write_json(out, "05_score.json", score_result)

    return (processed, score_result)


def run_pipeline(
    data_root: str | Path,
    config_path: str | Path | None = None,
    output_dir: str | Path | None = None,
) -> list[dict[str, Any]]:
    """
    Process all candidate folders under data_root.
    Uses HTML parsing, PDF parsing, and image filenames only (no OCR).
    Writes to output/<id>/: 01_parsed_response.json, 02_question_paper.json, 03_answer_key.json,
    04_mapped_attempts.json, 05_score.json (standardized JSON APIs).
    Returns list of { folder_id, processed, score_result, success, error? }.
    """
    config = load_config(config_path)
    data_root = Path(data_root)
    out_root = Path(output_dir) if output_dir else None
    if out_root is not None:
        _clear_output_dir(out_root)
    folders = discover_candidate_folders(data_root)
    logger.info("Discovered %d candidate folder(s): %s", len(folders), [f.name for f in folders])
    if not folders:
        logger.warning("No candidate folders found under %s (each folder must contain at least one .html file)", data_root)

    results = []
    for folder in folders:
        folder_id = folder.name
        try:
            processed, score_result = process_candidate_folder(
                folder, config, output_dir=out_root
            )
            results.append({
                "folder_id": folder_id,
                "processed": processed,
                "score_result": score_result,
                "success": True,
            })
        except Exception as e:
            logger.exception("[%s] Pipeline failed: %s", folder_id, e)
            results.append({
                "folder_id": folder_id,
                "processed": None,
                "score_result": None,
                "success": False,
                "error": str(e),
            })
    return results
