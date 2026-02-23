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

# Console: minimal (level + message only). File: timestamp + level + message.
LOG_FORMAT_CONSOLE = "%(levelname)s: %(message)s"
LOG_FORMAT_FILE = "%(asctime)s [%(levelname)s] %(message)s"
LOG_FORMAT_SIMPLE = "%(levelname)s %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class ColoredFormatter(logging.Formatter):
    """Color only the level name (DEBUG=dim cyan, INFO=green, WARNING=yellow, ERROR=red). Message stays default."""

    LEVEL_COLORS = {
        logging.DEBUG: "\033[2;36m",   # dim cyan
        logging.INFO: "\033[32m",      # green
        logging.WARNING: "\033[33m",    # yellow
        logging.ERROR: "\033[31m",      # red
    }
    RESET = "\033[0m"

    def __init__(self, fmt: str, datefmt: str | None = None, use_color: bool = True):
        super().__init__(fmt, datefmt=datefmt)
        self.use_color = use_color

    def format(self, record: logging.LogRecord) -> str:
        msg = super().format(record)
        if not self.use_color:
            return msg
        color = self.LEVEL_COLORS.get(record.levelno, self.RESET)
        levelname = record.levelname
        # Color only the level name (e.g. "INFO: message" -> green "INFO" + ": message")
        colored_level = f"{color}{levelname}{self.RESET}"
        return msg.replace(levelname, colored_level, 1)


def setup_logging(
    level: str | int = logging.INFO,
    log_format: str = "standard",
    log_file: str | Path | None = None,
    quiet_third_party: bool = True,
) -> None:
    """Configure logging with standardized format, optional colors (TTY only), and level."""
    try:
        import colorama
        colorama.init()
    except ImportError:
        pass

    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.INFO)
    use_color = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    console_fmt = LOG_FORMAT_CONSOLE
    file_fmt = LOG_FORMAT_FILE if log_format == "standard" else LOG_FORMAT_SIMPLE

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(ColoredFormatter(console_fmt, datefmt=LOG_DATE_FORMAT, use_color=use_color))

    handlers: list[logging.Handler] = [stream_handler]
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter(file_fmt, datefmt=LOG_DATE_FORMAT))
        handlers.append(file_handler)

    logging.basicConfig(
        level=level,
        format=console_fmt,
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
        logging.error(
            "Data folder not found. The path '%s' does not exist. "
            "Please provide a folder that contains one subfolder per candidate (each with .html and PDFs).",
            data_root,
        )
        sys.exit(1)

    output_dir = Path(args.output)
    logging.info("Input: %s", data_root.resolve())
    logging.info("Output: %s", output_dir.resolve())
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
            logging.info("%s: score %s (output: %s/%s/)", fid, total, output_dir, fid)
        else:
            logging.error("%s: failed — %s", fid, r.get("error", "unknown error"))

    failed = sum(1 for r in results if not r.get("success"))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
