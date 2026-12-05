"""Run a set of Sod shock tube cases with different schemes, limiters and meshes, and collect the errors.

Each case gets its own folder study/<name>/ with its own mesh, initial condition and config. The config
is made from the base sod.cfg by replacing a few keys, so the only differences between runs are
the ones listed in CASES.

The time step is scaled with the cell size (dt ~ dx), so every mesh runs at the same CFL number
(about 0.175; fastest signal |u|+a = 693 m/s behind the shock) and reaches the same end time t_end = 6.3246e-4 s.

Usage:  python3 run_study.py [group ...]      groups: schemes, limiters, threshold, order, mesh   (default: all)
Output: study/results.csv  (group, case, nx, scheme, muscl, limiter, L1 density error, wall time, status)
"""
import csv
import os
import re
import subprocess
import sys
import time

import numpy as np

from compare_exact import read_su2, l1_density_error

HERE = os.path.dirname(os.path.abspath(__file__))
BASE_CFG = os.path.join(HERE, "sod.cfg")
DT_400 = 6.3246e-7           # time step of the 400-cell reference run (1000 steps to t_end)
STEPS_400 = 1000

# name: (group, nx, scheme, muscl, limiter)
CASES = {
    # 1. Schemes at 2nd order (MUSCL) with the same limiter (Venkatakrishnan-Wang); JST is a central scheme (no MUSCL/limiter)
    "roe":        ("schemes", 400, "ROE",        "YES", "VENKATAKRISHNAN_WANG"),
    "hllc":       ("schemes", 400, "HLLC",       "YES", "VENKATAKRISHNAN_WANG"),
    "ausm":       ("schemes", 400, "AUSM",       "YES", "VENKATAKRISHNAN_WANG"),
    "slau2":      ("schemes", 400, "SLAU2",      "YES", "VENKATAKRISHNAN_WANG"),
    "jst":        ("schemes", 400, "JST",        "NO",  "NONE"),
    # 2. Limiters, all with ROE + MUSCL
    "lim_none":   ("limiters", 400, "ROE", "YES", "NONE"),
    "lim_vanalb": ("limiters", 400, "ROE", "YES", "VAN_ALBADA_EDGE"),
    "lim_venkat": ("limiters", 400, "ROE", "YES", "VENKATAKRISHNAN"),
    "lim_barth":  ("limiters", 400, "ROE", "YES", "BARTH_JESPERSEN"),
    "lim_wang":   ("limiters", 400, "ROE", "YES", "VENKATAKRISHNAN_WANG"),
    # 2b. Limiter threshold in dimensional variables: HLLC with plain Venkatakrishnan vs Venkatakrishnan-Wang
    "hllc_venkat": ("threshold", 400, "HLLC", "YES", "VENKATAKRISHNAN"),
    "hllc_wang":   ("threshold", 400, "HLLC", "YES", "VENKATAKRISHNAN_WANG"),
    "hllc_venkat_800": ("threshold", 800, "HLLC", "YES", "VENKATAKRISHNAN"),
    # 3. Order of accuracy: 1st order (no reconstruction) vs 2nd order
    "roe_1st":    ("order", 400, "ROE", "NO",  "NONE"),
    "roe_2nd":    ("order", 400, "ROE", "YES", "VENKATAKRISHNAN_WANG"),
}
# 4. Mesh convergence, 1st and 2nd order ROE
for n in (100, 200, 400, 800, 1600):
    CASES[f"mesh_1st_{n}"] = ("mesh", n, "ROE", "NO", "NONE")
    CASES[f"mesh_2nd_{n}"] = ("mesh", n, "ROE", "YES", "VENKATAKRISHNAN_WANG")


def set_key(text, key, value):
    """Replace 'KEY= old' with 'KEY= value' (the key must already exist once in the base config)."""
    new, n = re.subn(rf"^{key}=.*$", f"{key}= {value}", text, flags=re.M)
    if n != 1:
        raise ValueError(f"{key} found {n} times in {BASE_CFG}, expected exactly once")
    return new


def run_case(name, group, nx, scheme, muscl, limiter):
    d = os.path.join(HERE, "study", name)
    os.makedirs(d, exist_ok=True)
    steps = STEPS_400 * nx // 400
    dt = DT_400 * 400 / nx

    subprocess.run([sys.executable, os.path.join(HERE, "make_mesh.py"), str(nx)], cwd=d, check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, os.path.join(HERE, "make_ic.py"), f"sod_{nx}.su2"], cwd=d, check=True,
                   stdout=subprocess.DEVNULL)

    cfg = open(BASE_CFG).read()
    for key, val in [("MESH_FILENAME", f"sod_{nx}.su2"),
                     ("TIME_STEP", f"{dt:.6e}"),
                     ("TIME_ITER", steps + 1),          # RESTART_ITER= 1, so steps+1 gives 'steps' steps
                     ("OUTPUT_WRT_FREQ", steps),
                     ("SCREEN_WRT_FREQ_TIME", steps),
                     ("OUTPUT_FILES", "RESTART_ASCII"),
                     ("CONV_NUM_METHOD_FLOW", scheme),
                     ("MUSCL_FLOW", muscl),
                     ("SLOPE_LIMITER_FLOW", limiter)]:
        cfg = set_key(cfg, key, val)
    with open(os.path.join(d, "sod.cfg"), "w") as f:
        f.write(cfg)

    t0 = time.time()
    with open(os.path.join(d, "log.txt"), "w") as log:
        rc = subprocess.run(["SU2_CFD", "sod.cfg"], cwd=d, stdout=log, stderr=subprocess.STDOUT).returncode
    wall = time.time() - t0

    result = os.path.join(d, f"restart_flow_{steps:05d}.csv")
    if rc != 0 or not os.path.exists(result):
        return float("nan"), wall, f"failed (exit {rc})"
    x, rho, u, p = read_su2(result)
    if not np.all(np.isfinite(rho)):
        return float("nan"), wall, "NaN in solution"
    return l1_density_error(x, rho), wall, "ok"


def main():
    groups = sys.argv[1:] or ["schemes", "limiters", "threshold", "order", "mesh"]
    out = os.path.join(HERE, "study", "results.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    rows = []
    for name, (group, nx, scheme, muscl, limiter) in CASES.items():
        if group not in groups:
            continue
        L1, wall, status = run_case(name, group, nx, scheme, muscl, limiter)
        print(f"{name:12s} {group:8s} nx={nx:5d} {scheme:6s} MUSCL={muscl:3s} {limiter:16s} "
              f"L1={L1:.4e}  {wall:6.1f}s  {status}", flush=True)
        rows.append([group, name, nx, scheme, muscl, limiter, L1, round(wall, 2), status])
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "case", "nx", "scheme", "muscl", "limiter", "L1_density", "wall_s", "status"])
        w.writerows(rows)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
