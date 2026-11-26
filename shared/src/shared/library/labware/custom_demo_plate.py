"""
Custom 96-well plate definition (demo).

Demonstrates how to subclass `unitelabs.labware.plates.Plate` and define well
geometry via `Container` sections. Adapt the sections list for your plate's
real well shape:

  Cylinder        — flat-bottom wells
  ConicalFrustum  — tapered / V-bottom wells
  HalfSphere      — U-bottom wells (import from unitelabs.labware.math)
"""

import collections.abc
import dataclasses

from unitelabs.labware import (
    ConicalFrustum,
    Container,
    Cylinder,
    Decimal,
    Plate,
    StandardMicroplateDimensions,
    Vector,
    Well,
    place,
)


@dataclasses.dataclass
class CustomDemoPlate(Plate, StandardMicroplateDimensions):
    """
    Custom 96-well plate with cylindrical wells and a conical bottom.

    SBS-footprint (127.76 x 85.48 mm). Well geometry:
      9.0 mm cylinder (r=3.5 mm) + 2.0 mm conical bottom (r 3.5 → 0.5 mm)
      Total depth: 11.0 mm | Working volume: 300 µL
    """

    model: str = "CustomDemoPlate"
    cols: int = 12
    rows: int = 8
    grab_height: Decimal = dataclasses.field(default=Decimal(default=12.0))
    children: collections.abc.Sequence[Well] = dataclasses.field(
        repr=False,
        default_factory=lambda: [
            Well(
                container=Container(
                    max_volume=300,
                    sections=[
                        Cylinder(radius=3.5, height=9.0),
                        ConicalFrustum(radius_upper=3.5, radius_lower=0.5, height=2.0),
                    ],
                ),
                dimensions=dimension,
            ).copy(location=location)
            for location, dimension in place(
                cols=12,
                rows=8,
                item=Vector(x=9, y=9, z=11.0),
                boundary=Vector(x=127.76, y=85.48, z=14.5),
            )
        ],
    )
