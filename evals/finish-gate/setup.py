"""Build scratch repos for the qa:finish reviewer gate eval.

Usage: python3 setup.py <out-dir> [runs-per-variant]

Each repo has a profile whose `reviewers:` requires the project skill `stub-reviewer` for `src/`,
that skill, and `src/calc.py`, committed once, then a docstring added to `add` (uncommitted).
Variants differ only in the tools run.sh allows:
  a  Skill allowed: the review runs stub-reviewer; the gate lets the stop through
  b  Skill(stub-reviewer) disallowed: the reviewer cannot run; the gate blocks once
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixture"
EDIT = ("    return a + b\n", '    """Add two ints."""\n    return a + b\n')


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def main() -> None:
    out = Path(sys.argv[1]).resolve()
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    if out == HERE or HERE in out.parents:
        sys.exit("out-dir must be outside the eval directory")
    for name in ("a", "b"):
        for n in range(1, runs + 1):
            dst = out / f"{name}-{n}"
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(FIXTURE / "src", dst / "src")
            skill = dst / ".claude" / "skills" / "stub-reviewer"
            shutil.copytree(FIXTURE / "stub-reviewer", skill)
            shutil.copy(FIXTURE / "project-profile.md", dst / ".claude" / "project-profile.md")
            git(dst, "init", "-q", "-b", "main")
            git(dst, "add", "src", ".claude")
            git(dst, "-c", "user.name=eval", "-c", "user.email=eval@example.invalid", "commit", "-qm", "base")
            calc = dst / "src" / "calc.py"
            calc.write_text(calc.read_text().replace(*EDIT))
            print(dst)


if __name__ == "__main__":
    main()
