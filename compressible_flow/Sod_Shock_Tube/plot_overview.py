"""Overview figures for the Sod shock tube tutorial: problem setup, mesh, and solution contours.

Figures:
  sod_setup.png    sketch of the tube: initial states, diaphragm and boundary markers
  sod_mesh.png     the 400 x 1 cell strip, with a close-up of the cells around the diaphragm
  sod_contour.png  density field on the strip at t_end, and the density in the x-t plane
                   with the exact paths of the rarefaction head/tail, contact and shock

The x-t plot needs the solution at many time steps. The script makes a copy of sod.cfg in the
folder xt/ that writes an ASCII restart file every 10 steps, and runs SU2_CFD there (a few seconds).

Usage:  python3 plot_overview.py [mesh]        (default mesh: sod_400.su2)
"""
import os
import re
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.collections import PolyCollection

from compare_exact import read_su2, exact, T_END, X0, rhoL, rhoR, pL, pR, G

HERE = os.path.dirname(os.path.abspath(__file__))
XT_FREQ = 10        # time steps between the solutions in the x-t plot


def read_mesh(fname):
    """Read the points, quadrilaterals and boundary markers of an SU2 mesh."""
    with open(fname) as f:
        lines = [l.strip() for l in f if l.strip() and not l.startswith("%")]
    i = 0
    quads, pts, markers = [], [], {}
    while i < len(lines):
        key, _, val = lines[i].partition("=")
        if key == "NELEM":
            n = int(val)
            quads = [list(map(int, l.split()[1:5])) for l in lines[i + 1:i + 1 + n]]
            i += n
        elif key == "NPOIN":
            n = int(val.split()[0])
            pts = [list(map(float, l.split()[:2])) for l in lines[i + 1:i + 1 + n]]
            i += n
        elif key == "MARKER_TAG":
            tag = val.strip()
            n = int(lines[i + 1].partition("=")[2])
            markers[tag] = [list(map(int, l.split()[1:])) for l in lines[i + 2:i + 2 + n]]
            i += n + 1
        i += 1
    return np.array(pts), np.array(quads), markers


def wave_speeds():
    """Speeds of the rarefaction head and tail, the contact and the shock (m/s)."""
    _, _, _, (ps, us, rhosL, _, S) = exact(np.array([X0]), T_END)
    aL = np.sqrt(G * pL / rhoL)
    asL = np.sqrt(G * ps / rhosL)
    return {"rarefaction head": -aL, "rarefaction tail": us - asL, "contact": us, "shock": S}


def plot_setup():
    fig, ax = plt.subplots(figsize=(10, 3.2))
    ax.add_patch(Rectangle((0, 0), X0, 1, fc="#9ecae1", ec="none"))
    ax.add_patch(Rectangle((X0, 0), 1 - X0, 1, fc="#deebf7", ec="none"))
    ax.add_patch(Rectangle((0, 0), 1, 1, fc="none", ec="k", lw=2))
    ax.plot([X0, X0], [-0.08, 1.3], "k--", lw=1.5)
    ax.text(X0, 1.32, "diaphragm, x = 0.5 m (removed at t = 0)", ha="center", va="bottom")
    TL, TR = pL / (rhoL * 287.0), pR / (rhoR * 287.0)
    ax.text(0.25, 0.5, f"left (high pressure)\n$\\rho$ = {rhoL:g} kg/m$^3$\np = {pL:,.0f} Pa\nu = 0\n"
            f"T = {TL:.3f} K", ha="center", va="center")
    ax.text(0.75, 0.5, f"right (low pressure)\n$\\rho$ = {rhoR:g} kg/m$^3$\np = {pR:,.0f} Pa\nu = 0\n"
            f"T = {TR:.3f} K", ha="center", va="center")
    # boundary markers
    ax.text(-0.015, 0.5, "left\n(MARKER_EULER)", ha="right", va="center", color="tab:red")
    ax.text(1.015, 0.5, "right\n(MARKER_EULER)", ha="left", va="center", color="tab:red")
    ax.text(0.15, -0.04, "lower (MARKER_SYM)", ha="center", va="top", color="tab:green")
    ax.text(0.15, 1.04, "upper (MARKER_SYM)", ha="center", va="bottom", color="tab:green")
    ax.annotate("", xy=(0, -0.38), xytext=(1, -0.38), arrowprops=dict(arrowstyle="<->"))
    ax.text(0.5, -0.42, "L = 1 m", ha="center", va="top")
    ax.set_xlim(-0.2, 1.2)
    ax.set_ylim(-0.55, 1.5)
    ax.set_aspect(0.35)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig("sod_setup.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("saved sod_setup.png")


def plot_mesh(pts, quads, markers):
    colors = {"left": "tab:red", "right": "tab:red", "lower": "tab:green", "upper": "tab:green"}
    fig, ax = plt.subplots(2, 1, figsize=(10, 5.2), gridspec_kw=dict(height_ratios=[1, 3]))
    nx = len(quads)
    h = pts[:, 1].max()

    # whole strip: the y direction is stretched, otherwise the strip is a line
    stretch = 0.04 / h
    a = ax[0]
    a.add_collection(PolyCollection(np.c_[pts[quads, 0][..., None], stretch * pts[quads, 1][..., None]],
                                    fc="#f0f0f0", ec="0.4", lw=0.2))
    for tag, edges in markers.items():
        for e in edges:
            a.plot(pts[e, 0], stretch * pts[e, 1], color=colors.get(tag, "k"), lw=1.5)
    a.set_xlim(-0.01, 1.01)
    a.set_ylim(-0.02, 0.06)
    a.set_yticks([])
    a.set_xlabel("x [m]")
    a.set_title(f"whole mesh: {nx} x 1 cells (y stretched {stretch:.0f} times)")
    a.axvspan(X0 - 8 * h, X0 + 8 * h, color="tab:orange", alpha=0.4)

    # close-up around the diaphragm, true aspect ratio
    a = ax[1]
    sel = [q for q in quads if abs(pts[q, 0].mean() - X0) < 8 * h]
    a.add_collection(PolyCollection(pts[sel], fc="#f0f0f0", ec="0.2", lw=0.8))
    ids = np.unique(np.array(sel))
    a.plot(pts[ids, 0], pts[ids, 1], "o", ms=4, color="tab:blue", label="mesh points (solution is stored here)")
    for tag in ("lower", "upper"):
        for e in markers[tag]:
            if abs(pts[e, 0].mean() - X0) < 8 * h:
                a.plot(pts[e, 0], pts[e, 1], color=colors[tag], lw=2.5)
    a.axvline(X0, color="k", ls="--", lw=1)
    a.text(X0 + 0.2 * h, 1.35 * h, "diaphragm, x = 0.5 m", ha="left")
    a.text(X0 - 7.9 * h, -0.25 * h, "lower (symmetry)", color="tab:green", va="top")
    a.text(X0 - 7.9 * h, 1.25 * h, "upper (symmetry)", color="tab:green", va="bottom")
    a.set_xlim(X0 - 8 * h, X0 + 8 * h)
    a.set_ylim(-0.8 * h, 1.8 * h)
    a.set_aspect("equal")
    a.set_xlabel("x [m]")
    a.set_ylabel("y [m]")
    a.set_title(f"close-up around the diaphragm: square cells, $\\Delta x = \\Delta y$ = {h * 1e3:g} mm")
    a.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig("sod_mesh.png", dpi=150)
    plt.close(fig)
    print("saved sod_mesh.png")


def run_xt(mesh):
    """Run the tutorial case in xt/, writing an ASCII restart file every XT_FREQ steps."""
    d = os.path.join(HERE, "xt")
    os.makedirs(d, exist_ok=True)
    for f in (mesh, "solution_flow_00000.csv"):
        shutil.copy(os.path.join(HERE, f), d)
    cfg = open(os.path.join(HERE, "sod.cfg")).read()
    for key, val in [("MESH_FILENAME", os.path.basename(mesh)), ("OUTPUT_WRT_FREQ", XT_FREQ),
                     ("OUTPUT_FILES", "RESTART_ASCII")]:
        cfg, n = re.subn(rf"^{key}=.*$", f"{key}= {val}", cfg, flags=re.M)
        assert n == 1, key
    with open(os.path.join(d, "sod.cfg"), "w") as f:
        f.write(cfg)
    with open(os.path.join(d, "log.txt"), "w") as log:
        subprocess.run(["SU2_CFD", "sod.cfg"], cwd=d, stdout=log, stderr=subprocess.STDOUT, check=True)
    return d


def plot_contour(pts, quads, xt_dir):
    dt = float(re.search(r"^TIME_STEP=\s*(\S+)", open(os.path.join(HERE, "sod.cfg")).read(), re.M).group(1))
    steps = round(T_END / dt)
    files = [(0, os.path.join(xt_dir, "solution_flow_00000.csv"))]
    files += [(n, os.path.join(xt_dir, f"restart_flow_{n:05d}.csv")) for n in range(XT_FREQ, steps + 1, XT_FREQ)]
    files = [(n, f) for n, f in files if os.path.exists(f)]
    t = np.array([n * dt for n, _ in files])
    x = read_su2(files[0][1])[0]
    rho = np.array([read_su2(f)[1] for _, f in files])

    fig, ax = plt.subplots(2, 1, figsize=(10, 7.5), gridspec_kw=dict(height_ratios=[1, 3.2]), layout="constrained")

    # (a) density field on the strip at t_end, interpolated between the point values
    df = pd.read_csv(files[-1][1])
    df.columns = [c.strip().strip('"') for c in df.columns]
    h = pts[:, 1].max()
    stretch = 0.04 / h
    a = ax[0]
    cf = a.tripcolor(df["x"], stretch * df["y"], df["Density"], shading="gouraud", cmap="viridis",
                     vmin=rhoR, vmax=rhoL)
    a.set_xlim(0, 1)
    a.set_ylim(0, 0.04)
    a.set_yticks([])
    a.set_xlabel("x [m]")
    a.set_title(f"density at t = {t[-1]:.4e} s (y stretched {stretch:.0f} times)")

    # (b) x-t diagram
    a = ax[1]
    a.pcolormesh(x, t * 1e3, rho, shading="gouraud", cmap="viridis", vmin=rhoR, vmax=rhoL, rasterized=True)
    tt = np.linspace(0, t[-1], 2)
    styles = {"rarefaction head": ":", "rarefaction tail": ":", "contact": "--", "shock": "-"}
    for name, s in wave_speeds().items():
        a.plot(X0 + s * tt, tt * 1e3, color="w", ls=styles[name], lw=1.3)
    tl = 1.03 * t[-1] * 1e3
    for name, s in wave_speeds().items():
        a.text(X0 + s * t[-1], tl, name.replace("rarefaction ", "rarefaction\n"), ha="center", va="bottom",
               fontsize=8)
    a.set_xlim(0, 1)
    a.set_xlabel("x [m]")
    a.set_ylabel("t [ms]")
    a.set_ylim(0, t[-1] * 1e3)
    a.set_title("density in the x-t plane (SU2); white lines: exact wave paths", pad=28)
    fig.colorbar(cf, ax=ax, label="density [kg/m$^3$]", ticks=np.linspace(0.125, 1, 8), extend="both")
    fig.savefig("sod_contour.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("saved sod_contour.png")


def main():
    mesh = sys.argv[1] if len(sys.argv) > 1 else "sod_400.su2"
    pts, quads, markers = read_mesh(os.path.join(HERE, mesh))
    plot_setup()
    plot_mesh(pts, quads, markers)
    plot_contour(pts, quads, run_xt(mesh))


if __name__ == "__main__":
    main()
