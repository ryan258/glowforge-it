"""Deterministic vector linework derived from a final binary artwork mask.

The output is a centerline-style SVG sidecar for inspection and editing. It is
not a cutline, does not select a machine operation, and does not replace the
authoritative PNG burn mask.
"""

import html
import re

import numpy as np

# ponytail: a fixed ceiling, not a flag. ~50k paths is already a multi-MB SVG that editors
# and the Glowforge app struggle with; raise the max_paths argument if a real job needs more.
MAX_LINEWORK_PATHS = 50_000
MAX_LINEWORK_POINTS = 250_000
INVALID_XML_CHAR = re.compile(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def _foreground(image):
    """Return black, non-transparent pixels as a boolean foreground mask."""
    rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    return (rgba[:, :, 3] > 0) & (rgba[:, :, 0] < 128)


def skeletonize(image, max_iterations=None):
    """Thin black artwork to a one-pixel Zhang-Suen-style skeleton.

    Only pixels on the current border can be removed, so each pass visits those instead of
    rescanning the canvas; a large solid shape would otherwise take minutes.
    """
    if max_iterations is None:
        max_iterations = max(1000, *image.size)  # every pass removes at least one layer
    if type(max_iterations) is not int or max_iterations < 1:
        raise ValueError("max_iterations must be a positive integer.")
    padded = np.pad(_foreground(image), 1, mode="constant", constant_values=False)
    stride = padded.shape[1]
    pixels = padded.ravel()  # a view: edits land in `padded`
    # N, NE, E, SE, S, SW, W, NW
    offsets = (-stride, 1 - stride, 1, stride + 1, stride, stride - 1, -1, -stride - 1)

    interior = padded.copy()
    for dy, dx in ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)):
        interior[1:-1, 1:-1] &= padded[1 + dy:padded.shape[0] - 1 + dy, 1 + dx:stride - 1 + dx]
    listed = (padded & ~interior).ravel()
    border = np.flatnonzero(listed)
    eligible = np.zeros_like(pixels)

    def thin(border, blocked):
        around = [pixels[border + offset] for offset in offsets]
        count = sum(side.astype(np.uint8) for side in around)
        turns = sum((~side & following).astype(np.uint8) for side, following in zip(around, around[1:] + around[:1]))
        remove = (count >= 2) & (count <= 6) & (turns == 1)
        for first, second, third in blocked:
            remove &= ~(around[first] & around[second] & around[third])
        if not remove.any():
            return border, False
        # All four pixels of an isolated 2x2 mark are eligible at once.
        # Keep its top-left pixel so an existing mark leaves a visible dot.
        corners = border[remove & (count == 3)]
        eligible[corners] = True
        squares = corners[eligible[corners + 1] & eligible[corners + stride] & eligible[corners + stride + 1]]
        eligible[corners] = False
        removed = border[remove]
        pixels[removed] = False
        pixels[squares] = True
        exposed = [border[pixels[border]]]
        for offset in offsets:
            found = removed + offset
            found = found[pixels[found] & ~listed[found]]
            listed[found] = True
            exposed.append(found)
        return np.concatenate(exposed), True

    for _ in range(max_iterations):
        border, first = thin(border, ((0, 2, 4), (2, 4, 6)))
        border, second = thin(border, ((0, 2, 6), (0, 4, 6)))
        if not (first or second):
            break
    else:
        raise ValueError("Linework thinning did not converge; use simpler artwork or drop --svg-linework.")
    return padded[1:-1, 1:-1]


def _neighbors(point, foreground):
    """Return 8-connected skeleton neighbors in stable clockwise order."""
    y, x = point
    height, width = foreground.shape
    found = []
    for dy, dx in (
        (-1, 0), (-1, 1), (0, 1), (1, 1),
        (1, 0), (1, -1), (0, -1), (-1, -1),
    ):
        ny, nx = y + dy, x + dx
        if 0 <= ny < height and 0 <= nx < width and foreground[ny, nx]:
            found.append((ny, nx))
    return found


def _edge_key(first, second):
    return tuple(sorted((first, second)))


def trace_skeleton(foreground, *, max_paths=MAX_LINEWORK_PATHS, max_points=MAX_LINEWORK_POINTS):
    """Trace a skeleton into pixel-center polylines, preserving branch points."""
    if foreground.ndim != 2 or foreground.dtype != bool:
        raise ValueError("foreground must be a two-dimensional boolean array.")
    if any(type(value) is not int or value < 1 for value in (max_paths, max_points)):
        raise ValueError('Linework path and point limits must be positive integers.')
    if int(np.count_nonzero(foreground)) > max_points:
        raise ValueError(f'Linework exceeds the {max_points:,} foreground point limit; use simpler artwork.')
    points = set(map(tuple, np.argwhere(foreground)))
    if not points:
        return []
    adjacency = {point: _neighbors(point, foreground) for point in points}
    nodes = {point for point, neighbors in adjacency.items() if len(neighbors) != 2}
    visited = set()
    paths = []

    def add_path(path):
        if len(paths) >= max_paths:
            raise ValueError(
                f'Linework has too many paths (limit {max_paths:,}); dot, halftone or textured '
                'art cannot be traced usefully. Use clean line art, --render-mode silhouette, '
                '--denoise, or drop --svg-linework.'
            )
        paths.append(path)

    def trace(first, second):
        path = [first, second]
        previous, current = first, second
        visited.add(_edge_key(previous, current))
        while current not in nodes:
            options = [candidate for candidate in adjacency[current] if candidate != previous]
            if not options:
                break
            following = next((candidate for candidate in options if _edge_key(current, candidate) not in visited), None)
            if following is None:
                break
            visited.add(_edge_key(current, following))
            path.append(following)
            previous, current = current, following
        return path

    for node in sorted(nodes):
        if not adjacency[node]:
            add_path([node])
            continue
        for neighbor in adjacency[node]:
            if _edge_key(node, neighbor) not in visited:
                add_path(trace(node, neighbor))

    # A closed loop has no endpoint or junction. Trace one remaining edge per loop.
    for point in sorted(points):
        for neighbor in adjacency[point]:
            if _edge_key(point, neighbor) not in visited:
                path = trace(point, neighbor)
                if path[-1] != point:
                    path.append(point)
                add_path(path)
    return paths


def _path_d(points):
    """Encode pixel-center coordinates as a compact SVG polyline path."""
    if len(points) == 1:
        y, x = points[0]
        # A bare moveto draws nothing; a zero-length segment with round caps draws a dot.
        return f"M {x + 0.5:.3f} {y + 0.5:.3f} L {x + 0.5:.3f} {y + 0.5:.3f}"
    commands = [f"M {points[0][1] + 0.5:.3f} {points[0][0] + 0.5:.3f}"]
    commands.extend(f"L {x + 0.5:.3f} {y + 0.5:.3f}" for y, x in points[1:])
    return " ".join(commands)


def render_centerline_svg(image, *, source_label=None, max_paths=MAX_LINEWORK_PATHS):
    """Return a vector linework SVG aligned to the input pixel canvas."""
    width, height = image.size
    skeleton = skeletonize(image)
    paths = trace_skeleton(skeleton, max_paths=max_paths)
    label = INVALID_XML_CHAR.sub("\ufffd", source_label or "final binary artwork mask")
    label = html.escape(label, quote=True)
    body = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width / 300:.6f}in" height="{height / 300:.6f}in" '
        f'viewBox="0 0 {width} {height}" data-source="{label}" '
        'data-role="centerline-style-linework">',
        '  <title>Centerline-style vector linework; inspect before use.</title>',
        '  <g fill="none" stroke="#000000" stroke-width="1" '
        'stroke-linecap="round" stroke-linejoin="round">',
    ]
    body.extend(f'    <path d="{_path_d(path)}" />' for path in paths)
    body.extend(('  </g>', '</svg>', ''))
    return "\n".join(body)
