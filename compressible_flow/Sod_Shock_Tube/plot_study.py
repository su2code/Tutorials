"""Plots for the Sod scheme/limiter/mesh study (reads study/results.csv and the per-case restart files).

Figures:
  study_schemes.png   density near the contact and shock for ROE/HLLC/AUSM/SLAU2/JST (400 cells)
  study_limiters.png  same, for the limiters (ROE + MUSCL), plus velocity at the shock
  study_order.png     1st vs 2nd order ROE over the whole tube (400 cells)
  study_convergence.png  L1 density error vs cell size, with the observed order of accuracy
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from compare_exact import read_su2, exact, T_END

HERE = os.path.dirname(os.path.abspath(__file__))
res = pd.read_csv(os.path.join(HERE, "study", "results.csv"))
xe = np.linspace(0, 1, 4001)
rho_e, u_e, p_e, _ = exact(xe, T_END)


def load(case):
    nx = int(res.loc[res.case == case, "nx"].iloc[0])
    steps = 1000 * nx // 400
    return read_su2(os.path.join(HERE, "study", case, f"restart_flow_{steps:05d}.csv"))


def zoom_plot(cases, labels, fname, title):
    """Density zoomed on the contact (left) and the shock (right), plus velocity at the shock."""
    fig, ax = plt.subplots(1, 4, figsize=(18, 4.2))
    windows = [(0.44, 0.60, "density at the rarefaction tail"), (0.62, 0.74, "density at the contact"),
               (0.80, 0.90, "density at the shock")]
    for a, (x0, x1, t) in zip(ax[:3], windows):
        m = (xe > x0) & (xe < x1)
        a.plot(xe[m], rho_e[m], "k-", lw=1.5, label="exact")
        a.set_title(t)
        a.set_xlabel("x [m]")
        a.set_ylabel("density [kg/m$^3$]")
    m = (xe > 0.80) & (xe < 0.90)
    ax[3].plot(xe[m], u_e[m], "k-", lw=1.5, label="exact")
    ax[3].set_title("velocity at the shock")
    ax[3].set_xlabel("x [m]")
    ax[3].set_ylabel("velocity [m/s]")
    for case, lab in zip(cases, labels):
        x, rho, u, p = load(case)
        L1 = res.loc[res.case == case, "L1_density"].iloc[0]
        for a, (x0, x1, _) in zip(ax[:3], windows):
            m = (x > x0) & (x < x1)
            a.plot(x[m], rho[m], ".-", ms=4, lw=0.8, label=f"{lab} (L1 = {L1:.2e})")
        m = (x > 0.80) & (x < 0.90)
        ax[3].plot(x[m], u[m], ".-", ms=4, lw=0.8, label=lab)
    for a in ax:
        a.grid(alpha=0.3)
    ax[1].legend(fontsize=8)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, fname), dpi=150)
    print("saved", fname)


zoom_plot(["roe", "hllc", "ausm", "slau2", "jst"],
          ["ROE", "HLLC", "AUSM", "SLAU2", "JST (central)"],
          "study_schemes.png", "Convective schemes, 400 cells (upwind: MUSCL + Venkatakrishnan-Wang)")
zoom_plot(["lim_none", "lim_vanalb", "lim_venkat", "lim_barth", "lim_wang"],
          ["no limiter", "van Albada", "Venkatakrishnan", "Barth-Jespersen", "Venkatakrishnan-Wang"],
          "study_limiters.png", "Slope limiters, ROE + MUSCL, 400 cells")

# Limiter threshold: HLLC with plain Venkatakrishnan (fixed eps) vs Venkatakrishnan-Wang (range-scaled eps)
fig, ax = plt.subplots(figsize=(8, 4.5))
m = (xe > 0.44) & (xe < 0.62)
ax.plot(xe[m], rho_e[m], "k-", lw=1.5, label="exact")
for case, lab in [("hllc_venkat", "HLLC + Venkatakrishnan, 400 cells"),
                  ("hllc_venkat_800", "HLLC + Venkatakrishnan, 800 cells"),
                  ("hllc_wang", "HLLC + Venkatakrishnan-Wang, 400 cells")]:
    x, rho, u, p = load(case)
    m = (x > 0.44) & (x < 0.62)
    ax.plot(x[m], rho[m], ".-", ms=4, lw=0.8, label=lab)
ax.set_xlabel("x [m]")
ax.set_ylabel("density [kg/m$^3$]")
ax.grid(alpha=0.3)
ax.legend(fontsize=8)
ax.set_title("Behind the rarefaction tail: effect of the limiter threshold")
fig.tight_layout()
fig.savefig(os.path.join(HERE, "study_threshold.png"), dpi=150)
print("saved study_threshold.png")

# 1st vs 2nd order over the whole tube
fig, ax = plt.subplots(figsize=(8, 4.5))
ax.plot(xe, rho_e, "k-", lw=1.5, label="exact")
for case, lab in [("roe_1st", "ROE 1st order"), ("roe_2nd", "ROE 2nd order (MUSCL + Venkatakrishnan-Wang)")]:
    x, rho, u, p = load(case)
    ax.plot(x, rho, "o", ms=2.5, mfc="none", label=lab)
ax.set_xlabel("x [m]")
ax.set_ylabel("density [kg/m$^3$]")
ax.grid(alpha=0.3)
ax.legend()
ax.set_title("1st vs 2nd order, 400 cells")
fig.tight_layout()
fig.savefig(os.path.join(HERE, "study_order.png"), dpi=150)
print("saved study_order.png")

# Mesh convergence
fig, ax = plt.subplots(figsize=(6.5, 5))
for prefix, lab, mk in [("mesh_1st_", "ROE 1st order", "s"), ("mesh_2nd_", "ROE 2nd order (MUSCL)", "o")]:
    d = res[res.case.str.startswith(prefix)].sort_values("nx")
    h = 1.0 / d.nx.to_numpy()
    e = d.L1_density.to_numpy()
    order = np.polyfit(np.log(h), np.log(e), 1)[0]          # slope of log(error) vs log(h)
    local = np.log(e[:-1] / e[1:]) / np.log(2)              # order between successive meshes
    print(f"{lab}: least-squares order = {order:.2f}, successive orders = {np.round(local, 2)}")
    ax.loglog(h, e, mk + "-", label=f"{lab}, observed order {order:.2f}")
href = np.array([1 / 1600, 1 / 100])
for p_, e0, ls in [(1, 4e-4, "--"), (0.5, 2e-3, ":")]:       # reference lines e = e0 * (h/h0)^p
    ax.loglog(href, e0 * (href / href[0]) ** p_, "k" + ls, lw=0.8, label=f"reference slope {p_}")
ax.set_xlabel("cell size h [m]")
ax.set_ylabel("L1 density error [kg/m$^2$]")
ax.grid(alpha=0.3, which="both")
ax.legend(fontsize=8)
ax.set_title("Mesh convergence (100 to 1600 cells)")
fig.tight_layout()
fig.savefig(os.path.join(HERE, "study_convergence.png"), dpi=150)
print("saved study_convergence.png")
