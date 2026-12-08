# FPGA-GEN: Target-Aware RTL Generation via HLS

This repository contains the **workflow and runnable example for the DAC 2027 submission** “FPGA-GEN: Target-Aware RTL Generation via HLS.” It is a deliberately limited release: the workflow documentation and standalone candidate screening harness are available now, while the full implementation is planned for release after acceptance.

The example pairs a small C reference with an HLS-C candidate produced by FPGA-GEN. It compiles both with a normal C++ compiler and checks them on deterministic directed and seeded-random inputs. By default the example runs on the host. With AMD tools installed, it can also screen the host-checked candidate against a selected FPGA part and clock.

## Run the example

Requirements: Python 3.9 or newer and a C++17 compiler available as `c++`, `g++`, or `clang++`.

From a clean clone:

```sh
git clone https://github.com/huluk98/FPGA-GEN.git
cd FPGA-GEN
python3 examples/vector_add/run.py
```

Expected output:

```text
PASS host_tests=70 seed=7
report=build/vector_add/report.json
```

The JSON report records the test count, compiler, and source hashes.

## Check a different candidate or target

```sh
python3 examples/vector_add/run.py --draft draft.cpp --candidate generated.cpp
python3 examples/vector_add/run.py --part xcu200-fsgd2104-2-e --clock-ns 5
```

The optional draft and the candidate each implement the public `vector_add` signature. Supply self-contained C++ translation units. The harness checks the draft first when supplied and stops before synthesis if either source fails the public tests.

The second command matches the U200 part and 5 ns period used by the December benchmark protocol. To retarget, supply the exact AMD part supported by your Vitis HLS installation and the required clock period together. For example, use `--part xck26-sfvc784-2LV-c --clock-ns 10` for a K26 target with a 10 ns constraint. This selects a device and clock for synthesis. Board deployment also requires the appropriate platform and implementation flow.

Target screening requires a compatible `vitis_hls` launcher and Vivado installation with support for the selected part. Put their executables on `PATH`, or set `VITIS_HLS` to the launcher. The harness runs C simulation, C synthesis, and Vivado synthesis after host verification, and records separate timing and device-fit verdicts. A missing tool or report cannot produce a hardware pass. Target reports are under `build/vector_add/targets/<part>/<clock>ns/`. The shell exit status describes screening completion. Use `timing_status` and `hardware_stages.device_fit` to enforce a clock or resource requirement. This flow records synthesis estimates. C/RTL co-simulation, routed timing, board validation, and held-out admission are beyond the example's endpoints.

## Release scope

| Available in this repository | Planned after acceptance |
| --- | --- |
| Updated workflow and verification contract | Full orchestration implementation |
| Standalone candidate and draft checks against the public vector-add reference | Model-candidate generation, automated repair and target-aware ranking |
| Optional target-specific vendor synthesis screen with source and report hashes | Held-out evaluation harnesses and approved paper-result artifacts |
| GitHub Actions host check | Full evaluation reproduction |

See [WORKFLOW.md](WORKFLOW.md) for the method contract and the exact public/private boundary.

## Submission note

This is an author-owned public repository and therefore can reveal author identity. It should not be linked from an anonymous manuscript while the [applicable DAC review policy](https://dac.com/2027/program/research-manuscript-submissions) requires anonymity. The manuscript itself is not stored or modified here.

No license file is included at this stage.
