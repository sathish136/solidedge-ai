#!/usr/bin/env python3
"""Deterministic sizing and centreline-geometry helpers for ETP GA layouts.

The sizing functions encode the baseline supplied in the WTT reference notes.
Project schedules remain authoritative. Run with --self-test before reuse.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from typing import Callable, Iterable, Sequence


TOLERANCE = 1e-6


@dataclass(frozen=True)
class TankResult:
    name: str
    flow_m3_h: float
    retention_h: float
    height_m: float
    volume_m3: float
    area_m2: float
    quantity: int = 1
    basis: str = ""


def tank_result(
    name: str,
    flow_m3_h: float,
    retention_h: float,
    height_m: float,
    *,
    quantity: int = 1,
    basis: str = "",
) -> TankResult:
    if flow_m3_h < 0 or retention_h <= 0 or height_m <= 0 or quantity <= 0:
        raise ValueError("flow must be non-negative; retention, height, and quantity positive")
    unit_flow = flow_m3_h / quantity
    unit_volume = unit_flow * retention_h
    return TankResult(
        name=name,
        flow_m3_h=unit_flow,
        retention_h=retention_h,
        height_m=height_m,
        volume_m3=unit_volume,
        area_m2=unit_volume / height_m,
        quantity=quantity,
        basis=basis,
    )


def wall_thickness_m(flow_m3_day: float) -> float:
    if flow_m3_day <= 0:
        raise ValueError("flow must be positive")
    return 0.30 if flow_m3_day <= 1000 else 0.50


def screen_trench(flow_m3_day: float) -> dict[str, float]:
    if flow_m3_day <= 0:
        raise ValueError("flow must be positive")
    if flow_m3_day <= 2150:
        width = 0.6
    elif flow_m3_day <= 4600:
        width = 0.8
    elif flow_m3_day <= 7000:
        width = 1.2
    elif flow_m3_day <= 9000:
        width = 1.5
    else:
        raise ValueError("screen-trench table stops at 9000 m3/day; obtain project design")
    length = 4.5
    return {"width_m": width, "length_m": length, "area_m2": round(width * length, 3)}


def baseline_schedule(
    flow_m3_day: float,
    *,
    tank_height_m: float = 8.0,
    heavy_biological_load: bool = False,
    ro_recovery: float = 0.97,
    main_operating_h: float = 24.0,
    downstream_operating_h: float = 20.0,
) -> dict:
    if flow_m3_day <= 0 or tank_height_m <= 1.5:
        raise ValueError("flow must be positive and tank height must exceed 1.5 m")
    if not 0 < ro_recovery < 1:
        raise ValueError("RO recovery must be between 0 and 1")
    if main_operating_h <= 0 or downstream_operating_h <= 0:
        raise ValueError("operating hours must be positive")

    q_main = flow_m3_day / main_operating_h
    q_down = flow_m3_day / downstream_operating_h
    bio_h = 72.0 if heavy_biological_load else 48.0
    bio_qty = 1 if flow_m3_day <= 500 else 2
    lamella_height = tank_height_m - 1.5

    tanks = [
        tank_result("Lifting Sump", q_main, 4, 4.0, basis="Q/24"),
        tank_result("Equalization Tank", q_main, 24, tank_height_m, basis="Q/24"),
        tank_result("Distribution Tank", q_main, 3, tank_height_m, basis="Q/24"),
        tank_result(
            "Biological Tank",
            q_main,
            bio_h,
            tank_height_m,
            quantity=bio_qty,
            basis=f"Q/24, {bio_h:g} h total split {bio_qty}",
        ),
        tank_result("Lamella Feed Tank", q_main, 1, tank_height_m, basis="Q/24 baseline"),
        tank_result("Lamella Settler Tank", q_main, 6, lamella_height, basis="Q/24"),
        tank_result("MBR Buffer Tank", q_down, 1, 1.5, basis="Q/20"),
        tank_result("RO Feed Tank", q_down, 6, tank_height_m, basis="Q/20"),
        tank_result(
            "RO Permeate Tank",
            q_down * ro_recovery,
            3,
            tank_height_m,
            basis=f"Q/20 x {ro_recovery:.1%}",
        ),
        tank_result(
            "RO Reject Tank",
            q_down * (1 - ro_recovery),
            3,
            tank_height_m,
            basis=f"Q/20 x {1-ro_recovery:.1%}",
        ),
        tank_result("Sludge Return Sump", q_main, 1, tank_height_m, basis="Q/24 baseline"),
        tank_result("CRS Lamella Settler Tank", q_down * 0.10, 6, lamella_height, basis="10% of Q/20"),
        tank_result("Sludge Thickener", q_main, 1, 4.5, basis="Q/24"),
    ]

    return {
        "flow_m3_day": flow_m3_day,
        "tank_height_m": tank_height_m,
        "freeboard_m": 0.5,
        "main_operating_h": main_operating_h,
        "downstream_operating_h": downstream_operating_h,
        "heavy_biological_load": heavy_biological_load,
        "ro_recovery": ro_recovery,
        "wall_thickness_m": wall_thickness_m(flow_m3_day),
        "screen_trench": screen_trench(flow_m3_day),
        "tanks": [asdict(tank) for tank in tanks],
        "warnings": [
            "Baseline only; approved project schedules override these values.",
            "Chemical storage, equipment rooms, MBR train footprint, and vendor clearances require project inputs.",
        ],
    }


def row_depth(total_area_m2: float, width_m: float) -> float:
    if total_area_m2 < 0 or width_m <= 0:
        raise ValueError("area must be non-negative and width positive")
    return total_area_m2 / width_m


def spans(
    items: Iterable[tuple[str, float]], extent_m: float, start_m: float = 0.0
) -> tuple[list[tuple[str, float, float, float]], float]:
    if extent_m <= 0:
        raise ValueError("extent must be positive")
    result: list[tuple[str, float, float, float]] = []
    position = start_m
    for name, area in items:
        if area < 0:
            raise ValueError(f"negative area for {name}")
        size = area / extent_m
        result.append((name, position, position + size, area))
        position += size
    return result, position


def l_area(block_width_m: float, block_height_m: float, bite_width_m: float, bite_height_m: float) -> float:
    if min(block_width_m, block_height_m, bite_width_m, bite_height_m) < 0:
        raise ValueError("dimensions must be non-negative")
    if bite_width_m > block_width_m or bite_height_m > block_height_m:
        raise ValueError("bite must fit within block")
    return block_width_m * block_height_m - bite_width_m * bite_height_m


def solve_for(function: Callable[[float], float], low: float, high: float, iterations: int = 200) -> float:
    f_low, f_high = function(low), function(high)
    if f_low == 0:
        return low
    if f_high == 0:
        return high
    if f_low * f_high > 0:
        raise ValueError(f"root not bracketed: f(low)={f_low:g}, f(high)={f_high:g}")
    for _ in range(iterations):
        middle = (low + high) / 2.0
        f_middle = function(middle)
        if abs(f_middle) < 1e-14:
            return middle
        if f_low * f_middle <= 0:
            high, f_high = middle, f_middle
        else:
            low, f_low = middle, f_middle
    return (low + high) / 2.0


def closure_residual(got: float, wanted: float, tolerance: float = TOLERANCE) -> dict:
    residual = got - wanted
    return {"got": got, "wanted": wanted, "residual": residual, "ok": abs(residual) <= tolerance}


def fit_landscape_frame(
    content_bbox: Sequence[float],
    *,
    padding_m: float = 2.0,
    aspect_ratio: float = math.sqrt(2.0),
    snap_m: float = 5.0,
) -> dict:
    """Fit a snapped landscape sheet around already-composed drawing content.

    ``content_bbox`` is ``(x0, y0, x1, y1)`` and must already include plan,
    dimensions, schedule, notes, and title information. ``padding_m`` reserves
    the border/grid band and visual whitespace. The result is intentionally a
    slightly generous model-space frame; plotting scale and paper format remain
    project decisions.
    """
    if len(content_bbox) != 4:
        raise ValueError("content_bbox must contain x0, y0, x1, y1")
    x0, y0, x1, y1 = (float(value) for value in content_bbox)
    if x1 <= x0 or y1 <= y0:
        raise ValueError("content_bbox must have positive width and height")
    if padding_m < 0 or aspect_ratio <= 1 or snap_m <= 0:
        raise ValueError("padding must be non-negative; ratio > 1 and snap > 0")

    required_w = (x1 - x0) + 2.0 * padding_m
    required_h = (y1 - y0) + 2.0 * padding_m
    frame_h = math.ceil(max(required_h, required_w / aspect_ratio) / snap_m) * snap_m
    frame_w = math.ceil(max(required_w, frame_h * aspect_ratio) / snap_m) * snap_m
    frame_x0 = math.floor((x0 - padding_m) / snap_m) * snap_m
    frame_y0 = math.floor((y0 - padding_m) / snap_m) * snap_m
    frame_x1 = frame_x0 + frame_w
    frame_y1 = frame_y0 + frame_h

    if frame_x1 < x1 + padding_m or frame_y1 < y1 + padding_m:
        raise AssertionError("fitted frame does not contain padded content")
    return {
        "content_bbox": {"x0": x0, "y0": y0, "x1": x1, "y1": y1},
        "sheet_bbox": {
            "x0": frame_x0,
            "y0": frame_y0,
            "x1": frame_x1,
            "y1": frame_y1,
            "width_m": frame_w,
            "height_m": frame_h,
        },
        "padding_m": padding_m,
        "target_aspect_ratio": aspect_ratio,
        "actual_aspect_ratio": frame_w / frame_h,
        "snap_m": snap_m,
    }


class Layout:
    """Accumulate one authoritative wall list and number-only cell labels."""

    def __init__(self, origin_x: float = 0.0, origin_y: float = 0.0, width_m: float = 18.0):
        if width_m <= 0:
            raise ValueError("width must be positive")
        self.origin_x = origin_x
        self.origin_y = origin_y
        self.width_m = width_m
        self._walls: list[list[list[float]]] = []
        self._cells: list[dict] = []

    def wall(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self._walls.append(
            [
                [round(x1 + self.origin_x, 6), round(y1 + self.origin_y, 6)],
                [round(x2 + self.origin_x, 6), round(y2 + self.origin_y, 6)],
            ]
        )

    def cell(self, sno: str, label_x: float, label_y: float, *, name: str | None = None, volume_m3: float | None = None) -> None:
        cell = {
            "sno": str(sno),
            "label": name or str(sno),
            "label_xy": [round(label_x + self.origin_x, 3), round(label_y + self.origin_y, 3)],
        }
        if volume_m3 is not None:
            cell["volume_m3"] = round(volume_m3, 3)
        self._cells.append(cell)

    def nest_bottom_left(self, x: float, y: float, width_m: float, height_m: float) -> None:
        self.wall(x + width_m, y, x + width_m, y + height_m)
        self.wall(x, y + height_m, x + width_m, y + height_m)

    def draw_envelope_payload(self, height_m: float, *, wall_thickness: float = 0.3) -> dict:
        if height_m <= 0 or not self._cells:
            raise ValueError("height must be positive and at least one cell required")
        cells = [dict(self._cells[0], walls=self._walls)] + [dict(cell) for cell in self._cells[1:]]
        return {
            "outer_points": [
                [self.origin_x, self.origin_y],
                [self.origin_x + self.width_m, self.origin_y],
                [self.origin_x + self.width_m, self.origin_y + height_m],
                [self.origin_x, self.origin_y + height_m],
            ],
            "cell_definitions": cells,
            "wall_thickness_m": wall_thickness,
            "label_mode": "number",
        }

    def perimeter_segments(self, height_m: float, thickness_m: float) -> list[tuple[float, float, float, float]]:
        half = thickness_m / 2.0
        x0, x1 = self.origin_x, self.origin_x + self.width_m
        y0, y1 = self.origin_y, self.origin_y + height_m
        return [
            (x0 - half, y0, x1 + half, y0),
            (x0 - half, y1, x1 + half, y1),
            (x0, y0 + half, x0, y1 - half),
            (x1, y0 + half, x1, y1 - half),
        ]


def self_test() -> None:
    schedule = baseline_schedule(1000)
    by_name = {item["name"]: item for item in schedule["tanks"]}
    assert abs(by_name["Equalization Tank"]["volume_m3"] - 1000.0) < TOLERANCE
    assert abs(by_name["Biological Tank"]["volume_m3"] - 1000.0) < TOLERANCE
    assert by_name["Biological Tank"]["quantity"] == 2
    assert abs(by_name["RO Feed Tank"]["volume_m3"] - 300.0) < TOLERANCE
    assert schedule["wall_thickness_m"] == 0.30
    assert screen_trench(2150)["width_m"] == 0.6
    assert screen_trench(2151)["width_m"] == 0.8

    root = solve_for(lambda value: value * value - 4, 0, 3)
    assert abs(root - 2) < TOLERANCE
    assert abs(l_area(5, 4, 2, 1) - 18) < TOLERANCE
    _, end = spans([("A", 10), ("B", 20)], 5, 0)
    assert closure_residual(end, 6)["ok"]

    fitted = fit_landscape_frame((8, 3.2, 116, 78), padding_m=2, snap_m=5)
    sheet = fitted["sheet_bbox"]
    assert sheet["x0"] <= 6 and sheet["y0"] <= 1.2
    assert sheet["x1"] >= 118 and sheet["y1"] >= 80
    assert sheet["width_m"] > sheet["height_m"]

    layout = Layout(width_m=10)
    layout.wall(5, 0, 5, 4)
    layout.cell("01", 2.5, 2, name="Tank A", volume_m3=100)
    layout.cell("02", 7.5, 2, name="Tank B", volume_m3=100)
    payload = layout.draw_envelope_payload(4)
    assert payload["label_mode"] == "number"
    assert len(payload["cell_definitions"][0]["walls"]) == 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flow", type=float, help="Plant capacity in m3/day")
    parser.add_argument("--tank-height", type=float, default=8.0, help="Tank SWD in metres")
    parser.add_argument("--heavy-biological-load", action="store_true", help="Use 72 h biological retention")
    parser.add_argument("--ro-recovery", type=float, default=0.97, help="RO recovery as a fraction")
    parser.add_argument(
        "--content-bbox",
        type=float,
        nargs=4,
        metavar=("X0", "Y0", "X1", "Y1"),
        help="Fit a border-last landscape frame around complete content extents",
    )
    parser.add_argument("--sheet-padding", type=float, default=2.0, help="Frame padding in metres")
    parser.add_argument("--sheet-snap", type=float, default=5.0, help="Snap frame dimensions/origin in metres")
    parser.add_argument("--self-test", action="store_true", help="Run deterministic checks")
    args = parser.parse_args(argv)

    if args.self_test:
        self_test()
        print("self-test: ok")
        return 0
    if args.flow is None and args.content_bbox is None:
        parser.error("provide --flow, --content-bbox, or --self-test")
    result = {}
    if args.flow is not None:
        result = baseline_schedule(
            args.flow,
            tank_height_m=args.tank_height,
            heavy_biological_load=args.heavy_biological_load,
            ro_recovery=args.ro_recovery,
        )
    if args.content_bbox is not None:
        fitted = fit_landscape_frame(
            args.content_bbox,
            padding_m=args.sheet_padding,
            snap_m=args.sheet_snap,
        )
        if result:
            result["sheet_frame"] = fitted
        else:
            result = fitted
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
