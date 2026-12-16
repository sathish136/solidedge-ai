# Geometry solving

## Contents

1. Centreline convention
2. Rows, cells, bands, and columns
3. Coupled geometry
4. Nesting and L shapes
5. Preferred adjacency
6. Irregular site envelopes
7. Free-variable solving
8. Closure and area checks
9. Worked patterns

## 1. Centreline convention

Draw walls centred on their defining segments. A 0.30 m wall at `x=10` occupies `x=9.85..10.15`; adjacent nominal cells are measured to `x=10.0`.

Keep two separate figures:

- centreline area used for deterministic packing;
- clear internal area/volume used for process and civil checks when wall faces matter.

Do not mix the two silently.

## 2. Rows, cells, bands, and columns

For a rectangular plant zone of width `W`, a full-width row holding total centreline area `A_row` has depth:

```text
h_row = A_row / W
```

A full-depth cell has width `area / h_row`.

A row split into upper and lower bands creates two independent closure constraints:

```text
upper widths = upper cell areas / upper depth
lower widths = lower cell areas / lower depth
sum(upper widths) = available width
sum(lower widths) = available width
```

A right-hand service column is the transpose: hold its width fixed and stack cells with depths `area / width`.

## 3. Coupled geometry

A corner cluster spanning a whole row has width:

```text
cluster_width = cluster_area / row_depth
```

Changing any row area changes the row depth, cluster width, remaining width, and every adjacent cell. Re-solve the entire coupled row. Never patch one displayed dimension and assume the rest remains valid.

Prefer wall alignments across rows. Matching a cell width to the combined width above or below can create an unbroken structural wall without changing the total row area.

## 4. Nesting and L shapes

For a small tank nested into a host corner, draw only the two faces that meet the host interior. At the host's bottom-left corner:

```text
vertical face:   (x1+w, y1) -> (x1+w, y1+h)
horizontal face: (x1, y1+h) -> (x1+w, y1+h)
```

Clarify which interpretation applies:

- **Footprint held:** host footprint stays fixed; host net area drops by the nested area.
- **Net area held:** host footprint grows so the host retains its required net area.

For an L-shaped host cut from a `block_w x block_h` rectangle by a `bite_w x bite_h` corner:

```text
A = block_w * block_h - bite_w * bite_h
```

Flipping the same bite to the opposite end preserves area and is a pure relocation.

## 5. Preferred adjacency

Use these as soft constraints when no project-specific plan is supplied:

- Put the distribution tank at the equalization/biological transition, centred on the Biological I/II dividing wall when feasible.
- Put the lamella-feed tank at the biological/lamella transition, centred on the same dividing wall when feasible.
- Put the MBR buffer above/beside the lamella settler; nest MBR trains along one corner of the buffer group.
- Put the MBR backwash tank at the interface between MBR buffer and RO feed.
- Put RO feed beside the MBR buffer, RO permeate beside RO feed, and RO reject in a corner of RO permeate when schedule and access allow.
- Put the RO/filtration pump room in front of the RO tank group and the filtration slab over the full group.
- Put sludge thickening above/beside the SRS and CRS lamella units.
- Put screw press next to sludge thickening and chemical bulk storage next to the dewatering/service zone.
- Keep the evaporator/MEE area immediately adjacent but graphically distinct.
- Centre the 7 x 17.5 m blower/electrical block on the Biological I/II common wall only when two biological tanks and that wall actually exist. With one biological tank, reserve an adjacent service block and maintain the walkway connection without fabricating a second tank or centre wall.

Treat access, maintenance pull space, pump suction length, gravity flow, pipe crossings, and site entries as constraints before visual symmetry.

### Spacious-site adaptation

Do not enlarge process tanks merely because the customer has spare land; retain the calculated or approved working volumes. Use extra site area for readable separation, continuous access, vehicle circulation, truck approach to dewatering/chemical areas, MEE maintenance clearance, and a labelled future-expansion zone.

Use 1.2 m as the baseline process walkway. A 1.5 m conceptual walkway and a 4.0 m vehicle route are reasonable disclosed starting assumptions for a spacious site, but project fire, crane, forklift, tanker, and emergency-access requirements remain authoritative. Keep walkways outside tank footprints except for intentional cover slabs, and omit the side shared with an adjacent tank when a ring slab would intrude into it.

## 6. Irregular site envelopes

Use the actual polygon when the site boundary is sloped or notched. Do not replace a user-supplied boundary with a bounding rectangle.

1. Solve rectangular process bands inside the usable polygon.
2. Reserve triangular/sloped residual space for access, rooms, or future equipment rather than claiming it as tank area.
3. Check every cell vertex lies inside the site polygon.
4. Dimension both the dominant orthogonal extents and any controlling sloped boundary.

If the drawing tool cannot model a required non-orthogonal cell cleanly, draw the boundary and zoning skeleton, then identify the manual CAD finishing required.

## 7. Free-variable solving

When fixed dimensions and fixed areas over-constrain a row, choose one explicit free variable and solve `f(t)=0`. Bisection is normally sufficient.

Example: a fixed-width RO-feed tank of depth `t` shares a row with a corner cluster and a fixed-area strip:

```text
total(t) = corner_area + feed_width*t + strip_area + lower_area
row_depth(t) = total(t) / plant_width
corner_width(t) = corner_area / row_depth(t)
available(t) = plant_width - corner_width(t) - feed_width
f(t) = available(t)*t - strip_area
```

Bracket a root, solve, and check every other band afterwards. If no dimension is free, place the residual in one named soft area and report it; never smear the difference across many tanks.

## 8. Closure and area checks

Require all of the following within `1e-6`:

- each full row closes to the plant width;
- each band closes to its available width;
- each service column closes to its depth;
- every L-shaped area matches its intended net area;
- every nested tank fits inside its host;
- envelope height equals the sum of row depths;
- total cell centreline area plus intentionally open/service area reconciles with the envelope;
- ETP and MEE footprint dimensions reconcile with the notes block.

Also check minimum constructible clear width after wall deductions. Mathematical closure alone can create an unusable tank or corridor.

## 9. Worked patterns

### Symmetric biological split with two centre insets

For biological total `A_bio`, distribution inset `A_dist`, lamella-feed inset `A_feed`, block width `Wb`, and block depth `hb`, each symmetric biological cell is:

```text
A_each = (Wb/2)*hb - A_dist/2 - A_feed/2
```

Verify that both cells match the required split; do not assume symmetry proves it.

### Match one service cell to two stacked cells

If SRS and CRS share a band of depth `h`, their combined width is:

```text
target_width = (A_srs + A_crs) / h
```

Give the adjacent thickener this width to align three walls while preserving the row depth.

### Add a new cell to a full column

A full column has no spare area. Either:

- take the new area from one named soft cell; or
- deepen/widen the containing row and re-solve all coupled cells.

Sweep both alternatives numerically and show their impact before drawing.
