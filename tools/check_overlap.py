#!/usr/bin/env python3
"""Check the active changes. Run in the root of the spec repo: tools/check_overlap.py [--warn overlap stale]
overlap: two changes modify the same requirement.
duplicate ID: an added scenario ID is already in use.
bad ID: a new scenario ID does not start with the change name (change add-login: ADD-LOGIN-1). Always an error.
long requirement: the text of a requirement is longer than 500 characters. `openspec validate --strict` accepts
this in a delta, but rejects the living spec after the archive. Always an error.
stale: the same requirement in the living spec changed after the last commit of the delta.
The categories after --warn (overlap, duplicate, stale) are shown but are not failures. CI uses --warn overlap stale."""
import argparse
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--warn", nargs="*", default=[], choices=["overlap", "duplicate", "stale"])
args = ap.parse_args()

ROOT = Path("openspec")
SECTION = re.compile(r"^## (ADDED|MODIFIED|REMOVED|RENAMED) Requirements", re.I)
REQ = re.compile(r"Requirement:\s*(.+?)`?\s*$")
MAX_TEXT = 500  # the limit of `openspec validate --strict` for the requirement text of a living spec
SCN = re.compile(r"^#### Scenario:\s*([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-\d+)(?![\w-])")


def git(*cmd):
    return subprocess.run(["git", *cmd], capture_output=True, text=True).stdout


def block(spec_text, req):
    """Return the text of one requirement in the living spec."""
    out, inside = [], False
    for line in spec_text.splitlines():
        if line.startswith("### "):
            m = REQ.search(line)
            inside = bool(m and m.group(1).strip() == req)
        elif line.startswith("## "):
            inside = False
        elif inside and line.strip():
            out.append(line.strip())
    return "\n".join(out)


living_ids = set()
def long_requirements(delta_text):
    """Return the names of the ADDED and MODIFIED requirements with a text longer than MAX_TEXT."""
    out, op, req, text = [], None, None, []

    def close():
        if req and op in ("ADDED", "MODIFIED") and len(" ".join(text)) > MAX_TEXT:
            out.append(req)

    for line in delta_text.splitlines() + ["## end"]:
        if line.startswith("#"):
            if line.startswith("## ") or line.startswith("### "):
                close()
                req = None
            if m := SECTION.match(line):
                op = m.group(1).upper()
            elif line.startswith("### ") and (m := REQ.search(line)):
                req, text = m.group(1).strip(), []
            elif req:
                close()  # a scenario starts: the requirement text is complete
                req = None
        elif req and line.strip():
            text.append(line.strip())
    return out


touched = defaultdict(set)  # (capability, requirement) -> change names
ids = defaultdict(set)      # scenario ID -> sources
errors = []

for spec in ROOT.glob("specs/*/spec.md"):
    for line in spec.read_text(encoding="utf-8").splitlines():
        if m := SCN.match(line):
            ids[m.group(1)].add(f"living spec ({spec.parts[2]})")
            living_ids.add(m.group(1))

for delta in sorted(ROOT.glob("changes/*/specs/*/spec.md")):
    change, cap = delta.parts[2], delta.parts[4]
    living = ROOT / "specs" / cap / "spec.md"
    base = git("log", "-1", "--format=%H", "--", str(delta)).strip()
    old = git("show", f"{base}:{living.as_posix()}") if base else ""
    new = living.read_text(encoding="utf-8") if living.exists() else ""
    for req in long_requirements(delta.read_text(encoding="utf-8")):
        errors.append(("format", f"long requirement in {change}: {cap} / {req} has more than {MAX_TEXT} characters. "
                       "Move details into scenarios, or split it into more requirements"))
    op = None
    prefix = re.sub(r"[^A-Z0-9]+", "-", change.upper()).strip("-")
    for line in delta.read_text(encoding="utf-8").splitlines():
        if m := SECTION.match(line):
            op = m.group(1).upper()
        elif op != "REMOVED" and (m := SCN.match(line)):
            sid = m.group(1)
            if op == "ADDED":
                ids[sid].add(change)
            if sid not in living_ids and not re.fullmatch(re.escape(prefix) + r"-\d+", sid):
                errors.append(("format", f"bad ID {sid} in {change}: a new scenario ID must be {prefix}-<number>"))
        elif op != "REMOVED" and line.startswith("#### Scenario:"):
            errors.append(("format", f"bad ID in {change}: no scenario ID in '{line.strip()}'"))
        elif op and (line.startswith("### ") or op == "RENAMED") and (m := REQ.search(line)):
            req = m.group(1).strip()
            touched[(cap, req)].add(change)
            is_target = op != "ADDED" and "TO:" not in line
            if base and is_target and block(old, req) != block(new, req):
                errors.append(("stale", f"stale {change}: {cap} / {req} changed after the last commit of the delta"))

for (cap, req), changes in sorted(touched.items()):
    if len(changes) > 1:
        errors.append(("overlap", f"overlap {cap} / {req}: {', '.join(sorted(changes))}"))
for sid, sources in sorted(ids.items()):
    if len(sources) > 1:
        errors.append(("duplicate", f"duplicate ID {sid}: {', '.join(sorted(sources))}"))

for kind, msg in errors:
    print(("WARNING " if kind in args.warn else "ERROR ") + msg)
if not errors:
    print("OK no overlap, no duplicate ID, no stale delta")
sys.exit(1 if any(kind not in args.warn for kind, _ in errors) else 0)
