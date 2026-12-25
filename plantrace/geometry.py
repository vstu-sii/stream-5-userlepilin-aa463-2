"""Integer pixel geometry. Label free space by unions of touching scanline runs."""

import numpy as np


def extreme(a, radius, axis, maximum):
    if not radius:
        return a
    x = a.swapaxes(0, axis)
    s = np.pad(x, ((radius + 1, radius), (0, 0)), mode="edge").cumsum(0, dtype=np.int32)
    k = 2 * radius + 1
    count = s[k:] - s[:-k]
    return (count > 0 if maximum else count == k).swapaxes(0, axis)


def morph(a, r, expand):
    return extreme(extreme(a, r, 1, expand), r, 0, expand)


def close(a, r):
    return morph(morph(a, r, True), r, False)


def regions(walls):
    free = np.pad(~walls, 1, constant_values=True)
    labels = np.zeros(free.shape, dtype=np.int32)
    parent = [0]

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    prev = []
    for y, row in enumerate(free):
        spans = (
            np.flatnonzero(np.diff(np.r_[False, row, False])).reshape(-1, 2).tolist()
        )
        curr = []
        j = 0
        for a, b in spans:
            while j < len(prev) and prev[j][1] <= a:
                j += 1
            idx = len(parent)
            parent.append(idx)
            k = j
            while k < len(prev) and prev[k][0] < b:
                other = root(prev[k][2])
                parent[max(idx, other)] = min(idx, other)
                idx = min(idx, other)
                k += 1
            labels[y, a:b] = idx
            curr.append((a, b, idx))
        prev = curr
    table = np.array([root(i) for i in range(len(parent))])
    out = table[labels[1:-1, 1:-1]]
    out[out == 1] = 0
    return out > 0, out


def envelope(mask, radius):
    # Reject narrow double-wall voids. Join nearby interior cells without
    # changing the actual strokes offered for export.
    inside, labels = regions(close(mask, radius))
    cores = morph(inside, 17, False)
    ids = np.unique(labels[cores])
    ids = ids[ids > 0]
    if not len(ids):
        return np.zeros_like(inside), 0, False
    rooms = np.isin(labels, ids)
    return join_rooms(rooms, labels, ids, 13)


def join_rooms(rooms, labels, ids, gap):
    padded = np.pad(rooms, 20)
    joined = close(padded, gap)
    _, groups = regions(~joined)
    sizes = np.bincount(groups.ravel())
    sizes[0] = 0
    dominant = sizes.argmax()
    hull = groups == dominant
    disconnected = (sizes > max(2000, sizes[dominant] * 0.1)).sum() > 1
    count = len(set(np.unique(labels[hull[20:-20, 20:-20]])) & set(ids))
    solid = hull | regions(hull)[0]
    return solid[20:-20, 20:-20], count, bool(disconnected)


def recover(mask):
    """Grow closed free-space cores back to the thin wall, ignoring tiny text holes."""
    padded = np.pad(mask, 20)
    _, labels = regions(morph(padded, 9, True))
    labels = labels[20:-20, 20:-20]
    ids = np.flatnonzero(np.bincount(labels.ravel()) > 12**2)
    ids = ids[ids != 0]
    if not len(ids):
        return np.zeros_like(mask), 0, False
    return join_rooms(morph(np.isin(labels, ids), 9, True), labels, ids, 18)


def iou(a, b):
    return float((a & b).sum() / max(1, (a | b).sum()))


def outline(a):
    """Trace exposed pixel edges, clockwise. Reject pinches and holes."""
    p = np.pad(a, 1)
    edges = {}
    for neighbor, x0, y0, dx, dy in (
        (p[:-2, 1:-1], 0, 0, 1, 0),
        (p[1:-1, 2:], 1, 0, 0, 1),
        (p[2:, 1:-1], 1, 1, -1, 0),
        (p[1:-1, :-2], 0, 1, 0, -1),
    ):
        y, x = np.where(a & ~neighbor)
        for i, j in zip((x + x0).tolist(), (y + y0).tolist()):
            if (i, j) in edges:
                return []
            edges[i, j] = i + dx, j + dy
    if not edges:
        return []
    start = pt = min(edges)
    path = []
    while pt in edges:
        path.append(pt)
        pt = edges.pop(pt)
    if edges or pt != start:
        return []
    return [
        b
        for a, b, c in zip(path[-1:] + path[:-1], path, path[1:] + path[:1])
        if not (a[0] == b[0] == c[0] or a[1] == b[1] == c[1])
    ]


def reconstruct(mask):
    fine = envelope(mask, 3)
    coarse = envelope(mask, 15)
    stability = iou(fine[0], coarse[0])
    # Only use a larger virtual closure if it recovers substantial space.
    use_coarse = coarse[0].sum() > 1.12 * fine[0].sum()
    footprint, cells, multiple = coarse if use_coarse else fine
    radius = 15 if use_coarse else 3
    # When most structural ink is still outside, try bridging a wider entrance.
    # This is virtual: never draw a sealed door in the exported wall mask.
    outside = (mask & ~morph(footprint, 28, True)).sum()
    if cells < 2 or (stability < 0.9 and outside > 0.25 * mask.sum()):
        wide, n, disconnected = envelope(mask, 21)
        if n >= 2 and wide.sum() > 1.20 * footprint.sum():
            stability = min(stability, iou(footprint, wide))
            footprint, cells, multiple = wide, n, disconnected
            radius = 21
    return footprint, dict(
        cells=cells,
        multiple=multiple,
        closure_px=2 * radius + 1,
        stability=round(stability, 4),
    )
