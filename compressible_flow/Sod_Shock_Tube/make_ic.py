"""Write the Sod initial condition as an SU2 ASCII restart file (solution_flow_00000.csv).

SU2 has no option for "left state here, right state there", so we write the starting
solution ourselves and start the run as a restart (RESTART_SOL= YES, RESTART_ITER= 0).

File layout (what CSolver::Read_SU2_Restart_ASCII expects): a header line, then one row per
mesh point in the same order as the mesh file:
    PointID, x, y, Density, Momentum_x, Momentum_y, Energy
The solution columns are the *conservative* variables: rho, rho*u, rho*v, rho*E,
where rho*E = p/(gamma-1) + 0.5*rho*(u^2+v^2) is the total energy per unit volume.

Usage: python3 make_ic.py sod_400.su2
"""
import sys

GAMMA = 1.4
X0 = 0.5                      # diaphragm position (m)
LEFT = (1.0, 1.0e5)           # (rho [kg/m^3], p [Pa]), u = 0
RIGHT = (0.125, 1.0e4)

mesh = sys.argv[1] if len(sys.argv) > 1 else "sod_400.su2"

# Read the point coordinates from the NPOIN block of the .su2 file
pts = []
with open(mesh) as f:
    lines = f.read().splitlines()
k = next(i for i, l in enumerate(lines) if l.startswith("NPOIN="))
npoin = int(lines[k].split("=")[1].split()[0])
for l in lines[k + 1 : k + 1 + npoin]:
    x, y, idx = l.split()
    pts.append((int(idx), float(x), float(y)))
pts.sort()                    # rows must be in global point order

with open("solution_flow_00000.csv", "w") as f:
    f.write('"PointID","x","y","Density","Momentum_x","Momentum_y","Energy"\n')
    for idx, x, y in pts:
        rho, p = LEFT if x < X0 else RIGHT
        rhoE = p / (GAMMA - 1.0)          # u = v = 0, so no kinetic energy
        f.write(f"{idx},{x:.12e},{y:.12e},{rho:.12e},0.0,0.0,{rhoE:.12e}\n")
print(f"wrote solution_flow_00000.csv for {npoin} points")
