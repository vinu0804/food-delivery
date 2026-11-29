#!/usr/bin/env python3
"""Summarise one or more JUnit XML reports (pytest --junitxml) for GitHub Actions.

  test-summary.py "<title>" report.xml [more.xml ...]   -> Markdown table for $GITHUB_STEP_SUMMARY
  test-summary.py --oneline report.xml [more.xml ...]   -> e.g. "13 passed, 0 failed, 2 skipped"

With several reports, each one is a suite named after its file (qa-results/unit.xml -> unit).
A missing report counts as a suite that did not run.
"""
import os
import sys
import xml.etree.ElementTree as ET


def load(path):
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    rows = []
    for c in (c for s in suites for c in s.iter("testcase")):
        if c.find("failure") is not None or c.find("error") is not None:
            state = "❌ failed"
        elif c.find("skipped") is not None:
            state = "⏭️ skipped"
        else:
            state = "✅ passed"
        rows.append((c.get("name"), state))
    return rows


def counts(rows):
    return (sum(s.endswith("passed") for _, s in rows), sum(s.endswith("failed") for _, s in rows),
            sum(s.endswith("skipped") for _, s in rows))


def suite_name(path):
    return os.path.splitext(os.path.basename(path))[0]


def oneline(paths):
    reports = [load(p) for p in paths]
    rows = [r for rep in reports if rep for r in rep]
    missing = [suite_name(p) for p, rep in zip(paths, reports) if rep is None]
    if len(missing) == len(paths):
        return "no report"
    text = "%d passed, %d failed, %d skipped" % counts(rows)
    if missing:
        text += " (no report: %s)" % ", ".join(missing)
    return text


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--oneline":
        print(oneline(sys.argv[2:]))
        return
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    title, paths = sys.argv[1], sys.argv[2:]
    print(f"### {title}\n")
    print(f"**{oneline(paths)}**\n")
    many = len(paths) > 1
    for path in paths:
        rows = load(path)
        if many:
            print(f"#### {suite_name(path)}\n")
        if rows is None:
            print("No test report was produced (the tests did not run).\n")
            continue
        if many:
            print("%d passed, %d failed, %d skipped\n" % counts(rows))
        print("| Test | Result |\n|---|---|")
        for name, state in rows:
            print(f"| `{name}` | {state} |")
        print()


if __name__ == "__main__":
    main()
