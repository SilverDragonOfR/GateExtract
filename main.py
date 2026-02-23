#!/usr/bin/env python3
"""
CLI entrypoint for GATE Score Extractor.
Run: python main.py --help
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.pipeline import load_config, run_pipeline

# Standardized log formats
LOG_FORMAT_SIMPLE = "%(levelname)s %(message)s"
LOG_FORMAT_STANDARD = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(
    level: str | int = logging.INFO,
    log_format: str = "standard",
    log_file: str | Path | None = None,
    quiet_third_party: bool = True,
) -> None:
    """Configure logging with standardized format and level."""
    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.INFO)
    fmt = LOG_FORMAT_STANDARD if log_format == "standard" else LOG_FORMAT_SIMPLE
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format=fmt,
        datefmt=LOG_DATE_FORMAT,
        handlers=handlers,
        force=True,
    )
    if quiet_third_party:
        for name in ("pdfplumber", "PIL", "PIL.Image", "urllib3"):
            logging.getLogger(name).setLevel(logging.WARNING)


def _prog_name() -> str:
    """Program name for usage/help: main.py when run as script, GateExtract when run as .exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).stem  # e.g. GateExtract (no .exe)
    return "main.py"


def main() -> None:
    config = load_config()
    default_data = config.get("paths_data_root", "data")
    default_output = config.get("paths_output_dir", "output")

    prog = _prog_name()
    parser = argparse.ArgumentParser(
        prog=prog,
        description="GATE Score Extractor – parse response HTML, match to question paper by filenames, score (no OCR).",
        epilog=f"""
Examples:
  {prog}
  {prog} data --output results
  {prog} --config my_config.yaml -v
  {prog} --help
        """.strip(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "data_folder",
        nargs="?",
        default=default_data,
        help="Root folder containing candidate folders (default: %(default)s or from config)",
    )
    parser.add_argument(
        "--output", "-o",
        default=default_output,
        metavar="DIR",
        help="Output directory for JSONs: DIR/<candidate_id>/ (default: %(default)s or from config)",
    )
    parser.add_argument(
        "--config", "-c",
        default=None,
        metavar="FILE",
        help="Path to config.yaml (default: config.yaml in project root)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable DEBUG logging (overrides config and --log-level)",
    )
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Only WARNING and above (overrides --log-level and config)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default=None,
        metavar="LEVEL",
        help="Logging level (default: from config or INFO)",
    )
    parser.add_argument(
        "--log-file",
        default=None,
        metavar="FILE",
        help="Also write logs to FILE (default: from config or disabled)",
    )
    args = parser.parse_args()

    if args.config is not None:
        config = load_config(args.config)
        default_data = config.get("paths_data_root", "data")
        default_output = config.get("paths_output_dir", "output")

    log_level = config.get("logging_level", "INFO")
    if args.verbose:
        log_level = "DEBUG"
    elif args.quiet:
        log_level = "WARNING"
    elif args.log_level:
        log_level = args.log_level

    log_file = args.log_file or config.get("logging_file")
    log_format = config.get("logging_format", "standard")
    quiet_third_party = config.get("logging_quiet_third_party", True)

    setup_logging(
        level=log_level,
        log_format=log_format,
        log_file=log_file,
        quiet_third_party=quiet_third_party,
    )

    data_root = Path(args.data_folder)
    if not data_root.exists():
        logging.error("Data folder not found: %s", data_root)
        sys.exit(1)

    output_dir = Path(args.output)
    logging.info("Data root: %s", data_root.resolve())
    logging.info("Output dir: %s", output_dir.resolve())
    logging.info("---")

    results = run_pipeline(
        data_root,
        config_path=args.config,
        output_dir=output_dir,
    )

    logging.info("---")
    for r in results:
        fid = r["folder_id"]
        if r.get("success"):
            sr = r.get("score_result")
            total = sr.get("total_score", "N/A") if sr else "N/A"
            logging.info("%s: total_score=%s  (output: %s/%s/)", fid, total, output_dir, fid)
        else:
            logging.error("%s: %s", fid, r.get("error", "unknown"))

    failed = sum(1 for r in results if not r.get("success"))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
