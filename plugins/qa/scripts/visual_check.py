#!/usr/bin/env python3
"""Visual check for /qa:finish: render pages, measure visible UI faults, save screenshots and a manifest.

Usage (from the project, which must have a `## Visual` section in `.claude/project-profile.md`):

    uv run --no-project --with playwright==1.66.0 --with pillow python3 visual_check.py [--profile PATH] <url-or-path>...
    uv run --no-project --with playwright==1.66.0 --with pillow python3 visual_check.py --waive <fault id or url> "<reason>"
    uv run --no-project --with playwright==1.66.0 --with pillow python3 visual_check.py --baseline <url-or-path>...

Each URL (a path is resolved against the profile's `base-url`; full `http(s)://` and `file://` URLs work as
they are) is rendered at 375 and 1440 CSS px in every profile theme. The checks in `visual_checks.js` run in
the page; faults get a stable id (`visual_rules.fault_id`). Output goes to
`<git common dir>/qa-visual/run-<timestamp>/`: `manifest.json` (read by the finish Stop hook), a full-page
screenshot per url × width × theme, a contact sheet per url × width (themes side by side) and a crop around
each fault that is inside the screenshot. Pages marked `(auth)` in the profile's `pages` get the cookies printed by `auth-command`.

`--baseline` is the owner's one-time setup for a site that already has faults: on the default branch with no
uncommitted changes it runs the check and waives every fault found as `baseline <date>: pre-existing`, so a finish
blocks only on faults a change adds.

`--waive` (repeatable) appends one line per waiver to `<git common dir>/qa-visual/waivers.md` (the agent's Write tool cannot write
under `.git/`) and needs no browser.

Exit 0 when it ran (faults or not); exit 2 when it could not run, with the fix on stderr.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_rules  # noqa: E402  (sibling module, stdlib only)
import visual_rules  # noqa: E402  (sibling module, stdlib only)

WIDTHS = (375, 1440)
HEIGHT = 900
SHEET_COLUMN = 600
SHEET_MAX_HEIGHT = 6000
CROP = (400, 300)
JS = (Path(__file__).resolve().parent / "visual_checks.js").read_text(encoding="utf-8")
COMMAND = "uv run --no-project --with playwright==1.66.0 --with pillow python3 visual_check.py"


def fail(message: str) -> int:
    print(f"visual: not run ({message})", file=sys.stderr)
    return 2


def _git(root: Path, *args: str) -> str | None:
    proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return proc.stdout if proc.returncode == 0 else None


def baseline_blocker(root: Path, paths: list[str]) -> str | None:
    """Why `--baseline` must not run here, or None: it records faults as pre-existing, so it runs only on a
    clean default branch (else a change's own faults would be waived as old). An untracked file counts when it
    matches the profile's `paths`."""
    if (_git(root, "status", "--porcelain", "--untracked-files=no") or "").strip():
        return "uncommitted changes; run --baseline on a clean checkout of the default branch"
    untracked = (_git(root, "ls-files", "-z", "--others", "--exclude-standard") or "").split("\0")
    new = [f for f in untracked if f and any(profile_rules.matches(p, f) for p in paths)]
    if new:
        return f"untracked files the visual check covers: {', '.join(new[:5])}; commit or move them first"
    head = (_git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD") or "").strip()
    defaults = [head.split("/", 1)[-1]] if head else ["main", "master"]
    branch = (_git(root, "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    if branch not in defaults:
        return f"on branch {branch}; run --baseline on {' or '.join(defaults)}"
    return None


def write_baseline(runs: Path, results: list[dict], day: str) -> int:
    """Waive every fault in `results` as pre-existing; returns how many ids were waived."""
    ids = sorted({f["id"] for r in results if r.get("status") == "ok" for f in r.get("faults", [])})
    for fid in ids:
        visual_rules.add_waiver(runs, fid, f"baseline {day}: pre-existing when the visual check was set up")
    return len(ids)


def carry_waivers(runs: Path, results: list[dict], waived: dict[str, str]) -> int:
    """Waive the new id of each fault whose old id (0.8.2 and older) has a waiver; returns how many."""
    carried = {f["id"]: f["legacy_id"] for r in results for f in r["faults"]
               if f["id"] not in waived and f["legacy_id"] in waived}
    for fid, old in carried.items():
        visual_rules.add_waiver(runs, fid, f"{waived[old]} [was `{old}`]")
    return len(carried)


def read_waivers(runs: Path) -> dict[str, str]:
    try:
        return visual_rules.parse_waivers((runs / "waivers.md").read_text(encoding="utf-8"))
    except OSError:
        return {}


def fault_line(res: dict, fault: dict, waived: dict[str, str]) -> str:
    """The stdout line of a fault; one that already has a waiver says so, so nobody waives it again."""
    line = (f"{fault['id']} {fault['check']} {res['url']} {res['width']} {res['theme']} {fault['selector']} — "
            f"{fault['value']} (limit {fault['threshold']})")
    return f"{line} [waived: {waived[fault['id']]}]" if fault["id"] in waived else line


def git_root(cwd: Path) -> Path | None:
    proc = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(proc.stdout.strip()) if proc.returncode == 0 and proc.stdout.strip() else None


def resolve(base: str, url: str) -> str:
    if re.match(r"^(https?|file)://", url):
        return url
    return urljoin(base.rstrip("/") + "/", url.lstrip("/"))


def summary(faults: int, waived: int, not_rendered: int) -> str:
    """The closing stdout line; `clean` only when every page rendered."""
    parts = [f"{faults} fault(s), {waived} already waived"] if faults else []
    if not_rendered:
        parts.append(f"{not_rendered} page render(s) failed")
    return "visual: " + ("; ".join(parts) or "clean")


def page_key(url: str) -> tuple[str, str]:
    """Host and path of a full url, without query, fragment or trailing slash."""
    parts = urlparse(url)
    return parts.netloc, parts.path.rstrip("/")


def needs_auth(base: str, pages: list[str], url: str) -> bool:
    """Whether `url`, in any form (path, full url, query, no trailing slash), is a `pages` entry marked `(auth)`."""
    return page_key(resolve(base, url)) in {page_key(resolve(base, p.split()[0])) for p in pages if "(auth)" in p}


def theme_options(how: str) -> tuple[dict, list, str | None]:
    """(new_context kwargs, cookies as (name, value), init script) for a theme line."""
    kind, _, rest = how.partition(" ")
    rest = rest.strip()
    if kind == "media" and rest in ("light", "dark"):
        return {"color_scheme": rest}, [], None
    name, _, value = rest.partition("=")
    if kind == "cookie" and name and value:
        return {}, [(name, value)], None
    if kind == "localStorage" and name and value:
        return {}, [], f"try {{ localStorage.setItem({json.dumps(name)}, {json.dumps(value)}); }} catch (e) {{}}"
    raise ValueError(f"unknown theme setting `{how}`; use `media light|dark`, `cookie k=v` or `localStorage k=v`")


def cookie_jar(target: str, theme: list[tuple[str, str]], auth: list[dict]) -> list[dict]:
    """Cookies for the page's host, site-wide (`path` `/`), so redirects and API calls carry them too.

    An auth cookie keeps its own `domain`/`path` when it has them. A `file://` page gets none.
    """
    host = urlparse(target).hostname
    if not target.startswith("http") or not host:
        return []
    jar = [{"name": n, "value": v, "domain": host, "path": "/"} for n, v in theme]
    for c in auth:
        c = {k: v for k, v in c.items() if k != "url"}
        jar.append({**c, "domain": c.get("domain") or host, "path": c.get("path") or "/"})
    return jar


def run_auth(command: str, root: Path) -> list[dict] | str:
    try:
        proc = subprocess.run(command, shell=True, cwd=root, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "auth-command timed out"
    if proc.returncode != 0:
        return f"auth-command exited {proc.returncode}"
    try:
        cookies = json.loads(proc.stdout)
    except ValueError:
        return "auth-command did not print a JSON cookie list"
    return cookies if isinstance(cookies, list) else "auth-command did not print a JSON cookie list"


def slug(url: str) -> str:
    """File name part for `url`; the hash keeps `/p?tab=a`, `/p?tab=b`, `/a/b` and `/a-b` apart."""
    name = re.sub(r"[^a-zA-Z0-9]+", "-", urlparse(url).path or url).strip("-") or "root"
    return f"{name}-{hashlib.sha1(url.encode()).hexdigest()[:6]}"


def make_sheets(shots: dict, run_dir: Path) -> list[Path]:
    """One image per url × width with the themes side by side; skipped without Pillow."""
    try:
        from PIL import Image
    except ImportError:
        return []
    sheets = []
    for (url, width), by_theme in shots.items():
        cols = []
        for path in by_theme.values():
            img = Image.open(path)
            scale = min(1.0, SHEET_COLUMN / img.width)
            img = img.resize((round(img.width * scale), round(img.height * scale)))
            cols.append(img.crop((0, 0, img.width, min(img.height, SHEET_MAX_HEIGHT))))
        sheet = Image.new("RGB", (sum(c.width for c in cols) + 16 * (len(cols) - 1), max(c.height for c in cols)), "#888")
        x = 0
        for col in cols:
            sheet.paste(col, (x, 0))
            x += col.width + 16
        out = run_dir / f"sheet-{slug(url)}-{width}.png"
        sheet.save(out)
        sheets.append(out)
    return sheets


def crop_box(box: dict, width: int, height: int) -> tuple[int, int, int, int] | None:
    """CROP-sized area around `box` inside a width × height image; None when the box is centred outside it
    (an element scrolled out of its own scroll container is not in the screenshot)."""
    cx, cy = box.get("x", 0) + box.get("w", 0) // 2, box.get("y", 0) + box.get("h", 0) // 2
    if not (0 <= cx < width and 0 <= cy < height):
        return None
    left = max(0, min(cx - CROP[0] // 2, width - CROP[0]))
    top = max(0, min(cy - CROP[1] // 2, height - CROP[1]))
    return left, top, min(width, left + CROP[0]), min(height, top + CROP[1])


def crop_faults(shot: Path, faults: list[dict], run_dir: Path) -> None:
    try:
        from PIL import Image
    except ImportError:
        return
    img = Image.open(shot)
    for f in faults:
        area = crop_box(f.get("box") or {}, img.width, img.height)
        if area:
            img.crop(area).save(run_dir / f"fault-{f['id']}.png")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Render pages and report visible UI faults.")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--waive", nargs=2, action="append", metavar=("KEY", "REASON"),
                        help="waive a fault id or a page url with a reason, then exit; repeatable")
    parser.add_argument("--baseline", action="store_true",
                        help="owner setup: waive every fault found now (clean default branch only)")
    parser.add_argument("urls", nargs="*")
    args = parser.parse_args(argv)

    root = git_root(Path.cwd())
    if root is None:
        return fail("not inside a git repository")
    if args.waive:
        runs = visual_rules.runs_root(root)
        if runs is None:
            return fail("cannot find the git common dir")
        try:
            for key, reason in args.waive:
                visual_rules.add_waiver(runs, key, reason)
                print(f"waived: {key}")
        except ValueError as exc:
            return fail(str(exc))
        return 0
    if not args.urls:
        parser.error("give at least one url or path")
    profile_path = args.profile or root / ".claude" / "project-profile.md"
    try:
        cfg = visual_rules.parse_visual(profile_path.read_text(encoding="utf-8"))
    except OSError:
        cfg = None
    if cfg is None:
        return fail(f"no `## Visual` section in {profile_path}")
    if args.baseline:
        blocker = baseline_blocker(root, cfg.paths)
        if blocker:
            return fail(blocker)
    try:
        for how in cfg.themes.values():
            theme_options(how)
    except ValueError as exc:
        return fail(str(exc))
    runs = visual_rules.runs_root(root)
    if runs is None:
        return fail("cannot find the git common dir")

    if cfg.base_url.startswith("http"):
        try:
            urllib.request.urlopen(cfg.base_url, timeout=5)
        except urllib.error.HTTPError:
            pass  # the server answered; the page itself is checked below
        except (urllib.error.URLError, OSError) as exc:
            return fail(f"base-url {cfg.base_url} unreachable: {exc}; start the dev server")

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError:
        return fail(f"Playwright missing; run through `{COMMAND} …`")

    started = time.time()
    run_dir = runs / ("run-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    run_dir.mkdir(parents=True, exist_ok=True)
    auth: list[dict] | str | None = None
    results: list[dict] = []
    shots: dict[tuple[str, int], dict[str, Path]] = {}
    unverified = 0

    try:
        pw = sync_playwright().start()
    except Exception as exc:  # a plain Exception when the bundled Node.js dies, e.g. without libatomic.so.1 on WSL
        node = shutil.which("node") or "<path of an installed node>"
        return fail(f"Playwright's Node.js did not start: {exc}; install the library named above, or set "
                    f"PLAYWRIGHT_NODEJS_PATH={node} in the environment")
    try:
        try:
            browser = pw.chromium.launch()
        except PlaywrightError as exc:
            lib = re.search(r"lib[\w.+-]+\.so[\d.]*", str(exc))
            hint = f"missing system library {lib.group(0)}; install it" if lib else "run `playwright install chromium`"
            return fail(f"Chromium did not start: {hint}")
        for url in args.urls:
            target = resolve(cfg.base_url, url)
            is_auth = needs_auth(cfg.base_url, cfg.pages, url)
            if is_auth and auth is None:
                auth = run_auth(cfg.auth_command, root) if cfg.auth_command else "no auth-command in the profile"
            for width in WIDTHS:
                for theme, how in cfg.themes.items():
                    res = {"url": url, "width": width, "theme": theme, "status": "ok", "detail": "", "faults": []}
                    results.append(res)
                    if is_auth and isinstance(auth, str):
                        res.update(status="not run (auth)", detail=auth)
                        continue
                    ctx_kwargs, cookies, init = theme_options(how)
                    ctx = browser.new_context(viewport={"width": width, "height": HEIGHT}, **ctx_kwargs)
                    try:
                        jar = cookie_jar(target, cookies, auth if is_auth else [])
                        if jar:
                            ctx.add_cookies(jar)
                        if init:
                            ctx.add_init_script(init)
                        page = ctx.new_page()
                        response = page.goto(target, wait_until="networkidle", timeout=30000)
                        if response is not None and response.status >= 400:
                            res.update(status="error", detail=f"HTTP {response.status}")
                            continue
                        if is_auth and page_key(page.url) != page_key(target):  # expired cookies: a login page
                            res.update(status="not run (auth)", detail=f"redirected to {urlparse(page.url).path}")
                            continue
                        page.evaluate("document.fonts.ready.then(() => true)")
                        found = page.evaluate(JS)
                        unverified += int(found.get("unverified", 0))
                        for f in found.get("faults", []):
                            f["id"] = visual_rules.fault_id(f["check"], url, width, theme, f["path"])
                            f["legacy_id"] = visual_rules.fault_id(f["check"], url, width, theme, f["selector"])
                            res["faults"].append(f)
                        shot = run_dir / f"shot-{slug(url)}-{width}-{theme}.png"
                        page.screenshot(path=str(shot), full_page=True)
                        shots.setdefault((url, width), {})[theme] = shot
                        crop_faults(shot, res["faults"], run_dir)
                    except PlaywrightError as exc:
                        res.update(status="error", detail=str(exc).splitlines()[0][:200])
                    finally:
                        ctx.close()
        browser.close()
    finally:
        pw.stop()

    sheets = make_sheets(shots, run_dir)
    manifest = {"root": str(root), "started": started, "finished": time.time(), "results": results,
                "unverified": unverified, "sheets": [p.name for p in sheets]}
    tmp = run_dir / "manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(run_dir / "manifest.json")

    carried = carry_waivers(runs, results, read_waivers(runs))
    if carried:
        print(f"waivers: {carried} carried over to the new fault ids in {runs / 'waivers.md'}")
    if args.baseline:
        n = write_baseline(runs, results, dt.date.today().isoformat())
        print(f"baseline: {n} fault(s) waived as pre-existing in {runs / 'waivers.md'}")
    waived = read_waivers(runs)
    count = waived_count = 0
    for res in results:
        if res["status"] != "ok":
            print(f"{res['url']} {res['width']} {res['theme']} {res['status']}: {res['detail']}")
        for f in res["faults"]:
            count += 1
            waived_count += f["id"] in waived
            print(fault_line(res, f, waived))
    print(summary(count, waived_count, sum(r["status"] != "ok" for r in results)))
    if unverified:
        print(f"unverified contrast (text over an image or gradient): {unverified}")
    print(f"run: {run_dir}")
    for p in sheets:
        print(f"sheet: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
