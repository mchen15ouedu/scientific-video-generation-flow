"""Maps: basins outlined as basins, never as boxes, laid out on one canvas in pixels.

A map shows one or more basins (USGS Watershed Boundary Dataset outlines, by HUC),
optionally the larger hydrologic units around them for context, and optionally USGS
monitoring locations as labelled points. It is drawn in Web Mercator, fitted with a
margin to everything it shows, so every outline is whole: nothing is cut off by a
straight frame edge, and no rectangle stands for a region. A basin's name sits beside its
outline, never on it. Outlines are simplified to `TOLERANCE` pixels so the assets stay
small. A scale bar gives a round distance in km.

The result is the asset the Remotion project draws (remotion/src/Graphic.tsx).
"""

from __future__ import annotations

import math

from media_pipeline import layout
from media_pipeline.datasets import Basin, Site

TOLERANCE = 0.6  # pixels: how far a simplified outline may stray from the real one
MARGIN = 0.08  # of the frame, kept clear around the basins and points
EARTH_RADIUS_M = 6_378_137.0
NICE = (1, 2, 5)


def lay_out(*, basins: list[tuple[Basin, str]], context: list[Basin], points: list[tuple[Site, str]], title: str,
            credit: str, layout_name: str) -> dict:
    """The map asset for one canvas (`layout_name` 16:9 or 9:16)."""
    width, height = layout.CANVASES[layout_name]
    frame = layout.FRAMES[layout_name]
    body = layout.MAP_BODY[layout_name].px(width, height)
    label_size = round(frame.label_size * height, 1)

    outlines = [basin for basin, _ in basins] + context
    shown = [_project(lon, lat) for basin in outlines for ring in basin.rings for lon, lat in ring]
    shown += [_project(site.lon, site.lat) for site, _ in points]
    xs, ys = [x for x, _ in shown], [y for _, y in shown]
    span_x, span_y = max(max(xs) - min(xs), 1e-9), max(max(ys) - min(ys), 1e-9)
    scale = min(body["w"] * (1 - 2 * MARGIN) / span_x, body["h"] * (1 - 2 * MARGIN) / span_y)
    centre_x, centre_y = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2

    def to_px(lon: float, lat: float) -> tuple[float, float]:
        x, y = _project(lon, lat)
        return (body["x"] + body["w"] / 2 + (x - centre_x) * scale,
                body["y"] + body["h"] / 2 - (y - centre_y) * scale)

    def path(rings: list[list[tuple[float, float]]]) -> str:
        return " ".join(_ring_path(_simplify([to_px(lon, lat) for lon, lat in ring], TOLERANCE)) for ring in rings)

    around = [_label_point([[to_px(lon, lat) for lon, lat in ring] for ring in basin.rings]) for basin in context]
    away = sum(x for x, _ in around) / len(around) if around else None
    drawn_basins, middles = [], []
    for basin, label in basins:
        rings = [[to_px(lon, lat) for lon, lat in ring] for ring in basin.rings]
        middles.append(_label_point(rings))
        drawn_basins.append({"d": path(basin.rings),
                             "label": _basin_label(label, rings, middles[-1], body, label_size, away)})
    drawn_points = []
    for site, label in points:
        x, y = to_px(site.lon, site.lat)
        room = body["x"] + body["w"] - x
        fits = room > layout.text_width(label, label_size, "label") + label_size
        nearest = min(middles, key=lambda m: math.hypot(m[0] - x, m[1] - y), default=(x - 1, y))
        right = fits and (x >= nearest[0] or x - body["x"] < layout.text_width(label, label_size, "label") + label_size)
        drawn_points.append({
            "x": round(x, 1), "y": round(y, 1), "r": round(label_size * 0.32, 1),
            "label": layout.text(label, x=x + label_size * 0.9 if right else x - label_size * 0.9,
                                 y=y - label_size * layout.LINE_HEIGHT / 2, w=body["w"] / 2, size=label_size,
                                 font="label", role="highlight", align="left" if right else "right"),
        })
    return {
        "type": "map",
        "width": width,
        "height": height,
        "title": layout.heading(frame, title, width, height),
        "credit": layout.credit(frame, credit, width, height),
        "frame": body,
        "context": [{"d": path(basin.rings)} for basin in context],
        "basins": drawn_basins,
        "points": drawn_points,
        "scale": _scale_bar(scale, centre_y, body, label_size),
    }


def _basin_label(label: str, rings: list[list[tuple[float, float]]], middle: tuple[float, float], body: dict,
                 size: float, away: float | None) -> dict:
    """A basin's name just beyond its outline, so it never sits on it: level with its middle on
    the side away from the context outlines (`away`, their middle's x) or else the side with
    more room, else centred above or below it; on its middle only when there is no room anywhere."""
    xs, ys = [x for ring in rings for x, _ in ring], [y for ring in rings for _, y in ring]
    width, gap, tall = layout.text_width(label, size, "title"), size * 0.8, size * layout.LINE_HEIGHT
    room = {"left": min(xs) - body["x"], "right": body["x"] + body["w"] - max(xs)}
    room_above, room_below = min(ys) - body["y"], body["y"] + body["h"] - max(ys)
    common = {"w": width + size, "size": size, "font": "title", "role": "text"}
    if away is not None:
        sides = ["left", "right"] if away > middle[0] else ["right", "left"]
    else:
        sides = sorted(room, key=lambda side: -room[side])
    for side in sides:
        if room[side] >= width + gap:
            x, align = (min(xs) - gap, "right") if side == "left" else (max(xs) + gap, "left")
            return layout.text(label, x=x, y=middle[1] - tall / 2, align=align, **common)
    x = min(max(middle[0], body["x"] + width / 2), body["x"] + body["w"] - width / 2)
    if max(room_above, room_below) >= tall + gap:
        y = min(ys) - gap - tall if room_above >= room_below else max(ys) + gap
        return layout.text(label, x=x, y=y, align="center", **common)
    return layout.text(label, x=x, y=middle[1] - tall / 2, align="center", max_lines=2,
                       **{**common, "w": body["w"] * 0.6})


def _project(lon: float, lat: float) -> tuple[float, float]:
    """Web Mercator, in units of the Earth's radius."""
    lat = max(min(lat, 85.0), -85.0)
    return math.radians(lon), math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def _ring_path(points: list[tuple[float, float]]) -> str:
    head, *rest = points
    return f"M{head[0]:.1f} {head[1]:.1f}" + "".join(f"L{x:.1f} {y:.1f}" for x, y in rest) + "Z"


def _simplify(points: list[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    """Douglas-Peucker: the fewest points that stay within `tolerance` of the outline."""
    if len(points) < 4:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (x0, y0), (x1, y1) = points[first], points[last]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        far, index = -1.0, None
        for i in range(first + 1, last):
            px, py = points[i]
            distance = (abs(dy * (px - x0) - dx * (py - y0)) / length) if length else math.hypot(px - x0, py - y0)
            if distance > far:
                far, index = distance, i
        if index is not None and far > tolerance:
            keep[index] = True
            stack += [(first, index), (index, last)]
    kept = [point for point, on in zip(points, keep) if on]
    return kept if len(kept) >= 3 else points[:3]


def _label_point(rings: list[list[tuple[float, float]]]) -> tuple[float, float]:
    """Where a basin's name goes: the centroid of its largest ring."""
    ring = max(rings, key=lambda r: abs(_area(r)))
    area = _area(ring)
    if abs(area) < 1e-9:
        xs, ys = [x for x, _ in ring], [y for _, y in ring]
        return sum(xs) / len(xs), sum(ys) / len(ys)
    cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    return cx / (6 * area), cy / (6 * area)


def _area(ring: list[tuple[float, float]]) -> float:
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1])) / 2


def _scale_bar(scale: float, centre_y: float, body: dict, label_size: float) -> dict:
    """A bar of a round number of km, about a fifth of the frame wide, at its bottom left."""
    latitude = 2 * math.atan(math.exp(centre_y)) - math.pi / 2
    km_per_px = EARTH_RADIUS_M * math.cos(latitude) / scale / 1000
    target = body["w"] * 0.2 * km_per_px
    power = 10 ** math.floor(math.log10(target))
    km = max((n * power for n in NICE if n * power <= target), default=power)
    w = km / km_per_px
    x, y = body["x"] + label_size, body["y"] + body["h"] - label_size * 1.2
    label = f"{km:,.0f} km" if km >= 1 else f"{km * 1000:,.0f} m"
    return {"x": round(x, 1), "y": round(y, 1), "w": round(w, 1),
            "label": layout.text(label, x=x, y=y - label_size * 1.6, w=max(w, label_size * 6), size=label_size * 0.85,
                                 font="label", role="muted")}
