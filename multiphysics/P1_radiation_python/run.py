#!/usr/bin/env python

## \file run.py
#  \brief Natural convection and P1 radiation in a square air cavity, heated by an
#         elliptical volumetric source that is set point by point from python.
#         Usage: python run.py ABSORPTION_COEFF (0 switches radiation off).
#  \version 8.5.0 "Harrier"
#
# SU2 Project Website: https://su2code.github.io
#
# The SU2 Project is maintained by the SU2 Foundation
# (http://su2foundation.org)
#
# Copyright 2012-2026, SU2 Contributors (cf. AUTHORS.md)
#
# SU2 is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 2.1 of the License, or (at your option) any later version.
#
# SU2 is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public
# License along with SU2. If not, see <http://www.gnu.org/licenses/>.

from mpi4py import MPI
import math
import sys
import pysu2

# Cavity and source geometry.
L = 0.05                      # cavity side (m)
N = 65                        # grid points per side
T_WALL = 300.0                # wall temperature (K)
SOURCE_VAL = 1.0e5            # volumetric heat source (W/m^3)
SOURCE_CENTER = (0.025, 0.02)  # center of the ellipse (m)
SOURCE_AXES = (0.01, 0.005)    # semi-axes of the ellipse (m)
SOURCE_ROTATION = 30.0        # rotation about z (degrees)
ABSORPTION = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0  # absorption coefficient (1/m)

settings = f"""
SOLVER= INC_NAVIER_STOKES
INC_NONDIM= DIMENSIONAL
INC_DENSITY_MODEL= VARIABLE
INC_ENERGY_EQUATION= YES
INC_DENSITY_INIT= 1.1766
INC_VELOCITY_INIT= ( 0.0, 0.0, 0.0 )
INC_TEMPERATURE_INIT= {T_WALL}
FLUID_MODEL= INC_IDEAL_GAS
SPECIFIC_HEAT_CP= 1004.703
MOLECULAR_WEIGHT= 28.96
VISCOSITY_MODEL= CONSTANT_VISCOSITY
MU_CONSTANT= 1.716e-5
CONDUCTIVITY_MODEL= CONSTANT_CONDUCTIVITY
THERMAL_CONDUCTIVITY_CONSTANT= 0.0257
BODY_FORCE= YES
BODY_FORCE_VECTOR= ( 0.0, -9.81, 0.0 )

RADIATION_MODEL= {"P1" if ABSORPTION > 0 else "NONE"}
ABSORPTION_COEFF= {ABSORPTION}
SCATTERING_COEFF= 0.0
P1_INITIALIZATION= TEMPERATURE_INIT
MARKER_EMISSIVITY= ( x_minus, 1.0, x_plus, 1.0, y_minus, 1.0, y_plus, 1.0 )
CFL_NUMBER_RAD= 1e4

PYTHON_CUSTOM_SOURCE= YES

MARKER_ISOTHERMAL= ( x_minus, {T_WALL}, x_plus, {T_WALL}, y_minus, {T_WALL}, y_plus, {T_WALL} )
MARKER_MONITORING= ( x_minus, x_plus, y_minus, y_plus )

MESH_FORMAT= RECTANGLE
MESH_BOX_SIZE= ( {N}, {N}, 0 )
MESH_BOX_LENGTH= ( {L}, {L}, 0 )

NUM_METHOD_GRAD= WEIGHTED_LEAST_SQUARES
CONV_NUM_METHOD_FLOW= FDS
MUSCL_FLOW= YES
SLOPE_LIMITER_FLOW= NONE
TIME_DISCRE_FLOW= EULER_IMPLICIT
CFL_NUMBER= 10
CFL_ADAPT= YES
CFL_ADAPT_PARAM= ( 0.9, 1.1, 50.0, 1000.0 )
LINEAR_SOLVER= FGMRES
LINEAR_SOLVER_PREC= ILU
LINEAR_SOLVER_ERROR= 1e-6
LINEAR_SOLVER_ITER= 20

ITER= 8000
CONV_FIELD= RMS_ENTHALPY
CONV_RESIDUAL_MINVAL= -9

SCREEN_OUTPUT= INNER_ITER, RMS_PRESSURE, RMS_ENTHALPY, RMS_RAD_ENERGY, TOTAL_HEATFLUX
SCREEN_WRT_FREQ_INNER= 100
HISTORY_OUTPUT= ITER, RMS_RES, HEAT
OUTPUT_FILES= RESTART, PARAVIEW
VOLUME_FILENAME= cavity_k{ABSORPTION:g}
"""


def HeatSource(x, y):
    """SOURCE_VAL inside the rotated ellipse, zero outside (W/m^3)."""
    a = math.radians(SOURCE_ROTATION)
    dx, dy = x - SOURCE_CENTER[0], y - SOURCE_CENTER[1]
    xr = dx * math.cos(a) + dy * math.sin(a)
    yr = -dx * math.sin(a) + dy * math.cos(a)
    inside = (xr / SOURCE_AXES[0])**2 + (yr / SOURCE_AXES[1])**2 <= 1.0
    return SOURCE_VAL if inside else 0.0


def main():
    comm = MPI.COMM_WORLD
    rank = comm.Get_rank()
    if rank == 0:
        with open("cavity.cfg", "w") as f:
            f.write(settings)
    comm.Barrier()

    driver = pysu2.CSinglezoneDriver("cavity.cfg", 1, comm)

    iFLOW = driver.GetSolverIndices()["INC.FLOW"]
    # The variables are (pressure, velocity, temperature), so the energy equation is last.
    iENERGY = driver.GetNumberDimensions() + 1
    nNode = driver.GetNumberNodes() - driver.GetNumberHaloNodes()
    coords = driver.Coordinates()

    # The energy equation of the incompressible solver is in W/m^3, so the
    # source can be given directly.
    source = driver.UserDefinedSource(iFLOW)
    for iPoint in range(nNode):
        x, y = coords.Get(iPoint)[:2]
        source.Set(iPoint, iENERGY, HeatSource(x, y))

    driver.StartSolver()

    # The solution holds enthalpy, so read the temperature from the primitives.
    iTEMP = driver.GetPrimitiveIndices()["TEMPERATURE"]
    primitives = driver.Primitives()
    t_max = max(primitives.Get(i, iTEMP) for i in range(nNode))
    t_max = comm.allreduce(t_max, op=MPI.MAX)
    heat_flux = driver.GetOutputValue("TOTAL_HEATFLUX")
    driver.Finalize()

    if rank == 0:
        exact = SOURCE_VAL * math.pi * SOURCE_AXES[0] * SOURCE_AXES[1]
        print(f"\nAbsorption coefficient: {ABSORPTION} 1/m")
        print(f"Maximum temperature:    {t_max:.2f} K")
        print(f"Heat into the walls:    {heat_flux:.3f} W/m")
        print(f"Heat from the source:   {exact:.3f} W/m (exact ellipse area)")


if __name__ == "__main__":
    main()
