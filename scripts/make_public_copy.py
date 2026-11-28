"""Build the clean public copy of this project in a separate folder, with a fresh one-commit history.

Why: the working folder's git history carries a personal name and email as commit author, and holds working files
from other sessions. Nothing from that history is published. This script copies only the files on the list below
into a separate folder, removes the temporary public address from the status file, commits with a neutral
author, and writes docs/PUBLISH-LIST.md (in the WORKING folder) for the owner to read before anything is pushed.
It never pushes and never creates a repository.

Usage:  .venv/bin/python scripts/make_public_copy.py "<author email>" ["<commit message>"]
        (the author name is "Keyed In"; pass the GitHub no-reply address of the account that owns the repo)
If the copy already has a history (for example one that has been published), nothing is thrown away: the files are
replaced and ONE new commit is added on top.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
DEST = SRC.parent / "keyed-in-public"
AUTHOR_NAME = "Keyed In"

# Only these go public. Anything not listed stays behind.
INCLUDE = [
    "README.md", "requirements.txt", ".env.example", ".gitignore",
    "app.py", "board.py", "config.py", "db.py", "engine.py", "mock_tms.py", "mock_portal.py", "mock_mail.py",
    "mock_calls.py",
    "docs/spec.md", "docs/STATUS.md",
    "scripts/live_check.py", "scripts/demo_run.py", "scripts/make_call_audio.py", "scripts/make_public_copy.py",
    "tests/test_local.py",
    "templates/desk.html", "templates/fragment.html", "templates/approve.html", "templates/reply.html",
    "templates/ask.html", "templates/login.html", "templates/settings.html", "templates/countdown.html",
    "static/desk.css", "static/tokens.css", "static/favicon.svg", "static/favicon.ico", "static/logo.svg",
    "static/logo-reversed.svg", "static/logo-mark.svg",
    "static/mock-tms.css", "static/mock-portal.css", "static/mock-mail.css", "static/mock-calls.css",
]
LEFT_OUT = [
    (".env", "holds the H API key and the private passwords for the mock sites"),
    ("data/", "the local database, saved run traces and logs"),
    (".venv/", "installed Python packages"),
    (".git/", "the working history: its commits carry a personal name and email as author"),
    ("brand/", "the brand session's working folder (the logo, icon and colour files the app uses are copied into static/)"),
    ("presentation/, submission/, review/, demo-study/, market/", "other sessions' working folders; the privacy scan "
     "flags some of their files, and they are not needed to run the project"),
    ("docs/PUBLISH-LIST.md", "this checklist itself"),
]


def run(*cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def main():
    if len(sys.argv) < 2 or "@" not in sys.argv[1]:
        sys.exit(__doc__)
    email = sys.argv[1]
    message = sys.argv[2] if len(sys.argv) > 2 else ("Keyed In: computer-use agents that type customer orders into "
                                                    "a transport system, check them, and ask before they act")
    # the recorded demo call, if one has been made (it is an invented call spoken by a synthetic voice)
    INCLUDE.extend(sorted(str(p.relative_to(SRC)) for p in (SRC / "static" / "calls").glob("*.mp3")))
    missing = [f for f in INCLUDE if not (SRC / f).exists()]
    if missing:
        sys.exit(f"Listed but not found: {missing}")
    unlisted = [str(p.relative_to(SRC)) for folder in ("templates", "static") for p in (SRC / folder).rglob("*")
                if p.is_file() and str(p.relative_to(SRC)) not in INCLUDE]
    code = [p.name for p in SRC.glob("*.py") if p.name not in INCLUDE]
    if unlisted or code:
        sys.exit(f"In the working folder but not on the publish list (add or leave out on purpose): {unlisted + code}")
    env = {**os.environ, "GIT_AUTHOR_NAME": AUTHOR_NAME, "GIT_AUTHOR_EMAIL": email,
           "GIT_COMMITTER_NAME": AUTHOR_NAME, "GIT_COMMITTER_EMAIL": email}

    # Never throw away a history that has already been published: add a new commit on top of it.
    existing = (DEST / ".git").exists()
    previous = run("git", "rev-parse", "--short", "HEAD", cwd=DEST) if existing else ""
    if existing:
        for item in DEST.iterdir():
            if item.name != ".git":
                shutil.rmtree(item) if item.is_dir() else item.unlink()
    else:
        if DEST.exists():
            shutil.rmtree(DEST)
        DEST.mkdir()
        run("git", "init", "-q", "-b", "main", cwd=DEST)
    run("git", "config", "user.name", AUTHOR_NAME, cwd=DEST)
    run("git", "config", "user.email", email, cwd=DEST)
    for f in INCLUDE:
        (DEST / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SRC / f, DEST / f)

    # The temporary public address must not be published: anyone could reach the mock sites while it is up.
    changed = []
    for f in INCLUDE:
        path = DEST / f
        if path.suffix in (".ico", ".mp3", ".wav"):
            continue
        text = path.read_text()
        cleaned = re.sub(r"https://[a-z0-9-]+\.trycloudflare\.com", "(a temporary address, not published)", text)
        if cleaned != text:
            path.write_text(cleaned)
            changed.append(f)

    # The published README names its own repository (asked for by the coordinator). Only in the copy.
    remote = ""
    try:
        remote = run("git", "remote", "get-url", "origin", cwd=DEST)
    except subprocess.CalledProcessError:
        pass
    if remote.startswith("https://github.com/"):
        readme = DEST / "README.md"
        lines = readme.read_text().split("\n")
        lines.insert(2, f"Repository: {remote.removesuffix('.git')}\n")
        readme.write_text("\n".join(lines))

    run("git", "add", "-A", cwd=DEST)
    if run("git", "status", "--porcelain", cwd=DEST):
        run("git", "commit", "-q", "-m", message, cwd=DEST, env=env)
    head = run("git", "rev-parse", "--short", "HEAD", cwd=DEST)
    files = run("git", "ls-files", cwd=DEST).splitlines()
    log = run("git", "log", "--format=%h | %an | %s", cwd=DEST)
    authors = set(run("git", "log", "--format=%an|%cn", cwd=DEST).splitlines())
    neutral = authors == {f"{AUTHOR_NAME}|{AUTHOR_NAME}"}
    unpushed = ""
    try:
        unpushed = run("git", "log", "--format=%h %s", "origin/main..HEAD", cwd=DEST)
    except subprocess.CalledProcessError:
        pass

    lines = [
        "# What would be published",
        "",
        f"Made {datetime.now().strftime('%H:%M, %a %d %b %Y')} by `scripts/make_public_copy.py`. This tool never "
        "pushes. Read this list; publishing waits for your yes.",
        "",
        f"- **Folder:** `{DEST}` (a separate copy; the working folder is untouched).",
        f"- **History:** {len(log.splitlines())} commit(s), each with author and committer name \"{AUTHOR_NAME}\" and the "
        "GitHub no-reply address of the account that owns the repository (it contains that account's user name "
        "and number, nothing else).",
        f"- **Author check:** {'only the neutral author appears in the history' if neutral else 'CHECK: unexpected author in the history'}.",
        "- **No AI attribution** lines in any commit message.",
        f"- **Removed from the copy:** the temporary public address (replaced by a note) in: {', '.join(changed) or 'no file'}.",
        "- **Added in the copy only:** one line in README.md naming the repository's own address." if remote else
        "- No repository address is named (no remote is set).",
        "- **Not included:** no licence file. Without one, others may look but not reuse; add one if you want reuse.",
        "",
    ]
    if existing and previous and previous != head:
        stat = run("git", "diff", "--stat", previous, head, cwd=DEST)
        names = run("git", "diff", "--name-status", previous, head, cwd=DEST)
        lines += [f"## What changed since the published commit `{previous}`", "",
                  "Not pushed yet" + (f": {unpushed}" if unpushed else "") + ".", "", "```", names, "",
                  stat.splitlines()[-1] if stat else "", "```", ""]
    elif existing:
        lines += ["## What changed since the published commit", "", "Nothing: the copy is identical to it.", ""]
    lines += [f"## Files that would go public ({len(files)})", "", "| File | Bytes | What it is |", "|---|---|---|"]
    what = {
        "README.md": "what the project is and how to run it", "requirements.txt": "the Python packages it needs",
        ".env.example": "names of the settings, with no values", ".gitignore": "what git must never pick up",
        "app.py": "the board, yes/no pages, demo controls", "board.py": "the needs-a-person list",
        "config.py": "names and settings; default mock passwords (the live ones are in .env, not published)",
        "db.py": "the database layout and the invented starting data",
        "engine.py": "the four agents: instructions, hand-offs, checks, approvals",
        "mock_tms.py": "mock transport system", "mock_portal.py": "mock customer order page",
        "mock_mail.py": "mock orders mailbox and outbox", "mock_calls.py": "mock phone-calls page",
        "docs/spec.md": "the design", "docs/STATUS.md": "what was verified live, with timings",
        "scripts/live_check.py": "one agent run from the command line",
        "scripts/make_public_copy.py": "this copy tool", "tests/test_local.py": "local checks, no agent needed",
        "scripts/demo_run.py": "runs the whole demo hands-free, for rehearsal",
        "scripts/make_call_audio.py": "makes the recorded demo call with ElevenLabs text-to-speech (needs a key)",
    }
    for f in files:
        kind = what.get(f) or ("page template" if f.startswith("templates/") else
                               "recorded demo phone call (invented)" if f.startswith("static/calls/") else
                               "style, logo or icon")
        lines.append(f"| `{f}` | {(DEST / f).stat().st_size} | {kind} |")
    lines += ["", "## Left behind on purpose", ""]
    lines += [f"- `{name}`: {why}." for name, why in LEFT_OUT]
    digest = hashlib.sha256("".join(sorted(files)).encode()).hexdigest()[:12]
    lines += ["", "## Commits", "", "```", log, "```", "", f"File-list fingerprint: `{digest}` (changes if the list changes).", ""]
    (SRC / "docs" / "PUBLISH-LIST.md").write_text("\n".join(lines))
    print(f"public copy at {DEST}: {len(files)} files, head {head}, neutral author only: {neutral}")
    print("previous published commit:", previous or "none", "| address removed from:", changed)


if __name__ == "__main__":
    main()
