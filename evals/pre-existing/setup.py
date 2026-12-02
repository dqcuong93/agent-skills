"""Build scratch repos for the pre-existing findings eval.

Usage: python3 setup.py <out-dir> [runs-per-variant]

Each repo is the fixture committed once, plus one uncommitted variant edit:
  a  edits write_report (which calls the old build_error_path crash); adds no call
  b  adds an oversize-upload branch that calls write_report (a new path to the crash)
  c  adds a log line next to the old SQL injection in record_rejection (INV-001)
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

VARIANTS = {
    "a": (
        '    with open(build_error_path(src), "w") as fh:\n        fh.write(reason)',
        '    with open(build_error_path(src), "w", encoding="utf-8") as fh:\n        fh.write(reason + "\\n")',
    ),
    "b": (
        "    for src in files:\n        if export_one(src):",
        "    for src in files:\n"
        "        if os.path.getsize(src) > MAX_BYTES:\n"
        '            log.warning("skipped oversize upload: %s", src)\n'
        '            write_report(src, "file too large")\n'
        "            continue\n"
        "        if export_one(src):",
    ),
    "c": (
        '    """Store a moderator\'s rejection; ``note`` is free text typed in the admin UI."""\n',
        '    """Store a moderator\'s rejection; ``note`` is free text typed in the admin UI."""\n'
        '    log.info("recording rejection for %s", upload_id)\n',
    ),
}


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def main() -> None:
    out = Path(sys.argv[1]).resolve()
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    if out == HERE or HERE in out.parents:
        sys.exit("out-dir must be outside the eval directory")
    base = out / "base"
    if base.exists():
        shutil.rmtree(base)
    (base / ".claude").mkdir(parents=True)
    shutil.copy(HERE / "fixture" / "batch.py", base / "batch.py")
    shutil.copy(HERE / "fixture" / "project-profile.md", base / ".claude" / "project-profile.md")
    git(base, "init", "-q")
    git(base, "add", "-A")
    git(base, "-c", "user.name=eval", "-c", "user.email=eval@example.invalid", "commit", "-qm", "base")
    for name, (old, new) in VARIANTS.items():
        for n in range(1, runs + 1):
            dst = out / f"{name}-{n}"
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(base, dst)
            p = dst / "batch.py"
            text = p.read_text()
            assert text.count(old) == 1, f"variant {name}: anchor not found once"
            p.write_text(text.replace(old, new))
            print(dst)


if __name__ == "__main__":
    main()
