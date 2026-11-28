"""Build the clean public copy of this project in a separate folder, with a fresh one-commit history.

Why: the working folder's git history carries a personal name and email as commit author, and holds working files
from other sessions. Nothing from that history is published. This script copies only the files on the list below
into a new folder, removes the temporary public address from the status file, makes ONE commit with a neutral
author, and writes docs/PUBLISH-LIST.md (in the WORKING folder) for the owner to read before anything is pushed.
It never pushes and never creates a repository.

Usage:  .venv/bin/python scripts/make_public_copy.py "<author email>"
        (the author name is "Keyed In"; pass the GitHub no-reply address of the account that will own the repo)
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
    "docs/spec.md", "docs/STATUS.md",
    "scripts/live_check.py", "scripts/make_public_copy.py",
    "tests/test_local.py",
    "templates/desk.html", "templates/fragment.html", "templates/approve.html", "templates/reply.html",
    "templates/login.html",
    "static/desk.css", "static/tokens.css", "static/favicon.svg", "static/favicon.ico", "static/logo.svg",
    "static/logo-reversed.svg", "static/logo-mark.svg",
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
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir()
    missing = [f for f in INCLUDE if not (SRC / f).exists()]
    if missing:
        sys.exit(f"Listed but not found: {missing}")
    for f in INCLUDE:
        (DEST / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SRC / f, DEST / f)

    # The temporary public address must not be published: anyone could reach the mock sites while it is up.
    changed = []
    for f in INCLUDE:
        path = DEST / f
        if path.suffix in (".ico",):
            continue
        text = path.read_text()
        cleaned = re.sub(r"https://[a-z0-9-]+\.trycloudflare\.com", "(a temporary address, not published)", text)
        if cleaned != text:
            path.write_text(cleaned)
            changed.append(f)

    env = {**os.environ, "GIT_AUTHOR_NAME": AUTHOR_NAME, "GIT_AUTHOR_EMAIL": email,
           "GIT_COMMITTER_NAME": AUTHOR_NAME, "GIT_COMMITTER_EMAIL": email}
    run("git", "init", "-q", "-b", "main", cwd=DEST)
    run("git", "config", "user.name", AUTHOR_NAME, cwd=DEST)
    run("git", "config", "user.email", email, cwd=DEST)
    run("git", "add", "-A", cwd=DEST)
    run("git", "commit", "-q", "-m", "Keyed In: computer-use agents that type customer orders into a transport "
        "system, check them, and ask before they act", cwd=DEST, env=env)
    files = run("git", "ls-files", cwd=DEST).splitlines()
    log = run("git", "log", "--format=%h | %an | %s", cwd=DEST)
    authors = run("git", "log", "--format=%an <%ae> / %cn <%ce>", cwd=DEST)
    neutral = all(AUTHOR_NAME in line for line in authors.splitlines()) and len(authors.splitlines()) == 1

    lines = [
        "# What would be published",
        "",
        f"Made {datetime.now().strftime('%H:%M, %a %d %b %Y')} by `scripts/make_public_copy.py`. Nothing has been "
        "pushed and no repository has been created. Read this list; publishing waits for your yes.",
        "",
        f"- **Folder:** `{DEST}` (a fresh copy; the working folder is untouched).",
        f"- **History:** one commit. Author and committer name: \"{AUTHOR_NAME}\". Author email: the GitHub no-reply "
        "address of the account that will own the repository (it contains that account's user name and number, "
        "nothing else; GitHub shows the commit as made by that account).",
        f"- **Author check:** {'only the neutral author appears in the history' if neutral else 'CHECK: unexpected author in the history'}.",
        "- **No AI attribution** lines in the commit message.",
        f"- **Removed from the copy:** the temporary public address (replaced by a note) in: {', '.join(changed) or 'no file'}.",
        "- **Not included:** no licence file. Without one, others may look but not reuse; add one if you want reuse.",
        "",
        f"## Files that would go public ({len(files)})",
        "",
        "| File | Bytes | What it is |",
        "|---|---|---|",
    ]
    what = {
        "README.md": "what the project is and how to run it", "requirements.txt": "the Python packages it needs",
        ".env.example": "names of the settings, with no values", ".gitignore": "what git must never pick up",
        "app.py": "the board, yes/no pages, demo controls", "board.py": "the needs-a-person list",
        "config.py": "names and settings; default mock passwords (the live ones are in .env, not published)",
        "db.py": "the database layout and the invented starting data",
        "engine.py": "the four agents: instructions, hand-offs, checks, approvals",
        "mock_tms.py": "mock transport system", "mock_portal.py": "mock customer order page",
        "mock_mail.py": "mock orders mailbox and outbox", "docs/spec.md": "the design",
        "docs/STATUS.md": "what was verified live, with timings", "scripts/live_check.py": "one agent run from the command line",
        "scripts/make_public_copy.py": "this copy tool", "tests/test_local.py": "local checks, no agent needed",
    }
    for f in files:
        kind = what.get(f) or ("page template" if f.startswith("templates/") else "style, logo or icon")
        lines.append(f"| `{f}` | {(DEST / f).stat().st_size} | {kind} |")
    lines += ["", "## Left behind on purpose", ""]
    lines += [f"- `{name}`: {why}." for name, why in LEFT_OUT]
    digest = hashlib.sha256("".join(sorted(files)).encode()).hexdigest()[:12]
    lines += ["", "## Commit", "", "```", log, "```", "", f"File-list fingerprint: `{digest}` (changes if the list changes).", ""]
    (SRC / "docs" / "PUBLISH-LIST.md").write_text("\n".join(lines))
    print(f"public copy at {DEST}: {len(files)} files, 1 commit, neutral author only: {neutral}")
    print("address removed from:", changed)


if __name__ == "__main__":
    main()
