# GATE Score Extractor

Python pipeline to extract and score GATE exam results from per-candidate HTML response sheets, question paper PDFs, and answer key PDFs. **No OCR**: mapping uses only HTML parsing, PDF parsing, and image filename conventions.

---

## How to run

### Get help

```bash
python main.py --help
```

Shows all options, defaults, and examples.

### Quick start

1. **Install dependencies** (from the project root):

   ```bash
   pip install -r requirements.txt
   ```

2. **Put your data** in the default folder `data/`: one subfolder per candidate (e.g. `data/1/`, `data/2/`), each with the response HTML, its `*_files/` images, and optionally the question paper and answer key PDFs (see [Data layout](#data-layout)).

3. **Run the pipeline**:

   ```bash
   python main.py
   ```

   This clears `output/`, uses `data` as the data root, and writes results under `output/<candidate_id>/`.

### Command-line options

| Option | Short | Description |
|--------|-------|-------------|
| `DATA_FOLDER` | — | Root folder with one subfolder per candidate. Default: `data` (or from config). |
| `--output DIR` | `-o` | Output directory; each candidate gets `DIR/<id>/`. Default: `output` (or from config). |
| `--config FILE` | `-c` | Path to `config.yaml`. Default: `config.yaml` in project root. |
| `--verbose` | `-v` | DEBUG logging (overrides config and `--log-level`). |
| `--quiet` | `-q` | Only WARNING and above. |
| `--log-level LEVEL` | — | `DEBUG`, `INFO`, `WARNING`, or `ERROR`. |
| `--log-file FILE` | — | Also write logs to FILE. |
| `--help` | `-h` | Show help and exit. |

### Examples

```bash
# Default: data root = data, output = output
python main.py

# Show all options
python main.py --help

# Custom data and output
python main.py C:\path\to\candidates --output results

# Verbose (DEBUG) logging
python main.py data -v

# Quiet (only warnings and errors)
python main.py data -q

# Custom config and log file
python main.py data --config my_config.yaml --log-file logs/pipeline.log
```

### Streamlit UI

A web UI is available in the `streamlit/` folder. From the project root:

```bash
pip install -r requirements.txt
streamlit run streamlit/app.py
```

Then open the URL shown (e.g. http://localhost:8501). In the sidebar, set the **Data folder** (and optional **Output folder** and **Config file**), then click **Run pipeline** to process all candidate folders. Results show total scores per candidate, expandable score details, and a download button for a summary JSON. Output JSONs are written to `output/<candidate_id>/` as with the CLI.

### Optional: virtual environment

```bash
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate   # Linux / macOS
pip install -r requirements.txt
python main.py data
```

### Docker

Build and run with Docker Compose (data in `./data`, output in `./output`):

```bash
docker compose up --build
```

Or run once with custom paths:

```bash
docker compose run --rm gateextract /data --output /output -v
```

Set `GATE_DATA_PATH` and `GATE_OUTPUT_PATH` to use different host folders. See `docker-compose.yml` and `Dockerfile` for details.

### Windows .exe installer

To build a standalone `GateExtract.exe` (no Python required on target machine):

1. Install project dependencies: `pip install -r requirements.txt`
2. Run from project root (build scripts and output live in `dist/`):
   - **PowerShell:** `.\dist\build_exe.ps1`
   - **CMD:** `dist\build_exe.bat`

The executable is created at `dist\GateExtract.exe`. Usage:

```bash
GateExtract.exe [data_folder] [--output DIR] [--config FILE] [-v]
```

---

## Requirements

- **Python 3.9+**
- No Tesseract or other OCR engine required.

---

## Data layout

Under the data root (e.g. `data/`), create **one folder per candidate**, named by candidate ID (e.g. `1`, `2`, `student_abc`). Each folder must contain:

| Item | Required | Description |
|------|----------|-------------|
| **Response HTML** | Yes | One `.html` file (e.g. saved from the GATE response viewer). |
| **`*_files/`**     | Yes | Folder with question/option images. Filenames must follow the conventions below. |
| **Question paper PDF** | No* | File matching `*questionPaper*.pdf` (or name containing "question" and "paper"). Used for question text and marks. |
| **Answer key PDF**    | No* | File matching `*answerKey*.pdf` (or "answer" and "key"). Required for scoring. |

\* Scoring needs the answer key PDF; without it the pipeline runs but returns no score.

### Image filename conventions

Filenames encode the **actual** question number and option from the question paper / answer key:

- **Question images**: name ends with `<qno>q.png` or `<qno>qv1.png` → paper question number `<qno>`  
  Examples: `...6q.png`, `...3qv1.png`, `585_228482_0_28993009_ga2q3qv1.png`
- **Option images (MCQ/MSQ)**: name ends with `<qno><option>.png` → paper Q`<qno>`, option A/B/C/D  
  Examples: `...6b.png`, `...3d.png`, `585_228482_0_28993009_ga2q6b.png`
- **NAT**: only the question image gives the qno; there is no option PNG for the answer.

Example: response shows “Q1” with question image `6q.png`, options A→`6b.png`, B→`6a.png`, C→`6d.png`, D→`6c.png`, and the candidate selected A. Then they have chosen **option B for Q6** in the answer key (A in the response points to `6b.png` = option B).

---

## Output

The **output directory** (default: `output/`) is **cleared at the start of each run**; then the pipeline writes fresh JSONs per candidate. Nothing is written into the data folders.

For each candidate `<id>`, the pipeline creates `output/<id>/` with:

| File | Contents |
|------|----------|
| **01_parsed_response.json** | `candidate_details`, `questions` (each: `response_qno`, `chosen_option`, `response_given_answer`, `master_qno`, `master_chosen_option`, `master_given_answer`), `html_path`. |
| **02_question_paper.json** | Root `questions`: list of `{ master_qno, stem, master_options, type, marks, negative_true }`. `master_options` entries are `{ key, text }`; `text` is `""` when the option is image-only in the PDF (no text extracted). |
| **03_answer_key.json** | Root `answer_key`: list of `{ master_qno, type, correct_options }` (MCQ: string, MSQ: list, NAT: `{ min, max }`). |
| **04_score.json** | `total_score`, `statistics` (total_questions, attempted, correct, wrong, total_marks, total_score), `sections` (by type), `per_question_scores` (master_qno, type, marks, score, attempted). |

**Logging:** Standard format (timestamp, level, module, message) when `logging.format` is `standard` in config. Default level INFO; use `-v` for DEBUG, `-q` for WARNING only, or `--log-level LEVEL`. Console output: output dir cleared, candidate folders discovered, per-candidate steps (HTML parsed, PDFs found, attempted count, total score), and any errors.

---

## Scoring rules

- **MCQ**: Correct → +marks; wrong → −marks/3 (or −2/3 for 2-mark); not attempted → 0.
- **MSQ**: Full marks only if exactly the correct set of options is selected; otherwise 0.
- **NAT**: Full marks if the value is in the answer key range (inclusive); otherwise 0. (NAT value is not read from filenames; if unavailable, NAT is treated as attempted with score 0.)

---

## Config (`config.yaml`)

Place `config.yaml` in the project root, or pass `--config path/to/config.yaml`. All keys are optional; missing keys use defaults.

### Paths

| Key | Default | Description |
|-----|---------|-------------|
| `paths.data_root` | `"data"` | Default root folder for candidate folders (overridden by CLI argument). |
| `paths.output_dir` | `"output"` | Default output directory (overridden by `--output`). |

### PDF discovery

| Key | Default | Description |
|-----|---------|-------------|
| `pdf.question_paper_pattern` | `"*questionPaper*.pdf"` | Glob to find question paper PDF in each candidate folder. |
| `pdf.answer_key_pattern` | `"*answerKey*.pdf"` | Glob to find answer key PDF. |
| `pdf.question_paper_contains` | `["question", "paper"]` | Fallback: match if filename contains these words. |
| `pdf.answer_key_contains` | `["answer", "key"]` | Fallback for answer key. |

### Scoring

| Key | Default | Description |
|-----|---------|-------------|
| `scoring.negative_marking_divisor` | `3` | Wrong MCQ penalty = −marks/this (e.g. −1/3 for 1-mark). |
| `scoring.wrong_2mark_mcq_numerator` | `2` | For 2-mark wrong MCQ: penalty = −2/3. |

### Output file names

| Key | Default | Description |
|-----|---------|-------------|
| `output.parsed_response` | `"01_parsed_response.json"` | Filename under `output/<id>/`. |
| `output.question_paper` | `"02_question_paper.json"` | |
| `output.answer_key` | `"03_answer_key.json"` | |
| `output.score` | `"04_score.json"` | |

### Logging

| Key | Default | Description |
|-----|---------|-------------|
| `logging.level` | `"INFO"` | `DEBUG`, `INFO`, `WARNING`, or `ERROR` (overridden by `-v`/`-q`/`--log-level`). |
| `logging.format` | `"standard"` | `"standard"` (timestamp + level + name + message) or `"simple"` (level + message). |
| `logging.file` | `null` | If set, also write logs to this file. |
| `logging.quiet_third_party` | `true` | Suppress noisy loggers (e.g. pdfplumber) unless verbose. |

### HTML parsing (reference)

| Key | Default | Description |
|-----|---------|-------------|
| `html.question_block_classes` | (see config) | CSS class patterns to find question blocks. |
| `html.selected_option_classes` | (see config) | Classes that indicate selected option. |

Example minimal `config.yaml`:

```yaml
paths:
  data_root: "data"
  output_dir: "output"
pdf:
  question_paper_pattern: "*questionPaper*.pdf"
  answer_key_pattern: "*answerKey*.pdf"
scoring:
  negative_marking_divisor: 3
  wrong_2mark_mcq_numerator: 2
logging:
  level: "INFO"
  format: "standard"
```

---

## Project structure (current)

```
GateExtract/
├── main.py      # CLI: python main.py [data] [-o output] [--help]
├── streamlit/
│   └── app.py   # Web UI: streamlit run streamlit/app.py
├── config.yaml          # Config: paths, pdf, scoring, output, logging (see Config section)
├── requirements.txt
├── README.md
├── data/                # Default data root (one subfolder per candidate)
│   └── <id>/
│       ├── *.html       # Response HTML
│       ├── *_files/     # Question/option images
│       └── *.pdf        # Optional: questionPaper, answerKey
├── output/              # Cleared at start of each run; then output/<id>/ per candidate
│   └── <id>/            # 01_parsed_response.json … 04_score.json
└── src/
    ├── pipeline.py      # Clear output → discover folders → parse HTML → load PDFs → match → score
    ├── html_parser.py   # Parse response HTML (metadata, Chosen Option, Given Answer, options)
    ├── pdf_extract.py   # Question paper & answer key from PDFs; option text "" when image-only
    ├── filename_parser.py  # master_qno / option letter from image filenames (*q.png, *<opt>.png)
    ├── matcher.py       # Map response to paper by filenames; master_chosen_option, master_given_answer
    └── scoring.py      # MCQ/MSQ/NAT scoring; statistics; sections; per_question_scores
```

### Pipeline flow (current)

1. Load config (`config.yaml` or `--config`).
2. **Clear output directory** (all contents of `output/` removed).
3. Discover candidate folders (subdirs of data root that contain at least one `.html`).
4. For each candidate: parse HTML → build parsed response (response_* + master_* from filenames) → find PDFs → load question paper & answer key → match response to paper by filenames → compute score → write 01–04 JSONs into `output/<id>/`.
5. Log summary (total score or error per candidate).

---

## License

Uses free, open-source libraries: BeautifulSoup, lxml, pdfplumber, PyYAML.
