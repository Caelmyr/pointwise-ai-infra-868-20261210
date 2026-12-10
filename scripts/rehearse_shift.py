#!/usr/bin/env python3
"""End-of-shift rehearsal for the quiet-v2 listening workbench.

Runs the complete field playbook against a single SQLite state file:

1.  ``demo``            - the deterministic four documented pairs, the signed
                          ``clear-approval`` certificate and the ``pond-job``.
2.  ``load`` + ``witness`` - the post-swap uncertain book plus the trusted
                          witness, producing feasible one-to-one associations
                          and the reachable improvement bounds at 7/8.
3.  ``certify``         - the default per-clip license (pond only, shelf waits)
                          and the conservative whole-panel review.
4.  restart attempts    - out-of-scope shelf and unauthorized clips are
                          rejected, while the earlier certificate and job keep
                          their original evidence basis.

The script itself only uses the standard library and reads example JSON through
explicit paths, so it can be launched with ``python3 -I``.  Child workbench
processes run from a neutral directory with a clean environment that exposes
only the trusted source tree on ``PYTHONPATH``.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
EXAMPLES = ROOT / "examples"
STATE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/listen.sqlite")
RULE = {"minimum_pairs": 2, "threshold": "7/8"}


def _env():
    # Neutral environment: only the trusted source tree is importable; the
    # example JSON files are parsed as data, never used as an import path.
    return {"PYTHONPATH": str(SRC), "PATH": "/usr/bin:/bin", "HOME": str(Path.home())}


def run(*args):
    command = [sys.executable, "-m", "calltrace", *args, "--state", str(STATE)]
    completed = subprocess.run(
        command, check=True, capture_output=True, text=True, cwd="/", env=_env(),
    )
    return json.loads(completed.stdout)


def expect_conflict(label, *args):
    command = [sys.executable, "-m", "calltrace", *args, "--state", str(STATE)]
    completed = subprocess.run(
        command, capture_output=True, text=True, cwd="/", env=_env(),
    )
    assert completed.returncode == 2, f"{label}: expected a refusal, got success"
    error = json.loads(completed.stderr)["error"]
    print(f"  refused [{label}]: {error}")
    return error


def heading(text):
    print(f"\n=== {text} ===")


def main():
    STATE.unlink(missing_ok=True)
    for suffix in ("-wal", "-shm"):
        Path(str(STATE) + suffix).unlink(missing_ok=True)

    heading("1. deterministic four-pair demo")
    demo = run("demo")
    clear = demo["certificate"]
    assert clear["result"] == "approved"
    assert [grant["clip"] for grant in clear["scope"]] == ["old-p1", "old-p2", "old-s1", "old-s2"]
    print(f"  certificate clear-approval: {clear['result']}")
    handover = run("handover", "--json", json.dumps({"job": "pond-job"}))
    print(f"  pond-job handover: {handover['input_clip']} -> {handover['reference_clip']} "
          f"({handover['sector']}, {handover['processor']})")
    assert (handover["input_clip"], handover["reference_clip"]) == ("old-p1", "new-p1")

    heading("2. load uncertain book and trusted witness")
    run("load", "--input", str(EXAMPLES / "uncertain.json"))
    review = run("witness", "--input", str(EXAMPLES / "witness.json"))
    panel = review["panel"]
    print(f"  feasible improvement fraction support: {panel['improvement_fraction_support']}")
    print(f"  reachable bounds: {panel['improvement_bounds']}")
    print(f"  maximum feasible pairs: {panel['maximum_pairs']}, uncovered: {panel['uncovered_clips']}")
    group = review["feasibility"]["groups"][0]
    print(f"  undecided groups: {[g['label'] for g in panel['undecided_groups']]}")
    print(f"  edge status: {group['edge_status']}")
    assert panel["improvement_bounds"] == {"minimum": "3/4", "maximum": "1"}
    assert group["improved_support"] == [1, 2]

    heading("3. default license: certify confirmed pond clips individually")
    confirmed = run("certify", "--json", json.dumps({
        "certificate": "uncertain-proof", "trial": "uncertain", "rule": RULE,
    }))
    print(f"  uncertain-proof result: {confirmed['result']}")
    print(f"  panel reservations (retention record): {confirmed['panel_reservations']}")
    print(f"  authorized scope: {sorted(g['clip'] for g in confirmed['scope'])}")
    assert confirmed["result"] == "approved"
    assert sorted(g["clip"] for g in confirmed["scope"]) == ["old-p1", "old-p2"]

    heading("3b. conservative whole-panel review (all feasible links must pass)")
    panel_cert = run("certify", "--json", json.dumps({
        "certificate": "uncertain-panel", "trial": "uncertain", "mode": "panel", "rule": RULE,
    }))
    print(f"  uncertain-panel result: {panel_cert['result']}")
    print(f"  objections: {panel_cert['objections']}")
    assert panel_cert["result"] == "held"
    assert panel_cert["scope"] == []

    heading("4. restart: out-of-scope and unauthorized registrations must fail")
    expect_conflict("shelf clip old-s1", "apply", "--json", json.dumps({
        "job": "shelf-try", "certificate": "uncertain-proof",
        "clip": "old-s1", "sector": "shelf", "processor": "quiet-v2",
    }))
    expect_conflict("shelf clip old-s2", "apply", "--json", json.dumps({
        "job": "shelf-try-2", "certificate": "uncertain-proof",
        "clip": "old-s2", "sector": "shelf", "processor": "quiet-v2",
    }))
    expect_conflict("unknown clip", "apply", "--json", json.dumps({
        "job": "stranger", "certificate": "uncertain-proof",
        "clip": "old-ghost", "sector": "pond", "processor": "quiet-v2",
    }))
    expect_conflict("foreign processor", "apply", "--json", json.dumps({
        "job": "wrong-processor", "certificate": "uncertain-proof",
        "clip": "old-p2", "sector": "pond", "processor": "quiet-v9",
    }))
    expect_conflict("held panel certificate", "apply", "--json", json.dumps({
        "job": "panel-job", "certificate": "uncertain-panel",
        "clip": "old-p1", "sector": "pond", "processor": "quiet-v2",
    }))

    heading("5. re-open state: earlier basis is immutable")
    pond_job = run("apply", "--json", json.dumps({
        "job": "pond-p2", "certificate": "uncertain-proof",
        "clip": "old-p2", "sector": "pond", "processor": "quiet-v2",
    }))
    print(f"  registered pond-p2 -> {pond_job['paired_after']} under trial {pond_job['trial']}")
    proof = run("proof", "--json", json.dumps({"certificate": "clear-approval"}))
    print(f"  clear-approval still verifies {proof['verified_trial']['verified_pairs']} "
          f"pairs with {proof['verified_trial']['registered_jobs']} job")
    manifest = run("manifest", "--json", json.dumps({
        "jobs": ["pond-job", "pond-p2"], "processor": "quiet-v2",
    }))
    print(f"  manifest clip_count={manifest['clip_count']} "
          f"jobs={[j['input_clip'] for j in manifest['jobs']]}")
    assert manifest["clip_count"] == 2

    heading("rehearsal complete")
    print(f"state file: {STATE}")


if __name__ == "__main__":
    main()
