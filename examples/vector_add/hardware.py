"""Optional Vitis HLS and Vivado synthesis checks for a host-checked candidate."""

from __future__ import annotations

import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET


RESOURCE_NAMES = ("LUT", "FF", "DSP", "BRAM", "URAM")
STAGES = {
    "csim": "csim_design",
    "csynth": "csynth_design",
    "vivado_synthesis": "export_design -rtl verilog -format ip_catalog -flow syn",
}


def write_script(path: Path, part: str, clock_ns: float) -> None:
    # Source names are fixed, and the caller validates the part and clock.
    setup = f"""open_project vector_add
set_top vector_add
add_files candidate.cpp
add_files -tb reference.cpp -cflags "-std=c++17"
add_files -tb testbench.cpp -cflags "-std=c++17"
open_solution solution -flow_target vivado
set_part {{{part}}}
create_clock -period {clock_ns!r} -name default
"""
    commands = []
    for stage, command in STAGES.items():
        commands.append(
            f'puts "FPGA_GEN_START {stage}"\n'
            f'if {{[catch {{{command}}} detail]}} {{ puts stderr $detail; exit 1 }}\n'
            f'puts "FPGA_GEN_DONE {stage}"\n'
        )
    path.write_text(setup + "".join(commands) + "exit 0\n", encoding="utf-8")


def xml_report(path: Path) -> ET.Element | None:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    return root if len(root) else None


def number(value: str | None) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def vivado_metrics(root: ET.Element, requested_clock: float) -> dict:
    target = number(root.findtext("TimingReport/CP_TARGET"))
    actual = number(root.findtext("TimingReport/CP_SYNTH"))
    flag = root.findtext("TimingReport/TIMING_MET", "").strip().upper()
    timing = "unknown"
    if target is not None and not math.isclose(target, requested_clock, rel_tol=1e-6, abs_tol=1e-9):
        timing = "conflicting_report"
    elif target is not None and actual is not None and actual > 0 and flag in {"TRUE", "FALSE"}:
        meets = actual <= target + 1e-9
        if meets == (flag == "TRUE"):
            timing = "met_post_synthesis" if meets else "missed_post_synthesis"
        else:
            timing = "conflicting_report"

    used = {name: number(root.findtext(f"AreaReport/Resources/{name}")) for name in RESOURCE_NAMES}
    available = {
        name: number(root.findtext(f"AreaReport/AvailableResources/{name}"))
        for name in RESOURCE_NAMES
    }
    fit = "unknown"
    if all(used[name] is not None and available[name] is not None for name in RESOURCE_NAMES):
        fit = "pass" if all(0 <= used[name] <= available[name] for name in RESOURCE_NAMES) else "fail"
    return {
        "reported_target_clock_ns": target,
        "estimated_clock_ns": actual,
        "timing_met_flag": flag or None,
        "timing_status": timing,
        "resources": used,
        "available_resources": available,
        "device_fit": fit,
    }


def run(directory: Path, part: str, clock_ns: float, report: dict, sha256) -> bool:
    stages = report["hardware_stages"]
    stages["vivado_synthesis"] = "not_run"
    report["timing_status"] = "unknown"
    tool = shutil.which(os.environ.get("VITIS_HLS") or "vitis_hls")
    if tool is None:
        stages["csim"] = "unavailable"
        report["hardware_error"] = "vitis_hls_not_found"
        return False

    script = directory / "run.tcl"
    write_script(script, part, clock_ns)
    log = directory / "vitis_hls.log"
    report["hardware_execution"] = {
        "tool": tool,
        "tool_sha256": sha256(Path(tool)),
        "script": str(script),
        "script_sha256": sha256(script),
        "log": str(log),
    }
    with log.open("w", encoding="utf-8") as output:
        try:
            result = subprocess.run(
                [tool, "-f", script.name], cwd=directory,
                stdout=output, stderr=subprocess.STDOUT, timeout=3600, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            report["hardware_error"] = type(error).__name__
            result = None
    if result is not None:
        report["hardware_execution"]["returncode"] = result.returncode

    text = log.read_text(encoding="utf-8", errors="replace")
    started = set(re.findall(r"(?m)^FPGA_GEN_START (\w+)\s*$", text))
    done = set(re.findall(r"(?m)^FPGA_GEN_DONE (\w+)\s*$", text))
    for stage in STAGES:
        if stage in started:
            stages[stage] = "pass" if stage in done else "fail"
    solution = directory / "vector_add" / "solution"
    if stages["csim"] == "pass":
        csim_log = solution / "csim" / "report" / "vector_add_csim.log"
        csim_text = csim_log.read_text(encoding="utf-8", errors="replace") if csim_log.is_file() else ""
        if not re.search(r"\bPASS host_tests=70 seed=7\b", text + "\n" + csim_text):
            stages["csim"] = "unverified"
    csynth = solution / "syn" / "report" / "csynth.xml"
    export_reports = list((solution / "impl").rglob("export_syn.xml"))
    receipts = (
        ("csynth", csynth),
        ("vivado_synthesis", export_reports[0] if len(export_reports) == 1 else None),
    )
    for stage, path in receipts:
        if stages[stage] != "pass":
            continue
        root = xml_report(path) if path is not None else None
        if root is None or (stage == "vivado_synthesis" and root.findtext("RunData/RUN_TYPE") != "synth"):
            stages[stage] = "unverified"
            continue
        report.setdefault("hardware_reports", {})[stage] = {"path": str(path), "sha256": sha256(path)}
        if stage == "vivado_synthesis":
            metrics = vivado_metrics(root, clock_ns)
            report["vivado_metrics"] = metrics
            report["timing_status"] = metrics["timing_status"]
            stages["device_fit"] = metrics["device_fit"]

    return result is not None and result.returncode == 0 and all(stages[s] == "pass" for s in STAGES)
