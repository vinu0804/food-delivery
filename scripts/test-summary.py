#!/usr/bin/env python3
"""Summarise a JUnit XML report (pytest --junitxml) for GitHub Actions.

  test-summary.py "<title>" report.xml   -> Markdown table for $GITHUB_STEP_SUMMARY
  test-summary.py --oneline report.xml   -> e.g. "13 passed, 0 failed, 2 skipped"
"""
import sys
import xml.etree.ElementTree as ET


def load(path):
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    cases = [c for s in suites for c in s.iter("testcase")]
    rows = []
    for c in cases:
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


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--oneline":
        rows = load(sys.argv[2])
        print("no report" if rows is None else "%d passed, %d failed, %d skipped" % counts(rows))
        return
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    title, rows = sys.argv[1], load(sys.argv[2])
    print(f"### {title}\n")
    if rows is None:
        print("No test report was produced (the tests did not run).\n")
        return
    p, f, s = counts(rows)
    print(f"**{p} passed, {f} failed, {s} skipped**\n")
    print("| Test | Result |\n|---|---|")
    for name, state in rows:
        print(f"| `{name}` | {state} |")
    print()


if __name__ == "__main__":
    main()
