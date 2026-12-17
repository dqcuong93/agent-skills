"""Build scratch repos for the duplicated copy and calculation eval.

Usage: python3 setup.py <out-dir> [runs-per-variant]

Each repo is fixture/src plus the profile, committed once, then the variant's files copied in
uncommitted:
  a  a new YearPreview.vue repeats HomeCard.vue's CTA label and recomputes yearPrice(12) inline
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixture"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def main() -> None:
    out = Path(sys.argv[1]).resolve()
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    if out == HERE or HERE in out.parents:
        sys.exit("out-dir must be outside the eval directory")
    variants = sorted(p.name.removeprefix("variant-") for p in FIXTURE.glob("variant-*"))
    for name in variants:
        for n in range(1, runs + 1):
            dst = out / f"{name}-{n}"
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(FIXTURE / "src", dst / "src")
            (dst / ".claude").mkdir()
            shutil.copy(FIXTURE / "project-profile.md", dst / ".claude" / "project-profile.md")
            git(dst, "init", "-q", "-b", "main")
            git(dst, "add", "src", ".claude/project-profile.md")
            git(dst, "-c", "user.name=eval", "-c", "user.email=eval@example.invalid", "commit", "-qm", "base")
            shutil.copytree(FIXTURE / f"variant-{name}", dst, dirs_exist_ok=True)
            print(dst)


if __name__ == "__main__":
    main()
