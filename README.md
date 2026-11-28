# Output-column reuse in a coherent GEMM accelerator: reproduction package

Kernels, simulator patches, experiment runners, validators, and the data files
behind the result tables and data plots.

## Contents

- `benchmarks/`: GEMM kernels (widths 1, 2, 4) and accelerator configurations
- `patches/`: finite request queue and passive graph observer
- `scripts/`: simulator setup, experiment runners, validators, tables, plots
- `paper/final_paper.pdf`, `final_paper.tex`: the project report and its source,
  with the tables and figures it loads (compile inside `paper/` with XeLaTeX)
- `paper/experiment_data.json`: selects the data used for tables and plots
- `results/`: only the summary files and run records those generators read

## Regenerate tables and plots (no simulator)

Requires Python 3 and Matplotlib. Run from the repository root:

    python3 scripts/build_paper_numbers.py
    python3 scripts/build_paper_tables.py
    python3 scripts/plot_ieee_paper.py

Output goes to `paper/` and `paper/figures/`. The full raw records are not
included, so `validate_paper_suite.py` applies to a new run, not to these files.

## Rerun the experiments

Requires Linux, Python 3, Git, Docker (or a compatible engine), and about
40 GB of disk. Upstream sources: gem5-Aladdin commit
`d4efbee56d71f9609eab85393eff58f5dbf7763c`, Aladdin commit
`448b8f41865003e20eee0bdbd7a73febb5c3abe3`.

1. Build the reference simulator (applies the finite-queue patch):

       IMAGE=xyzsam/gem5-aladdin@sha256:03b405408f17ceab194b08e03c986fcffd3ed10486d3443bd17eda87b33bee92
       mkdir -p .artifacts/source
       docker run --rm -v "$PWD/.artifacts/source:/worksrc" -v "$PWD:/project:ro" \
         "$IMAGE" bash /project/scripts/setup_inside.sh

2. Build the observer simulator in a separate copy:

       cp -a .artifacts/source .artifacts/diagnostic-source
       git -C .artifacts/diagnostic-source/src/aladdin apply "$PWD/patches/passive_graph_counters.patch"
       docker run --rm -v "$PWD/.artifacts/diagnostic-source:/worksrc" "$IMAGE" \
         bash -c 'cd /worksrc && scons build/X86/gem5.opt -j6 PROTOCOL=MESI_Two_Level_aladdin'

3. Run all 107 simulator executions, validate them, and regenerate:

       python3 scripts/run_paper_suite.py --cohort paper_new_run
       python3 scripts/validate_paper_suite.py results/paper_runs/paper_new_run
       python3 scripts/build_paper_numbers.py
       python3 scripts/build_paper_tables.py
       python3 scripts/plot_ieee_paper.py

Files written by the container may be owned by another user, depending on the
container engine.
