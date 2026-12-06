"""Sealed-build helper: test summary and skipped-test report for one CI leg.

Reads the surefire/failsafe XML reports for counts and skip messages. For tests
aborted by an assumption (JUnit's generic "assumption is not true"), it uses the
locations SkipReasonListener recorded in target/skip-reasons.txt to print the
source line of the assume* call that skipped them. One line per reason, then the
summary, so both stay inside the tail of the job log.
"""
import collections
import glob
import os
import re
import xml.etree.ElementTree as ET

MAX_LINE = 240
DISABLED_SIG = re.compile(r"^public .* is @Disabled$")
SRC_CACHE = {}


def source_line(cls, fname, lineno):
    pkg = cls.split("$")[0].rsplit(".", 1)[0].replace(".", "/")
    key = (pkg, fname)
    if key not in SRC_CACHE:
        hits = glob.glob("*/src/*/java/%s/%s" % (pkg, fname)) + glob.glob("*/src/*/*/java/%s/%s" % (pkg, fname))
        SRC_CACHE[key] = open(hits[0], encoding="utf-8", errors="replace").read().splitlines() if hits else None
    lines = SRC_CACHE[key]
    if not lines or lineno < 1 or lineno > len(lines):
        return None
    code = lines[lineno - 1].strip()
    i = lineno
    while not code.endswith((";", "{", ")")) and i < len(lines) and i < lineno + 3:
        code += " " + lines[i].strip()
        i += 1
    return code


def listener_reasons():
    reasons = collections.defaultdict(set)
    for f in glob.glob("**/target/skip-reasons.txt", recursive=True):
        for raw in open(f, encoding="utf-8", errors="replace"):
            parts = raw.rstrip("\n").split("\t")
            if len(parts) < 4:
                continue
            cls, method, where, msg = parts[:4]
            reason = msg if msg not in ("", "None") else "aborted"
            if where:
                wcls, wfile, wline = where.split("|")
                code = source_line(wcls, wfile, int(wline))
                reason = "condition not met: %s" % (code or ("%s [%s:%s]" % (msg, wfile, wline)))
                if msg and msg != "None" and not msg.startswith("Assumption failed: assumption is not"):
                    reason += " (%s)" % msg
            reasons[(cls.rsplit(".", 1)[-1], method)].add(reason)
    return reasons


def h2spec_report():
    """testsuite-http2 runs h2spec; specs listed in its pom's <excludeSpecs> are known deviations the plugin ignores."""
    if not os.path.exists("build.output"):
        return
    text = open("build.output", encoding="utf-8", errors="replace").read()
    for m in re.finditer(r"^\s*(\d+) tests, (\d+) passed, (\d+) skipped, (\d+) failed\s*$", text, re.M):
        ignored = re.search(r"All test cases passed\. (\d+) test cases ignored\.", text[m.end():])
        if ignored and ignored.group(1) == m.group(4):
            print(
                "H2SPEC (testsuite-http2): %s spec cases, %s passed, %s not passed - all %s are listed in "
                "testsuite-http2/pom.xml <excludeSpecs> (known upstream deviations), so h2spec-maven-plugin "
                "reports 'All test cases passed. %s test cases ignored.'"
                % (m.group(1), m.group(2), m.group(4), m.group(4), m.group(4))
            )
        else:
            print("H2SPEC (testsuite-http2): %s" % m.group(0))


def main():
    tot = collections.Counter()
    skips = collections.defaultdict(collections.Counter)
    by_listener = listener_reasons()
    files = glob.glob("**/target/surefire-reports/TEST-*.xml", recursive=True)
    files += glob.glob("**/target/failsafe-reports/TEST-*.xml", recursive=True)
    for f in files:
        for tc in ET.parse(f).getroot().iter("testcase"):
            tot["run"] += 1
            for kind in ("failure", "error"):
                if tc.find(kind) is not None:
                    tot[kind] += 1
            sk = tc.find("skipped")
            if sk is None:
                continue
            tot["skipped"] += 1
            cls = tc.get("classname", "").rsplit(".", 1)[-1]
            name = tc.get("name", "")
            method = re.split(r"[(\[{]", name, 1)[0]
            msg = (sk.get("message") or sk.text or "").strip().splitlines()
            msg = msg[0][:200] if msg else ""
            found = by_listener.get((cls, method)) or by_listener.get((cls, "*"))
            if found and (not msg or "TestAbortedException" in msg or "Assumption failed" in msg):
                reason = " | ".join(sorted(found))
            elif DISABLED_SIG.match(msg):
                reason = "@Disabled in upstream source"
            else:
                reason = msg or "skipped without message"
            skips[reason]["%s#%s" % (cls, method)] += 1
    for reason, names in sorted(skips.items(), key=lambda kv: -sum(kv[1].values())):
        listed = ", ".join(n if c == 1 else "%s x%d" % (n, c) for n, c in names.most_common())
        line = "SKIPPED %d: %s :: %s" % (sum(names.values()), reason, listed)
        print(line if len(line) <= MAX_LINE else line[: MAX_LINE - 5] + " ...")
    h2spec_report()
    print(
        "TEST SUMMARY: tests run %d, passed %d, failures %d, errors %d, skipped %d"
        % (
            tot["run"],
            tot["run"] - tot["failure"] - tot["error"] - tot["skipped"],
            tot["failure"],
            tot["error"],
            tot["skipped"],
        )
    )


if __name__ == "__main__":
    os.chdir(os.environ.get("REPORT_ROOT", "."))
    main()
