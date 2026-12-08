#!/usr/bin/env python3
"""Screen a vector-add candidate on the host and, optionally, an FPGA part."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import hardware


EXPECTED_TESTS = 70
EXPECTED_SEED = 7
EXAMPLE_DIR = Path(__file__).resolve().parent
REPOSITORY = EXAMPLE_DIR.parents[1]
BUILD_DIR = REPOSITORY / "build" / "vector_add"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(64 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_report(report: dict, directory: Path) -> Path:
    path = directory / "report.json"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as temp:
        json.dump(report, temp, indent=2, sort_keys=True)
        temp.write("\n")
    Path(temp.name).replace(path)
    return path


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, default=EXAMPLE_DIR / "hls_candidate.cpp",
                        help="Self-contained HLS-C++ source implementing the public vector_add interface.")
    parser.add_argument("--draft", type=Path,
                        help="Optional behavioral draft to check against the same host reference first.")
    parser.add_argument("--part", help="Exact AMD FPGA part recognized by the installed Vitis HLS.")
    parser.add_argument("--clock-ns", type=float, help="Requested FPGA clock period in nanoseconds.")
    args = parser.parse_args()
    if (args.part is None) != (args.clock_ns is None):
        parser.error("--part and --clock-ns must be supplied together")
    if args.part is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.part):
        parser.error("--part must be an FPGA part identifier")
    if args.clock_ns is not None and (not math.isfinite(args.clock_ns) or args.clock_ns <= 0):
        parser.error("--clock-ns must be finite and positive")
    for source in (args.candidate, args.draft):
        if source is not None and not source.is_file():
            parser.error(f"source file does not exist: {source}")
    return args


def find_compiler() -> str | None:
    requested = os.environ.get("CXX")
    if requested:
        return shutil.which(requested)
    for name in ("c++", "g++", "clang++"):
        compiler = shutil.which(name)
        if compiler:
            return compiler
    return None


def host_check(compiler: str, directory: Path, source: str, phase: str) -> dict:
    binary = directory / phase
    compile_result = subprocess.run(
        [
            compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
            "-Wno-unknown-pragmas", "reference.cpp", source, "testbench.cpp",
            "-o", binary.name,
        ],
        cwd=directory, capture_output=True, text=True, check=False, timeout=120,
    )
    check = {"status": "fail", "host_test_count": 0, "compile_returncode": compile_result.returncode}
    if compile_result.returncode != 0:
        check["error"] = "compile_failed"
        sys.stderr.write(compile_result.stderr)
        return check

    result = subprocess.run([str(binary)], cwd=directory, capture_output=True, text=True,
                            check=False, timeout=30)
    check["run_returncode"] = result.returncode
    match = re.fullmatch(r"PASS host_tests=(\d+) seed=(\d+)", result.stdout.strip())
    if result.returncode != 0 or match is None or tuple(map(int, match.groups())) != (EXPECTED_TESTS, EXPECTED_SEED):
        check["error"] = "host_equivalence_failed"
        sys.stderr.write(result.stderr)
        return check
    check.update(status="pass", host_test_count=EXPECTED_TESTS)
    return check


def main() -> int:
    args = arguments()
    target = {"part": args.part, "clock_ns": args.clock_ns} if args.part is not None else None
    destination = BUILD_DIR if target is None else BUILD_DIR / "targets" / args.part / f"{args.clock_ns!r}ns"
    destination.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="run-", dir=destination))
    sources = {
        "reference.cpp": EXAMPLE_DIR / "reference.cpp",
        "candidate.cpp": args.candidate,
        "testbench.cpp": EXAMPLE_DIR / "testbench.cpp",
    }
    if args.draft is not None:
        sources["draft.cpp"] = args.draft
    for name, path in sources.items():
        shutil.copyfile(path, directory / name)
    hashes = {name: sha256(directory / name) for name in sources}
    report: dict = {
        "status": "fail",
        "host_test_count": 0,
        "seed": EXPECTED_SEED,
        "source_sha256": {
            str(path.resolve().relative_to(REPOSITORY)) if path.resolve().is_relative_to(REPOSITORY)
            else str(path.resolve()): hashes[name]
            for name, path in sources.items()
        },
        "staged_source_sha256": hashes,
        "target": target,
        "verification_profile": "public_vector_add",
        "run_directory": str(directory),
        "host_checks": {},
        "hardware_stages": dict.fromkeys(
            ("csim", "csynth", "rtl_cosim", "device_fit", "rtl_hash_admission"), "not_run"
        ),
    }

    def finish(exit_code: int) -> int:
        write_report(report, directory)
        path = write_report(report, destination)
        print(f"report={path.relative_to(REPOSITORY)}")
        return exit_code

    compiler = find_compiler()
    if compiler is None:
        report["error"] = "no_cpp17_compiler"
        print("ERROR: no C++ compiler found (tried CXX, c++, g++, clang++)", file=sys.stderr)
        return finish(2)

    try:
        compiler_version = subprocess.run([compiler, "--version"], capture_output=True, text=True,
                                          check=False, timeout=30).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired) as error:
        report["error"] = type(error).__name__
        return finish(2)
    report["compiler"] = Path(compiler).name
    report["compiler_version"] = compiler_version[0] if compiler_version else "unknown"

    checks = [("draft", "draft.cpp")] if args.draft is not None else []
    checks.append(("candidate", "candidate.cpp"))
    for phase, source in checks:
        try:
            check = host_check(compiler, directory, source, phase)
        except (OSError, subprocess.TimeoutExpired) as error:
            check = {"status": "unverified", "error": type(error).__name__}
        report["host_checks"][phase] = check
        if phase == "candidate":
            for key in ("compile_returncode", "run_returncode", "host_test_count"):
                if key in check:
                    report[key] = check[key]
        if check["status"] != "pass":
            report["error"] = check["error"]
            return finish(1 if check.get("error") == "host_equivalence_failed" else 2)

    print(f"PASS host_tests={EXPECTED_TESTS} seed={EXPECTED_SEED}")
    if any(sha256(directory / name) != digest for name, digest in hashes.items()):
        report["error"] = "source_changed_during_host_check"
        return finish(2)
    if target is not None:
        passed = hardware.run(directory, args.part, args.clock_ns, report, sha256)
        if any(sha256(directory / name) != digest for name, digest in hashes.items()):
            report["error"] = "source_changed_during_hardware_check"
            for stage, status in report["hardware_stages"].items():
                if status == "pass":
                    report["hardware_stages"][stage] = "unverified"
            report["timing_status"] = "unknown"
            return finish(2)
        if not passed:
            report["status"] = "unverified" if report["hardware_stages"]["csim"] in {"not_run", "unavailable"} else "fail"
            return finish(2)
    report["status"] = "pass"
    return finish(0)


if __name__ == "__main__":
    raise SystemExit(main())
