"""Generate release notes for the checked-out repository."""

import os
import re
import subprocess
import sys
from collections import defaultdict


HEADINGS = {
    "feat": "Features",
    "fix": "Bug Fixes",
    "perf": "Performance",
    "refactor": "Refactoring",
    "docs": "Documentation",
    "test": "Tests",
    "build": "Build",
    "ci": "Continuous Integration",
    "style": "Style",
    "chore": "Chores",
    "revert": "Reverts",
}
SUBJECT = re.compile(r"([a-zA-Z][\w-]*)(?:\(([^)]+)\))?(!)?:\s+(.+)")
# GitHub App logins end in [bot] and cannot match a user login.
FIRST_CONTRIBUTION = re.compile(
    r"[-*] @([\w-]+) made their first contribution in https?://\S+/pull/(\d+)"
)


def overview(note):
    # Only interpret \n. A doubled backslash before n quotes the sequence.
    return re.sub(r"\\(\\?n)", lambda m: "\n" if m[1] == "n" else r"\n", note)


def commits(previous):
    revision = "HEAD" if previous == "none" else f"{previous}..HEAD"
    log = subprocess.check_output(
        ["git", "log", "--no-merges", "-z", "--format=%h%x00%s%x00%b", revision],
        encoding="utf-8", errors="replace",
    )
    # Git terminates each record with NUL. Bodies may span multiple lines.
    fields = log.split("\0")
    for i in range(0, len(fields) - 1, 3):
        yield fields[i:i + 3]


def changes(records):
    groups = defaultdict(list)
    for sha, subject, body in records:
        match = SUBJECT.fullmatch(subject)
        kind = ""
        breaking = re.search(r"^BREAKING[ -]CHANGE: ", body, re.MULTILINE)
        if match:
            kind, scope, bang, subject = match.groups()
            kind = kind.lower()
            breaking = breaking or bang
            if scope:
                subject = f"**{scope}** — {subject}"
        if breaking:
            subject = f"**Breaking change** — {subject}"
        groups[kind].append(f"- {subject} ({sha})")

    if not groups:
        return "No changes since the previous release."

    custom = sorted(key for key in groups if key and key not in HEADINGS)
    sections = []
    for kind in [*HEADINGS, *custom, ""]:
        if kind in groups:
            heading = HEADINGS.get(kind, kind.capitalize() or "Other Changes")
            sections.append(f"### {heading}\n\n" + "\n".join(groups[kind]))
    return "\n\n".join(sections)


def new_contributors(notes):
    """Only accept GitHub's first-contribution entries, never arbitrary mentions."""
    seen = set()
    in_section = False
    for line in notes.splitlines():
        if line.startswith("## "):
            in_section = line == "## New Contributors"
        if in_section:
            match = FIRST_CONTRIBUTION.fullmatch(line.strip())
            if match:
                login, number = match.groups()
                if login.lower() not in seen:
                    seen.add(login.lower())
                    yield f"- @{login} in #{number}"


def welcome(previous, version):
    # GitHub identifies first-time PR authors across the repository's history.
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    args = [
        "gh", "api", "repos/{owner}/{repo}/releases/generate-notes",
        "-f", f"tag_name={version}", "-f", f"target_commitish={head}", "--jq", ".body",
    ]
    if previous != "none":
        args.extend(["-f", f"previous_tag_name={previous}"])
    try:
        notes = subprocess.check_output(args, text=True, timeout=30)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        print("::warning::GitHub could not identify first-time contributors. "
              "Continuing with the grouped changelog.", file=sys.stderr)
        return ""
    people = list(new_contributors(notes))
    if not people:
        return ""
    return ("## New Contributors\n\nWelcome and thank you for your first contribution!\n\n"
            + "\n".join(people))


def main():
    previous = os.environ["PREVIOUS_VERSION"]
    note = overview(os.environ.get("INPUT_OVERVIEW_NOTE", ""))
    if note:
        print(note + "\n")
    print("## Changes\n")
    if previous == "none":
        print("Initial release\n")
    print(changes(commits(previous)))
    thanks = welcome(previous, os.environ["NEW_VERSION"])
    if thanks:
        print("\n" + thanks)
    print()


if __name__ == "__main__":
    main()
