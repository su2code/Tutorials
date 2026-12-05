"""Compare an SU2 Sod shock tube result with the exact Riemann solution.

Exact solver: the standard iterative method for the star-region pressure p*
(Toro, "Riemann Solvers and Numerical Methods for Fluid Dynamics", ch. 4).

Usage: python3 compare_exact.py restart_flow_01000.csv [label]
Output: sod_compare.png, plus the L1 density error printed to the screen.
"""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

G = 1.4
X0 = 0.5
T_END = 6.3246e-4
rhoL, uL, pL = 1.0, 0.0, 1.0e5
rhoR, uR, pR = 0.125, 0.0, 1.0e4


def f_side(p, rho, pk):
    """Velocity jump across a left/right wave as a function of star pressure p (Toro eq. 4.6/4.7)."""
    a = np.sqrt(G * pk / rho)
    if p > pk:                                   # shock
        A, B = 2.0 / ((G + 1) * rho), (G - 1) / (G + 1) * pk
        return (p - pk) * np.sqrt(A / (p + B))
    return 2 * a / (G - 1) * ((p / pk) ** ((G - 1) / (2 * G)) - 1)   # rarefaction


def star_pressure():
    """Solve f_L(p) + f_R(p) + (uR - uL) = 0 for p* by bisection (robust, no derivatives)."""
    lo, hi = 1e-6 * min(pL, pR), 10 * max(pL, pR)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if f_side(mid, rhoL, pL) + f_side(mid, rhoR, pR) + (uR - uL) > 0:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def exact(x, t):
    """Exact (rho, u, p) at positions x and time t for Sod's problem (left rarefaction, right shock)."""
    ps = star_pressure()
    us = 0.5 * (uL + uR) + 0.5 * (f_side(ps, rhoR, pR) - f_side(ps, rhoL, pL))
    aL = np.sqrt(G * pL / rhoL)
    rhosL = rhoL * (ps / pL) ** (1 / G)                         # isentropic through the rarefaction
    asL = np.sqrt(G * ps / rhosL)
    rhosR = rhoR * ((ps / pR + (G - 1) / (G + 1)) / ((G - 1) / (G + 1) * ps / pR + 1))  # shock jump
    S_shock = uR + np.sqrt(G * pR / rhoR) * np.sqrt((G + 1) / (2 * G) * ps / pR + (G - 1) / (2 * G))
    s = (x - X0) / t                                            # similarity variable x/t
    rho, u, p = np.empty_like(x), np.empty_like(x), np.empty_like(x)
    for i, si in enumerate(s):
        if si < uL - aL:                       # undisturbed left state
            rho[i], u[i], p[i] = rhoL, uL, pL
        elif si < us - asL:                    # inside the rarefaction fan
            u[i] = 2 / (G + 1) * (aL + (G - 1) / 2 * uL + si)
            a = 2 / (G + 1) * (aL + (G - 1) / 2 * (uL - si))
            rho[i] = rhoL * (a / aL) ** (2 / (G - 1))
            p[i] = pL * (a / aL) ** (2 * G / (G - 1))
        elif si < us:                          # left star state (between fan tail and contact)
            rho[i], u[i], p[i] = rhosL, us, ps
        elif si < S_shock:                     # right star state (between contact and shock)
            rho[i], u[i], p[i] = rhosR, us, ps
        else:                                  # undisturbed right state
            rho[i], u[i], p[i] = rhoR, uR, pR
    return rho, u, p, (ps, us, rhosL, rhosR, S_shock)


def read_su2(fname):
    """Read an SU2 ASCII restart file -> x, rho, u, p along the bottom row of points (the flow is 1-D)."""
    df = pd.read_csv(fname)
    df.columns = [c.strip().strip('"') for c in df.columns]
    df = df[df["y"] < 1e-12].sort_values("x")
    x = df["x"].to_numpy()
    rho = df["Density"].to_numpy()
    u = df["Momentum_x"].to_numpy() / rho
    p = (G - 1) * (df["Energy"].to_numpy() - 0.5 * rho * u**2)
    return x, rho, u, p


def l1_density_error(x, rho):
    """L1 norm of the density error, sum |rho - rho_exact| * dx (uniform mesh)."""
    rho_x, _, _, _ = exact(x, T_END)
    return np.sum(np.abs(rho - rho_x)) * (x[1] - x[0])


def main():
    fname = sys.argv[1] if len(sys.argv) > 1 else "restart_flow_01000.csv"
    label = sys.argv[2] if len(sys.argv) > 2 else "SU2"
    x, rho, u, p = read_su2(fname)

    xe = np.linspace(0, 1, 2001)
    rho_e, u_e, p_e, star = exact(xe, T_END)
    print(f"p* = {star[0]:.1f} Pa, u* = {star[1]:.2f} m/s, shock speed = {star[4]:.2f} m/s")
    print(f"N = {len(x)-1} cells, L1(density error) = {l1_density_error(x, rho):.4e} kg/m^2")

    fig, ax = plt.subplots(2, 2, figsize=(10, 7), sharex=True)
    for a, ye, yn, name in [(ax[0, 0], rho_e, rho, "density [kg/m$^3$]"),
                            (ax[0, 1], u_e, u, "velocity [m/s]"),
                            (ax[1, 0], p_e / 1e3, p / 1e3, "pressure [kPa]"),
                            (ax[1, 1], p_e / ((G - 1) * rho_e), p / ((G - 1) * rho), "internal energy [J/kg]")]:
        a.plot(xe, ye, "k-", lw=1.2, label="exact")
        a.plot(x, yn, "o", ms=2.5, mfc="none", color="tab:blue", label=label)
        a.set_ylabel(name)
        a.grid(alpha=0.3)
    ax[1, 0].set_xlabel("x [m]")
    ax[1, 1].set_xlabel("x [m]")
    ax[0, 0].legend()
    fig.suptitle(f"Sod shock tube, t = {T_END:.4e} s, {len(x)-1} cells")
    fig.tight_layout()
    fig.savefig("sod_compare.png", dpi=150)
    print("saved sod_compare.png")


if __name__ == "__main__":
    main()
