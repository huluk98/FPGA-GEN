# FPGA-GEN workflow

FPGA-GEN turns a task contract into an HLS-C candidate and verifies that the same candidate can proceed to FPGA synthesis. This repository documents the DAC 2027 method and publishes a standalone screening harness for the vector-add example.

## Establish the task and target

Pin the behavioral specification, original public header, top function, legal inputs, output and state effects, arithmetic rules, independent reference, and acceptance tests. Resolve ambiguities in dimensions, signedness, rounding and tolerances before generation. Assign a new contract version when the public task changes.

Choose the vendor toolchain, exact device part, and clock period. Include the target in generation and evaluation records. For candidate ranking or a matched workflow comparison, use the same target and tool versions for every candidate. To retarget, start a fresh evaluation with the new part and period. Reuse host evidence only when source, support files, tests, and host environment match. Collect fresh HLS and FPGA reports for the new target.

## Generate and check behavior

For natural-language tasks, generate a complete behavioral draft with the declared public interface. Check this draft against the independent evaluator before using it to guide HLS-C generation. A supplied reference implementation stays on the evaluator side. Model requests receive the public task and header, the target, and bounded development diagnostics where appropriate.

Generate synthesizable source while preserving the public top, headers, parameter types, arithmetic semantics, and state and output behavior. Compile and link against the frozen caller, check the generated source and support files, and require the independent functional check to pass before synthesis. The release example can take a draft and candidate as separate inputs and run both against the same public reference and testbench.

## Screen and select candidates

The DAC method also considers a deterministic baseline, **C0**, and up to three model alternatives. Screen each against the same requirements, using source and interface checks, host functional tests, HLS C simulation and HLS C synthesis. Keep missing reports, timeouts, and tool or environment failures visible as separate outcomes.

When C0 passes, its measurements define the reference. Otherwise the first passing candidate defines it. Rank candidates with usable measurements by

```text
J = (worst_cycles * clock_period / reference_delay)
    * mean(candidate_resource / reference_resource)
```

The resource mean uses known, nonzero reference values for LUT, FF, DSP, and BRAM where available. An exact tie favors a model candidate. Passing model candidates with unavailable cost precede C0. If screening yields no passing candidate, send C0 to repair. Perform selection once and keep this selection policy distinct from the December consistency-first benchmark protocol, which screened one model candidate per sample.

## Repair the stage that failed

Freeze the candidate and its support artifacts before evaluation. Keep the initial verdict. Feed the relevant stage's development diagnostic and the current source back to the generator. Require one complete replacement translation unit per repair. In the December benchmark protocol, one shared budget of three source repairs covers the draft, HLS-C, and synthesis stages. A repeated source hash ends an unchanged-source repair trajectory. Contract, reference, and tool infrastructure problems need separate diagnosis.

Recheck behavior after every source repair, including repairs motivated by synthesis. The caller, header, evaluator, expected results, and held-out vectors remain fixed. In the DAC selection path, if the selected model candidate exhausts repair, rebuild and independently validate C0 as the fallback. Keep fallback, first-candidate success, and repair recovery distinct in results.

## Verify and report the frozen output

Record the same source and support hashes at host evaluation and synthesis. Save the HLS and Vivado synthesis reports with the tools, target, and source identity. Report resource fit and the requested clock result separately from synthesis completion. A usable estimated clock can confirm a post-synthesis pass or miss. A report without usable timing leaves timing unknown. Claims about routed timing or board performance require separate evidence.

For full DAC admission, freeze the chosen candidate before final testing. Keep held-out vectors outside generation, screening, ranking, and repair. Require both held-out functional and C/RTL co-simulation evidence, device synthesis and fit, and equal nonempty RTL hashes linking functional and implementation evidence. Retain optional timing and implementation criteria as separate recorded gates when the task requires them.

To measure transfer across models, compare original and updated workflows within each model on identical public input, target, evaluator, and budget. Report first-candidate results and repair recovery separately. Rescore identical saved candidates to isolate a change in the evaluator.

## Public example

The [vector-add harness](examples/vector_add/run.py) runs 70 deterministic host checks with seed 7 and optionally runs Vitis HLS C simulation, C synthesis, and Vivado synthesis for an explicit FPGA target. It stages the same host-checked source for synthesis. The example uses public tests and reports its actual endpoints. Model calls, automated orchestration and ranking, held-out evaluation, RTL co-simulation, and placement and routing remain outside the public example. See the [README](README.md) for commands and release scope.
