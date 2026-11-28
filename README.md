# Output-Column Reuse in a Coherent GEMM Accelerator

Reproduction package, simulator patches, experiment runners, validators, and retained data for the study **"Output-Column Reuse in a Coherent GEMM Accelerator: Tile Width and Memory-System Effects"** ([`paper/final_paper.pdf`](paper/final_paper.pdf)).

---

## Overview

Reusing an operand inside an accelerator reduces the number of loads written in source code, but does not automatically reduce memory traffic or shorten the time the host CPU waits. This project evaluates **output-column reuse** for 32-bit integer matrix multiplication ($C_{ij} = \sum_k A_{ik} B_{kj}$) on a coherent, trace-driven **gem5-Aladdin** accelerator:

- **Baseline (`w = 1`)**: computes one output column at a time ($N^3$ source loads from $A$).
- **Tiled kernels (`w = 2`, `w = 4`)**: compute $w$ adjacent output columns together, sharing each loaded $A_{ik}$ across $w$ accumulators (reducing source-level $A$ loads to $N^3/w$, while keeping $B$ loads, multiplies, accumulates, and $C$ stores unchanged).

We investigate three questions:
1. How does output-column width affect **datapath, host-observed offload, and whole-program latency**, and at what **modeled area**?
2. Do fewer source-level $A$ loads translate into **fewer accepted cache requests**?
3. Does a tighter **cache-request issue limit** suppress the benefit of wider tiles?

---

## Architecture & Methodology

![Simulated system architecture](paper/figures/architecture.png)

### Fixed System Configuration

| Component | Configuration |
| --- | --- |
| Host CPU | x86 out-of-order (`DerivO3CPU`), 2 GHz, 8-wide, 192-entry ROB, 32-entry LQ/SQ |
| Host L1 / Shared L2 | 64 kB L1D, 32 kB L1I / 2 MB 8-way shared L2 |
| Coherence & Memory | Ruby two-level MESI (`MESI_Two_Level_aladdin`), 1 GB DDR3-1600 |
| Accelerator / System / Ruby Clock | 1 GHz |
| Accelerator Cache & TLB | 32 kB, 4-way, 64-byte lines; 64-entry TLB (100-cycle miss) |
| Request Queue & Issue Limit | 32 entries; default 4 requests/cycle (swept across 1, 2, 4) |

### Simulator Modifications

- **Finite request queue (`patches/bounded_queue_gemm_pilot.patch`)**: Upstream Aladdin's queue-full check only printed a warning and returned `false`, leaving capacity unenforced. The patch enforces the 32-entry limit and adds the missing allocation-failure retry path.
- **Passive graph & interface observer (`patches/passive_graph_counters.patch`)**: Built in a separate observer binary so no scheduling decision reads the counters. It tracks dependence-graph operations before/after optimization, attributes loads and stores to arrays $A$, $B$, and $C$, and counts queue allocations, coalesced hits, accepted/returned requests, and cycles blocked by a full queue or issue limit.

### Measurement & Verification Protocol

Each configuration point is evaluated across three builds:
- **`full`**: elementwise verification of $C$ against a CPU reference.
- **`program`**: whole-program timing with a checksum in place of elementwise checking.
- **`invocation`**: resets gem5 statistics immediately before accelerator invocation and dumps immediately after host return to isolate **offload time** (invocation through datapath completion to host return) alongside Aladdin's **datapath cycles**.

In total, the suite executes **107 deterministic simulator runs** covering:
- Size & width sweep: $N \in \{8, 16, 24, 32\}$, $w \in \{1, 2, 4\}$ (60 runs)
- Issue-limit sweep: $N = 24$, $w \in \{1, 4\}$, limits $1, 2, 4$ req/cycle (20 runs)
- Passive observer vs. reference: $N = 24$, $w \in \{1, 2, 4\}$ (12 runs)
- Repeated calls & trace-mismatch checks: $N = 24$, 3 calls per run, matched/unchanged/independent inputs (15 runs)

---

## Core Results & Analysis

### 1. Width, Latency, and Whole-Program Impact

| $N$ | $w$ | Datapath (ns) | Offload (ns) | CPU Speedup (×) | FU Area (mm²) | Memory Area (mm²) | Total Area (mm²) |
| --: | --: | --: | --: | --: | --: | --: | --: |
| 24 | 1 | 1,452 | 2,703 | 1.163 | 0.598 | 0.803 | 1.401 |
| 24 | 2 | 1,257 | 2,508 | 1.163 | 0.598 | 0.803 | 1.401 |
| 24 | 4 | 1,133 | 2,384 | 1.171 | 0.594 | 0.803 | 1.397 |
| 32 | 1 | 2,827 | 4,306 | 1.499 | 0.444 | 0.803 | 1.247 |
| 32 | 2 | 2,268 | 3,508 | 1.491 | 0.793 | 0.803 | 1.596 |
| 32 | 4 | 1,984 | 3,224 | 1.509 | 0.789 | 0.803 | 1.592 |

![Width vs latency at N=24 and N=32](paper/figures/width_latency.png)

- **Diminishing returns and fixed offload overhead**: Moving from `w = 1` to `w = 4` cuts datapath latency by **22.0%** at $N=24$ and **29.8%** at $N=32$, but host-observed offload latency falls by **11.8%** and **25.1%**. At $N=24$, a fixed **1,251 ns** overhead outside the datapath (757 ns completion residual + 494 ns host return) dilutes the datapath gain.
- **Whole-program impact is small**: Because a single offload is ~2.4–2.7 µs inside a ~61 µs program at $N=24$, widening from `w = 1` to `w = 4` changes whole-program runtime by **<0.5%** at every size (`0.000%` at $N=8$, `0.259%` at $N=16$, `0.429%` at $N=24$, `0.409%` at $N=32$).
- **CPU crossover**: Compared against the same kernel running on the out-of-order CPU, the accelerator is slower at $N=8$ (`0.875×`) and $N=16$ (`0.953×`) and faster at $N=24$ (`1.171×`) and $N=32$ (`1.509×`), placing the crossover between $N=16$ and $N=24$.

![Whole-program CPU speedup across matrix sizes](paper/figures/cpu_speedup_size.png)

---

### 2. Modeled Area & Resource Allocation

![Offload latency vs total modeled area](paper/figures/latency_area.png)

- **Area tracks scheduler-allocated multipliers**: Memory area is identical (`0.803 mm²`) across all six $N=24, 32$ points, so total area follows functional-unit area and multiplier count.
- **Size-dependent tradeoff**:
  - At **$N=24$**, Aladdin allocates **72 multipliers** for all three widths; total area varies by **<0.4%** (`1.397–1.401 mm²`), so `w = 4` delivers the lowest latency at essentially no area penalty.
  - At **$N=32$**, `w = 1` receives **47 multipliers** (`1.247 mm²`), while `w = 2` and `w = 4` both receive **96 multipliers** (`1.596` and `1.592 mm²`). Compared to `w = 1`, `w = 4` reduces offload time by **25.1%** at **+27.7%** total area, leaving `w = 2` Pareto-dominated by `w = 4`.

---

### 3. Graph Reuse vs. Accepted Cache Traffic

At $N=24$ (issue limit 4), the passive observer tracks operations from source code through graph optimization to the cache interface:

| $w$ | Source $A$ Loads | Optimized $A$ / $B$ Loads | Accepted $A$ / $B$ Loads | Accepted $C$ Stores | Queue-Full Blocked Cycles | Issue-Limit Blocked Cycles | Mean Access / Queue (ns) |
| --: | --: | --: | --: | --: | --: | --: | --: |
| 1 | 13,824 | 13,824 / 13,824 | 36 / 36 | 576 | 1,131 | 58 | 27.5 / 30.1 |
| 2 | 6,912 | 6,912 / 13,824 | 36 / 36 | 576 | 968 | 23 | 22.4 / 25.6 |
| 4 | 3,456 | 3,456 / 13,824 | 36 / 36 | 576 | 852 | 13 | 19.9 / 21.8 |

- **Reuse survives optimization, not to the cache**: Connected $A$ loads fall by 4× (`13,824 → 3,456`) while products and accumulates stay fixed at `13,824`. However, accepted cache requests stay identical across widths (**36** $A$ loads, **36** $B$ loads, **576** $C$ stores, **108** demand misses) because each $24 \times 24$ matrix spans 36 64-byte cache lines and the request queue already merges redundant loads to the same line.
- **Why wider tiles are still faster**: Connected graph nodes fall from `170,042` to `95,738` (index additions drop from `42,648` to `10,680`), queue-full blocked cycles drop from `1,131` to `852`, issue-limit blocked cycles drop from `58` to `13`, and mean cache access/queue latencies decrease.

---

### 4. Cache-Request Issue-Limit Sensitivity

![Issue-limit sensitivity at N=24](paper/figures/bandwidth_sensitivity.png)

Holding traces, cache capacity, and queue size fixed at $N=24$, sweeping the cache-request issue limit across **1, 2, and 4 requests/cycle** shows that `w = 4`'s offload latency reduction over `w = 1` grows from **4.59%** (limit 1) to **7.13%** (limit 2) and **11.80%** (limit 4). A 1-request/cycle interface removes more than half of the width benefit—consistent with the hypothesis that a tight memory interface suppresses the concurrency exposed by wider tiles. At limit 1, `w = 4` actually experiences higher mean queue latency than `w = 1` (`40.1` vs. `37.1 ns`), reversing at limit 4 (`21.8` vs. `30.1 ns`).

---

### 5. Repeated Calls, Replay Limits, and Scope

- **Warm-call behavior**: In three-call $N=24$ diagnostics, calls 1 and 2 are much shorter than call 0 in timed runs (~`607–838 ns` offload vs. `2,362–3,093 ns`), and the first-call width ordering largely disappears on later timed calls. First-call speedups should not be extrapolated to steady-state repeated use.
- **Trace-replay correctness limit**: When runtime inputs match the mutation recorded at trace time, all per-call elementwise checks pass. When runtime inputs deviate from the traced mutation pattern, runs complete without error but silently produce **20, 24, and 19 wrong elements** on the three calls at every width.
- **Scope**: Results apply to small deterministic integer GEMM workloads ($N \le 32$, fitting in the 32 kB accelerator cache) in a pre-RTL, trace-driven model; they do not price extra cache ports or generalize to out-of-cache matrices or arbitrary runtime inputs.

---

## Repository Contents

- `benchmarks/`: GEMM kernels (`gemm_acp_pilot` for $w=1$, `gemm_tiled2` for $w=2$, `gemm_tiled4` for $w=4$) and accelerator configurations
- `patches/`: finite request queue (`bounded_queue_gemm_pilot.patch`) and passive graph/interface observer (`passive_graph_counters.patch`)
- `scripts/`: simulator setup, experiment runners, validators, table builders, and plot generators
- `paper/final_paper.pdf`, `paper/final_paper.tex`: full IEEE-format project report and LaTeX source (compile inside `paper/` with XeLaTeX), plus `paper/figures/` (PDF and PNG)
- `paper/experiment_data.json`: manifest selecting the retained data used for tables and plots
- `results/`: retained summary files and run records consumed by the table and plot generators

---

## Regenerate Tables and Plots (No Simulator)

Requires Python 3 and Matplotlib. Run from the repository root:

```bash
python3 scripts/build_paper_numbers.py
python3 scripts/build_paper_tables.py
python3 scripts/plot_ieee_paper.py
```

Outputs are written to `paper/` and `paper/figures/`. Because full raw simulation artifacts are not bundled, `validate_paper_suite.py` applies to a newly executed suite rather than to the retained subset.

---

## Rerun the Experiments

Requires Linux, Python 3, Git, Docker (or a compatible container engine), and about **40 GB** of free disk space. Pinned upstream sources: `gem5-Aladdin` commit `d4efbee56d71f9609eab85393eff58f5dbf7763c`, `Aladdin` commit `448b8f41865003e20eee0bdbd7a73febb5c3abe3`.

1. **Build the reference simulator** (applies the finite-queue patch):

   ```bash
   IMAGE=xyzsam/gem5-aladdin@sha256:03b405408f17ceab194b08e03c986fcffd3ed10486d3443bd17eda87b33bee92
   mkdir -p .artifacts/source
   docker run --rm -v "$PWD/.artifacts/source:/worksrc" -v "$PWD:/project:ro" \
     "$IMAGE" bash /project/scripts/setup_inside.sh
   ```

2. **Build the passive-observer simulator** in a separate copy:

   ```bash
   cp -a .artifacts/source .artifacts/diagnostic-source
   git -C .artifacts/diagnostic-source/src/aladdin apply "$PWD/patches/passive_graph_counters.patch"
   docker run --rm -v "$PWD/.artifacts/diagnostic-source:/worksrc" "$IMAGE" \
     bash -c 'cd /worksrc && scons build/X86/gem5.opt -j6 PROTOCOL=MESI_Two_Level_aladdin'
   ```

3. **Run all 107 simulator executions, validate, and regenerate tables/figures**:

   ```bash
   python3 scripts/run_paper_suite.py --cohort paper_new_run
   python3 scripts/validate_paper_suite.py results/paper_runs/paper_new_run
   python3 scripts/build_paper_numbers.py
   python3 scripts/build_paper_tables.py
   python3 scripts/plot_ieee_paper.py
   ```

Files written by the container may be owned by another user depending on your container engine.
