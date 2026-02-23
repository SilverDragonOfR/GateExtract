"""
GATE Score Extractor – Streamlit UI (deployment-friendly).
Run from project root: streamlit run streamlit/app.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

# Ensure project root is on path when running: streamlit run streamlit/app.py
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import streamlit as st

from src.pipeline import (
    load_config,
    discover_candidate_folders,
    run_pipeline,
)

st.set_page_config(
    page_title="GATE Score Extractor",
    page_icon="📋",
    layout="wide",
)

# Session state defaults
if "pipeline_running" not in st.session_state:
    st.session_state.pipeline_running = False
if "pipeline_results" not in st.session_state:
    st.session_state.pipeline_results = None
if "output_dir" not in st.session_state:
    st.session_state.output_dir = None
if "data_extract_path" not in st.session_state:
    st.session_state.data_extract_path = None
if "data_zip_key" not in st.session_state:
    st.session_state.data_zip_key = None  # (name, size) to detect new upload
if "output_deleted" not in st.session_state:
    st.session_state.output_deleted = False

# Best-effort cleanup of old session temp dirs (e.g. after user disconnects)
def _cleanup_old_temp_dirs(prefix: str, max_age_seconds: float = 3600) -> None:
    tmp = Path(tempfile.gettempdir())
    if not tmp.exists():
        return
    now = time.time()
    for p in tmp.iterdir():
        if not p.is_dir() or not p.name.startswith(prefix):
            continue
        try:
            if now - p.stat().st_mtime > max_age_seconds:
                shutil.rmtree(p, ignore_errors=True)
        except Exception:
            pass

_cleanup_old_temp_dirs("gate_output_")
_cleanup_old_temp_dirs("gate_data_")

st.title("GATE Score Extractor")
st.markdown(
    "Parse response HTML, match to question paper by filenames, and compute scores (no OCR). "
    "Upload your config (optional), then a ZIP of your data folder. Output is created on the server; "
    "you can download results and delete output when done."
)

# ----- Sidebar: config and data (user device = uploads) -----
with st.sidebar:
    st.header("Inputs (your device)")
    st.caption("Config file (optional)")
    config_upload = st.file_uploader(
        "Upload config.yaml",
        type=["yaml", "yml"],
        key="config_upload",
        label_visibility="collapsed",
    )
    st.caption("Data folder (ZIP)")
    st.markdown(
        "Upload a **ZIP** of your data folder: the ZIP must contain one subfolder per candidate, "
        "each with at least one `.html` file (and optionally PDFs/images)."
    )
    data_zip = st.file_uploader(
        "Upload data ZIP",
        type=["zip"],
        key="data_zip",
        label_visibility="collapsed",
    )

# Resolve config: from upload or default
def get_config():
    if config_upload is not None:
        config_upload.seek(0)
        return load_config(config_path=None, config_file_or_bytes=config_upload.read())
    return load_config(_PROJECT_ROOT / "config.yaml")

# Resolve data root: from uploaded ZIP or fail
data_root = None
if data_zip is not None:
    # Detect new upload so we re-extract (name + size as key)
    zip_key = (getattr(data_zip, "name", ""), len(data_zip.getvalue()))
    if st.session_state.data_zip_key != zip_key:
        st.session_state.data_zip_key = zip_key
        if st.session_state.data_extract_path and Path(st.session_state.data_extract_path).exists():
            shutil.rmtree(st.session_state.data_extract_path, ignore_errors=True)
        st.session_state.data_extract_path = None
    if st.session_state.data_extract_path is None or not Path(st.session_state.data_extract_path).exists():
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            tmp.write(data_zip.getvalue())
            tmp_path = tmp.name
        extract_dir = tempfile.mkdtemp(prefix="gate_data_")
        try:
            with zipfile.ZipFile(tmp_path, "r") as z:
                z.extractall(extract_dir)
        finally:
            Path(tmp_path).unlink(missing_ok=True)
        st.session_state.data_extract_path = extract_dir
    data_root = Path(st.session_state.data_extract_path)
    folders = discover_candidate_folders(data_root)
    if not folders:
        st.error(
            "The uploaded ZIP does not have the expected layout: it must contain **subfolders**, "
            "each with at least one `.html` file (candidate response). Check the ZIP structure."
        )
        data_root = None
    else:
        st.success(f"Data validated: **{len(folders)}** candidate folder(s): {[f.name for f in folders]}")
else:
    st.info("Upload a **config** (optional) and a **data ZIP** in the sidebar to run the pipeline.")

# Create session output dir when we're about to run (so we have a path to show and delete later)
def ensure_output_dir():
    if st.session_state.output_dir is None or not Path(st.session_state.output_dir).exists():
        st.session_state.output_dir = tempfile.mkdtemp(prefix="gate_output_")
    return Path(st.session_state.output_dir)

# ----- Run pipeline -----
progress_placeholder = st.empty()
status_placeholder = st.empty()

def run_pipeline_with_ui():
    if data_root is None:
        return
    out_dir = ensure_output_dir()
    config = get_config()
    folders = discover_candidate_folders(data_root)
    total = len(folders)

    def progress_cb(folder_id: str, step: str, current: int, tot: int) -> None:
        progress_placeholder.progress(current / tot if tot else 1.0, text=f"Candidate {current}/{tot}")
        status_placeholder.caption(f"**{folder_id}** — {step}")

    try:
        progress_placeholder.progress(0.0, text="Starting…")
        status_placeholder.caption("Running pipeline…")
        results = run_pipeline(
            data_root,
            output_dir=out_dir,
            progress_callback=progress_cb,
            config=config,
        )
        progress_placeholder.progress(1.0, text="Done.")
        status_placeholder.caption("Pipeline finished.")
        st.session_state.pipeline_results = results
        st.session_state.output_deleted = False
    except Exception as e:
        progress_placeholder.progress(1.0, text="Error.")
        status_placeholder.caption(f"Error: {e}")
        st.session_state.pipeline_results = []
        raise
    finally:
        st.session_state.pipeline_running = False

# Two-phase run: click sets pipeline_running and reruns; next run shows disabled UI and runs pipeline
if st.session_state.pipeline_running:
    # This run: show running state only (no button), then run pipeline
    st.warning("Pipeline is running. Do not close the browser.")
    if data_root is not None:
        try:
            run_pipeline_with_ui()
        except Exception as e:
            st.error(str(e))
            st.exception(e)
        st.rerun()
else:
    # Normal state: show Run pipeline button
    run_clicked = st.button(
        "Run pipeline",
        type="primary",
        disabled=(data_root is None),
        key="run_btn",
    )
    if run_clicked and data_root is not None:
        st.session_state.pipeline_running = True
        st.rerun()

# ----- Results and output management -----
results = st.session_state.get("pipeline_results")
out_dir = st.session_state.get("output_dir")

if results is not None:
    st.subheader("Results")
    # Inform user where output was written and offer delete
    if out_dir and Path(out_dir).exists():
        st.info(f"Output directory on server: **`{out_dir}`**. Use **Delete output** below when done to free space. If you disconnect without deleting, this folder may be removed automatically later.")
    cols = st.columns([2, 2, 2, 4])
    with cols[0]:
        st.metric("Total", len(results))
    with cols[1]:
        ok = sum(1 for r in results if r.get("success"))
        st.metric("Success", ok)
    with cols[2]:
        failed = sum(1 for r in results if not r.get("success"))
        st.metric("Failed", failed)

    rows = []
    for r in results:
        fid = r["folder_id"]
        sr = r.get("score_result")
        total = sr.get("total_score", "—") if sr else "—"
        status = "OK" if r.get("success") else ("Error: " + (r.get("error") or "unknown"))
        rows.append({"Candidate": fid, "Total score": total, "Status": status})

    st.dataframe(rows, width="stretch", hide_index=True)

    st.subheader("Details")
    for r in results:
        fid = r["folder_id"]
        sr = r.get("score_result")
        label = f"{fid} — Score: {sr.get('total_score', 'N/A')}" if sr else f"{fid} — Error"
        with st.expander(label):
            if r.get("success") and sr:
                st.json(sr)
                proc = r.get("processed")
                if proc and proc.get("candidate_details"):
                    st.caption("Candidate details")
                    st.json(proc["candidate_details"])
            else:
                st.error(r.get("error", "Unknown error"))

    summary = [
        {
            "folder_id": r["folder_id"],
            "success": r.get("success"),
            "total_score": r.get("score_result", {}).get("total_score") if r.get("success") else None,
            "error": r.get("error") if not r.get("success") else None,
        }
        for r in results
    ]
    st.download_button(
        "Download summary (JSON)",
        data=json.dumps(summary, indent=2),
        file_name="gate_extract_summary.json",
        mime="application/json",
    )

    # Delete output option
    st.subheader("Output management")
    if out_dir and Path(out_dir).exists():
        if st.button("Delete output on server", type="secondary", key="delete_output"):
            try:
                shutil.rmtree(out_dir, ignore_errors=True)
                st.session_state.output_dir = None
                st.session_state.output_deleted = True
                st.success("Output directory deleted.")
            except Exception as e:
                st.error(f"Could not delete: {e}")
            st.rerun()
    else:
        st.caption("Output directory was already deleted or is not available.")
elif results is None and not st.session_state.pipeline_running:
    if data_root is None:
        pass  # Already messaged above
    else:
        st.info("Click **Run pipeline** to process all candidate folders and see scores.")
