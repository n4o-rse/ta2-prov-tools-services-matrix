#!/usr/bin/env python3
"""ta2-prov-tools-services-matrix — single entry point for the whole pipeline.

    python py/main.py                    # everything, in dependency order
    python py/main.py data               # one phase only
    python py/main.py --list             # show phases and their steps
    python py/main.py --dry-run          # print the plan, run nothing
    python py/main.py --strict           # warnings fail the build too
    python py/main.py --verbose          # show each step's own output

Phases run in the order below, because each consumes what the previous one
wrote, so a first run has to be a full run; afterwards any phase can be re-run
on its own.

    data      data/raw/*.xlsx  ->  dist/matrix-v2.csv + dist/matrix-v2.json
              + data/id_registry.csv + reports/
    rdf       dist/matrix-v2.csv  ->  dist/matrix-v2.ttl
              (DCAT catalogue, SKOS vocabulary, PROV lineage, SHACL gate)
    pronto    dist/matrix-v2.csv  ->  dist/pronto/
              (data.csv, definitions.csv/json, columns.json, migration README)
    xlsx      dist/matrix-v2.csv  ->  dist/xlsx/
              (the formatted workbook the printable PDF is exported from)

Still to come (see README): `docs` — the GitHub Pages site with the in-browser
SPARQL page and the filter view.

Every step is also runnable on its own, e.g. ``python py/build_data.py``; this
orchestrator is a convenience, not the only path.
"""

from __future__ import annotations

import argparse
import importlib
import io
import os
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import n4o_paths as paths  # noqa: E402

# Modules are imported lazily, so --list and --dry-run need no heavy imports.
Step = tuple[str, str, str, list[str], dict]

PHASES: dict[str, list[Step]] = {
    "data": [
        ("workbook", "build_data", "main", [], {}),
    ],
    "rdf": [
        ("graph", "build_rdf", "main", [], {}),
    ],
    "pronto": [
        ("export", "build_pronto", "main", [], {}),
    ],
    "xlsx": [
        ("workbook", "build_xlsx", "main", [], {}),
    ],
}

PHASE_HELP = {
    "data": "Excel -> validated CSV + JSON, identifiers, reports",
    "rdf": "CSV -> dist/matrix-v2.ttl (DCAT + SKOS + PROV, SHACL checked)",
    "pronto": "CSV -> dist/pronto/ (front-end export + migration notes)",
    "xlsx": "CSV -> dist/xlsx/ (formatted workbook, source for the PDF)",
}


def run_step(name: str, module: str, func: str, argv: list[str],
             kwargs: dict, verbose: bool) -> tuple[bool, float, str]:
    """Import a step and call it, capturing its output unless --verbose.

    Steps parse ``sys.argv`` themselves, so it is set for the duration of the
    call and restored afterwards. Returns (ok, seconds, captured output).
    """
    started = time.perf_counter()
    saved_argv = sys.argv
    buffer = io.StringIO()
    try:
        sys.argv = [f"{module}.py", *argv]
        entry = getattr(importlib.import_module(module), func)
        if verbose:
            code = entry(**kwargs)
        else:
            with redirect_stdout(buffer):
                code = entry(**kwargs)
        return code in (0, None), time.perf_counter() - started, buffer.getvalue()
    except SystemExit as exc:
        return exc.code in (0, None), time.perf_counter() - started, buffer.getvalue()
    except Exception as exc:                      # noqa: BLE001 — report and stop
        out = buffer.getvalue() + f"\n{type(exc).__name__}: {exc}\n"
        return False, time.perf_counter() - started, out
    finally:
        sys.argv = saved_argv


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build the matrix data, graph, exports and site.")
    parser.add_argument("phase", nargs="?", default="all",
                        choices=["all", *PHASES],
                        help="phase to run (default: all)")
    parser.add_argument("--list", action="store_true",
                        help="list the phases and their steps, then exit")
    parser.add_argument("--dry-run", action="store_true",
                        help="print what would run, without running it")
    parser.add_argument("--strict", action="store_true",
                        help="treat warnings as failures")
    parser.add_argument("--verbose", action="store_true",
                        help="show each step's own output as it runs")
    args = parser.parse_args()

    if args.list:
        print("Phases (in dependency order):\n")
        for phase, steps in PHASES.items():
            print(f"  {phase:<9} {PHASE_HELP[phase]}")
            for name, module, _, argv, _kw in steps:
                extra = " " + " ".join(argv) if argv else ""
                print(f"      - {name:<14} {module}.py{extra}")
        print("\n  python py/main.py [phase]   (default: all)")
        return 0

    selected = list(PHASES) if args.phase == "all" else [args.phase]
    plan = [(phase, step) for phase in selected for step in PHASES[phase]]

    print(f"Python : {sys.executable}")
    print(f"Repo   : {paths.ROOT}")
    print(f"Phases : {', '.join(selected)}\n")

    if args.dry_run:
        for phase, (name, module, _, argv, _kw) in plan:
            extra = " " + " ".join(argv) if argv else ""
            print(f"  would run  {phase}/{name:<14} {module}.py{extra}")
        print("\nDry run — nothing was written.")
        return 0

    paths.ensure_dirs()

    results: list[tuple[str, str, bool, float]] = []
    for index, (phase, (name, module, func, argv, kwargs)) in enumerate(plan, 1):
        print(f"[{index}/{len(plan)}] {phase}/{name}")
        step_argv = [*argv, "--strict"] if args.strict else list(argv)
        ok, seconds, output = run_step(name, module, func, step_argv,
                                       kwargs, args.verbose)
        results.append((phase, name, ok, seconds))
        if not ok:
            if output and not args.verbose:
                print(output.rstrip())
            print(f"  -> FAILED  ({seconds:.1f}s)\n")
            break                                 # later phases read this one
        print(f"  -> ok      ({seconds:.1f}s)")

    print("\nSummary")
    print("-------")
    for phase, name, ok, seconds in results:
        print(f"  {'ok' if ok else 'FAILED':<8} {seconds:6.1f}s  {phase}/{name}")

    completed = len(results) == len(plan) and all(ok for _, _, ok, _ in results)
    print("\nAll phases completed successfully." if completed
          else "\nStopped on error — see the failing step above.")
    return 0 if completed else 1


if __name__ == "__main__":
    sys.exit(main())
