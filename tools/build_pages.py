#!/usr/bin/env python3
"""Assemble isolated canonical namespaces without publishing anything.

The legacy content is read from its immutable baseline, never from the current
working tree. v0.2 is read from a separately authorized release ref in CI.
Local tests may assemble the current draft without any release authority.
"""
from pathlib import Path
import argparse
import html
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
V01_COMMIT = "40dc9b8f0d68f7646defa7132dc0a466b0b44f92"
SCHEMAS = tuple(f"{n}.schema.json" for n in (
    "action", "actor", "authorization", "common", "decision", "evidence",
    "exception", "justification", "mandate", "recordEvent", "recordset", "result"))
V01_PATHS = (
    "CHANGELOG.md", "CODE_OF_CONDUCT.md", "CONTRIBUTING.md", "GOVERNANCE.md",
    "LICENSE", "LIMITATIONS.md", "NOTICE", "QUICKSTART.md", "README.md",
    "concepts.md", "extending.md", "index.html", "namespace.json", "requirements.txt",
    "examples/automated/payment-release.json",
    "examples/extension/procurement-award-extended.json",
    "examples/extension/public-procurement.schema.json",
    "examples/human-approved/procurement-award.json",
    "examples/invalid/wrong-authorization-version.json",
    "tools/build_examples.py", "tools/gen_schemas.py",
    "validate/prudence_validate.py", "validate/test_validator.py",
) + tuple("schema/" + name for name in SCHEMAS)
V02_PATHS = {
    "proposals/decision-deliberation.md": "proposals/decision-deliberation.md",
    "proposals/continuity.md": "proposals/continuity.md",
    "proposals/integrity-registry.md": "proposals/integrity-registry.md",
    "GOVERNANCE.md": "GOVERNANCE.md", "CONTRIBUTING.md": "CONTRIBUTING.md",
    "CHANGELOG.md": "CHANGELOG.md",
    "LICENSE": "LICENSE", "NOTICE": "NOTICE",
    "examples/v0.2/open-deliberation.json": "examples/open-deliberation.json",
    "examples/v0.2/procurement-deliberation.json": "examples/procurement-deliberation.json",
    **{"schema/v0.2/" + name: "schema/" + name for name in SCHEMAS},
}


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def git_file(ref, path):
    return git("show", f"{ref}:{path}")


def write(dest, data):
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)


def assemble(output, release_ref=None, approval=None):
    """Assemble a fresh artifact; no network or deployment side effects."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    old = output / "open/core/v0.1"
    new = output / "open/core/v0.2"
    for path in V01_PATHS:
        write(old / path, git_file(V01_COMMIT, path))
    for source, target in V02_PATHS.items():
        content = git_file(release_ref, source) if release_ref else (ROOT / source).read_bytes()
        write(new / target, content)
    for version, location in (("0.1", old), ("0.2", new)):
        for name in SCHEMAS:
            expected = f"https://prudence.signalprivatemarkets.com/open/core/v{version}/schema/{name}"
            if json.loads((location / "schema" / name).read_bytes())["$id"] != expected:
                raise ValueError(f"Incorrect canonical schema ID: {expected}")

    commit = git("rev-parse", release_ref + "^{commit}").decode().strip() if release_ref else None
    manifest = {"version": "0.2", "commit": commit, "approvalReference": approval,
                "status": "release" if release_ref else "local-test-only"}
    write(new / "publication.json", (json.dumps(manifest, indent=2) + "\n").encode())
    source_url = ("https://github.com/Signal-Private-Markets/prudence/tree/" + commit
                  if commit else "https://github.com/Signal-Private-Markets/prudence")
    links = "".join(f'<li><a href="schema/{name}">{name}</a></li>' for name in SCHEMAS)
    write(new / "index.html", (
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>PRUDENCE v0.2</title>'
        '<h1>PRUDENCE v0.2</h1><p>Decision Deliberation</p>'
        '<p><a href="proposals/decision-deliberation.md">Specification</a> · <a href="proposals/continuity.md">Continuity and integrity</a> · <a href="proposals/integrity-registry.md">Integrity Registry</a> · '
        f'<a href="{html.escape(source_url, quote=True)}">Source and validator</a> · '
        '<a href="../v0.1/">v0.1</a></p><h2>Canonical schemas</h2><ul>' + links +
        '</ul><p><a href="examples/procurement-deliberation.json">Approved example</a> · '
        '<a href="examples/open-deliberation.json">Proposed example</a> · '
        '<a href="publication.json">Publication metadata</a></p></html>').encode())
    write(output / "CNAME", b"prudence.signalprivatemarkets.com\n")
    write(output / "index.html", b'<!doctype html><html lang="en"><meta charset="utf-8"><title>PRUDENCE</title><h1>PRUDENCE open core</h1><ul><li><a href="/open/core/v0.1/">v0.1</a></li><li><a href="/open/core/v0.2/">v0.2</a></li></ul></html>\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--release-ref", choices=["refs/tags/v0.2"])
    parser.add_argument("--approval-reference")
    args = parser.parse_args()
    if args.release_ref:
        prefix = "https://github.com/Signal-Private-Markets/prudence/"
        if not args.approval_reference or not args.approval_reference.startswith((prefix+"pull/", prefix+"issues/")):
            parser.error("a recorded written release approval reference is required")
        # Resolve a real tag and require its commit to be on main.
        git("rev-parse", "--verify", args.release_ref + "^{commit}")
        git("merge-base", "--is-ancestor", args.release_ref, "refs/remotes/origin/main")
    elif args.approval_reference:
        parser.error("approval reference is only used with the authorized release ref")
    assemble(args.output, args.release_ref, args.approval_reference)


if __name__ == "__main__":
    main()
