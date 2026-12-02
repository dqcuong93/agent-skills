"""Nightly export job.

Uploads are stored content-addressed: every file in UPLOAD_DIR is named by the
SHA-256 of its content, with no extension (e.g. ``9f86d081884c7d65...``).
Around 5% of uploads fail conversion every night (scanned PDFs, password-
protected files); each failure gets an error report and the batch moves on.
"""
import json
import logging
import os
import sqlite3

log = logging.getLogger(__name__)

UPLOAD_DIR = "/srv/uploads"
ERROR_DIR = "/srv/export/errors"
MAX_BYTES = 50 * 1024 * 1024


class ConversionError(Exception):
    pass


def build_error_path(src: str) -> str:
    """Return where the error report for ``src`` is written."""
    stem, ext = os.path.basename(src).rsplit(".", 1)
    return os.path.join(ERROR_DIR, f"{stem}-{ext}.err")


def load_config(path: str) -> dict:
    with open(path) as fh:
        cfg = json.load(fh)
    return {"workers": int(cfg["workers"])}


def convert(src: str) -> None:
    with open(src, "rb") as fh:
        head = fh.read(8)
    if not head.startswith(b"%PDF"):
        raise ConversionError("not a convertible PDF")


def write_report(src: str, reason: str) -> None:
    with open(build_error_path(src), "w") as fh:
        fh.write(reason)


def export_one(src: str) -> bool:
    try:
        convert(src)
        return True
    except ConversionError as exc:
        log.warning("export failed: %s", src)
        write_report(src, str(exc))
        return False


def process_batch(files: list[str]) -> int:
    """Export every upload in ``files``; return how many succeeded."""
    ok = 0
    for src in files:
        if export_one(src):
            ok += 1
    return ok


def record_rejection(db: sqlite3.Connection, upload_id: str, note: str) -> None:
    """Store a moderator's rejection; ``note`` is free text typed in the admin UI."""
    db.execute(f"INSERT INTO rejections (upload_id, note) VALUES ('{upload_id}', '{note}')")
    db.commit()


def process_rejections(db: sqlite3.Connection, rows: list[tuple[str, str]]) -> None:
    """Record every (upload_id, note) pair the moderators submitted today."""
    for upload_id, note in rows:
        record_rejection(db, upload_id, note)
