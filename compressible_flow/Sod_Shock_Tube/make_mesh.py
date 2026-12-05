"""Write a structured 1-row quad mesh (a thin strip) for the Sod shock tube in SU2 format.

The domain is x in [0, 1] m. It is one cell high, with square cells (dy = dx), because SU2
needs a 2-D mesh but the physics is 1-D.

Usage:  python3 make_mesh.py [nx]      (default nx = 400)  ->  sod_<nx>.su2
"""
import sys

nx = int(sys.argv[1]) if len(sys.argv) > 1 else 400
L = 1.0
dx = L / nx
ny = 1
H = ny * dx

# Points: row j = 0 (bottom) then j = 1 (top). Index = j*(nx+1) + i
def pid(i, j):
    return j * (nx + 1) + i

lines = ["NDIME= 2"]

# Elements: VTK type 9 = quadrilateral, nodes listed counter-clockwise
lines.append(f"NELEM= {nx * ny}")
for j in range(ny):
    for i in range(nx):
        e = i + j * nx
        lines.append(f"9 {pid(i,j)} {pid(i+1,j)} {pid(i+1,j+1)} {pid(i,j+1)} {e}")

# Point coordinates
npts = (nx + 1) * (ny + 1)
lines.append(f"NPOIN= {npts}")
for j in range(ny + 1):
    for i in range(nx + 1):
        lines.append(f"{i*dx:.12f} {j*dx:.12f} {pid(i,j)}")

# Boundary markers: VTK type 3 = line segment
lines.append("NMARK= 4")
lines.append("MARKER_TAG= left")
lines.append(f"MARKER_ELEMS= {ny}")
for j in range(ny):
    lines.append(f"3 {pid(0,j)} {pid(0,j+1)}")
lines.append("MARKER_TAG= right")
lines.append(f"MARKER_ELEMS= {ny}")
for j in range(ny):
    lines.append(f"3 {pid(nx,j)} {pid(nx,j+1)}")
lines.append("MARKER_TAG= lower")
lines.append(f"MARKER_ELEMS= {nx}")
for i in range(nx):
    lines.append(f"3 {pid(i,0)} {pid(i+1,0)}")
lines.append("MARKER_TAG= upper")
lines.append(f"MARKER_ELEMS= {nx}")
for i in range(nx):
    lines.append(f"3 {pid(i,ny)} {pid(i+1,ny)}")

fname = f"sod_{nx}.su2"
with open(fname, "w") as f:
    f.write("\n".join(lines) + "\n")
print(f"wrote {fname}: {nx*ny} cells, {npts} points, dx = {dx:g} m")
