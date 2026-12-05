"""Wall-rooted sphere growth. The analytical volume uses pairwise inclusion-exclusion."""

from collections import defaultdict
from itertools import product
from math import cos, sin, sqrt, pi, floor, dist, prod, isfinite
from .packing import Config, Packing, NOZZLE, Sphere
from .prng import Mulberry32


def volume(r: float) -> float:
    return 4 * pi * r**3 / 3


def lens(R: float, r: float, d: float) -> float:
    """Intersection volume, including coincident and tangent cases."""
    if d >= R + r:
        return 0.0
    if d <= abs(R - r):
        return volume(min(R, r))
    return (
        pi * (R + r - d) ** 2 * (d * d + 2 * d * (R + r) - 3 * (R - r) ** 2) / (12 * d)
    )


def neck(R: float, r: float, d: float) -> float:
    if not abs(R - r) < d < R + r:
        return 0.0
    return sqrt(max(0.0, ((R + r) ** 2 - d * d) * (d * d - (R - r) ** 2))) / d


def cap(r: float, h: float) -> float:
    return pi * h * h * (3 * r - h) / 3


def distance_for(R: float, r: float, f: float) -> float:
    lo, hi = abs(R - r), R + r
    target = f * volume(min(R, r))
    for _ in range(32):
        mid = (lo + hi) / 2
        if lens(R, r, mid) > target:
            lo = mid
        else:
            hi = mid
    return hi


def cap_height(r: float, f: float) -> float:
    lo, hi = 0.0, 2 * r
    for _ in range(32):
        mid = (lo + hi) / 2
        if cap(r, mid) < f * volume(r):
            lo = mid
        else:
            hi = mid
    return lo


class Grid:
    def __init__(self, size: float):
        self.size = size
        self.cells = defaultdict(list)

    def add(self, s: Sphere, i: int) -> None:
        self.cells[tuple(floor(t / self.size) for t in s[:3])].append(i)

    def near(self, s: Sphere):
        ranges = [
            range(
                floor((t - s[3] - self.size) / self.size),
                floor((t + s[3] + self.size) / self.size) + 1,
            )
            for t in s[:3]
        ]
        for k in product(*ranges):
            yield from self.cells.get(k, ())


def validate(c: Config) -> None:
    if c.boundary:
        raise ValueError(
            "Anchored growth requires planar box walls. Use --mode stones_void for STL boundaries."
        )
    if not (
        0 < c.class_ratio < 1
        and 0 < c.target_solid_fraction <= 1
        and 0 <= c.overlap_min <= c.overlap_mode <= c.overlap_max <= 1
        and 0 <= c.radius_noise < 1
        and 0 <= c.shape_noise < 1
        and 0 <= c.anchor_fraction <= 1
        and 0 < c.large_stone_threshold <= 1
        and isfinite(c.neck_min)
        and c.neck_min >= NOZZLE
        and type(c.candidates) == int
        and c.candidates > 0
        and c.floating_stones in ("remove", "warn")
    ):
        raise ValueError("Invalid solid growth parameters")
    if min(c.wall_side_mm, c.wall_floor_mm) < NOZZLE or not (
        c.wall_top_mm == 0 or c.wall_top_mm >= NOZZLE
    ):
        raise ValueError("Printable floor and side walls are required; top may be open")
    if (
        not all(isfinite(v) for v in (c.wall_side_mm, c.wall_floor_mm, c.wall_top_mm))
        or 2 * c.wall_side_mm >= min(c.dims[:2])
        or c.wall_floor_mm + c.wall_top_mm >= c.box_z
    ):
        raise ValueError("Walls leave no open interior")


def planes(c: Config):
    """(axis, inward sign, inner face position); floor first."""
    s = c.wall_side_mm
    return [
        (2, 1, c.wall_floor_mm),
        (0, 1, s),
        (0, -1, c.box_x - s),
        (1, 1, s),
        (1, -1, c.box_y - s),
    ] + ([(2, -1, c.box_z - c.wall_top_mm)] if c.wall_top_mm else [])


def contacts(s, stones, grid, faces):
    """Yield (neighbor ID or negative face ID, overlap, patch diameter, below)."""
    r = s[3]
    for i, (axis, sign, pos) in enumerate(faces):
        h = r - sign * (s[axis] - pos)
        if h > 0:
            h = min(h, 2 * r)
            yield -1 - i, cap(r, h), 2 * sqrt(max(0.0, h * (2 * r - h))), i == 0
    for i in grid.near(s):
        other = stones[i]
        d = dist(s[:3], other[:3])
        if d < r + other[3]:
            yield i, lens(r, other[3], d), neck(r, other[3], d), other[2] < s[2]


def graph(c, stones):
    """Rebuild geometric contacts independently of the parent tree."""
    grid = Grid(c.r_max * (1 + c.radius_noise))
    edges = [set() for _ in range(len(stones) + 1)]
    anchored = [False] * len(stones)
    support = set()
    overlaps = []
    necks = []
    loss = 0.0
    for i, s in enumerate(stones):
        for j, v, n, below in contacts(s, stones, grid, planes(c)):
            loss += v
            overlaps.append(v / volume(min(s[3], stones[j][3]) if j >= 0 else s[3]))
            necks.append(n)
            if n + 1e-8 < c.neck_min:
                continue
            node = j if j >= 0 else len(stones)
            edges[i].add(node)
            edges[node].add(i)
            if j < 0:
                anchored[i] = True
            if below:
                support.add(i)
            elif j >= 0 and s[2] < stones[j][2]:
                support.add(j)
        grid.add(s, i)
    unseen = set(range(len(edges)))

    def visit(start):
        stack = [start]
        unseen.remove(start)
        while stack:
            for j in edges[stack.pop()] & unseen:
                unseen.remove(j)
                stack.append(j)

    visit(len(stones))
    floating = sorted(unseen)
    components = 1
    while unseen:
        visit(next(iter(unseen)))
        components += 1
    return anchored, floating, components, support, overlaps, necks, loss


def grow(c: Config) -> Packing:
    if c.max_spheres == -1:
        from dataclasses import replace

        c = replace(c, max_spheres=3000)
    validate(c)
    rng = Mulberry32(c.seed)
    stones = []
    parents = []
    grid = Grid(c.r_max * (1 + c.radius_noise))
    faces = planes(c)
    side = c.wall_side_mm
    box = prod(c.dims)
    walls = box - (c.box_x - 2 * side) * (c.box_y - 2 * side) * (
        c.box_z - c.wall_floor_mm - c.wall_top_mm
    )
    estimated = walls
    large = anchored_large = 0
    log = []

    def pick(n):
        return int(rng.random() * n)

    def triangular():
        lo, hi, mode = c.overlap_min, c.overlap_max, c.overlap_mode
        u = rng.random() * (hi - lo)
        return (
            lo + sqrt(u * (mode - lo))
            if u < mode - lo
            else hi - sqrt(max(0.0, hi - lo - u) * (hi - mode))
        )

    def propose(r, anchor):
        f = triangular()
        a = c.neck_min / 2
        if r < a:
            return None
        if anchor:
            face_id = pick(5)
            axis, sign, pos = faces[face_id]
            h = cap_height(r, f)
            minimum = r - sqrt(max(0.0, r * r - a * a))
            h = max(h, minimum)
            xyz = [rng.random() * d for d in c.dims]
            xyz[axis] = pos + sign * (r - h)
            parent = -1
        else:
            parent = pick(len(stones))
            other = stones[parent]
            R = other[3]
            if R < a:
                return None
            d = min(distance_for(R, r, f), sqrt(R * R - a * a) + sqrt(r * r - a * a))
            u = 2 * rng.random() - 1
            phi = 2 * pi * rng.random()
            sine = sqrt(max(0.0, 1 - u * u))
            xyz = [
                v + d * w for v, w in zip(other, (sine * cos(phi), sine * sin(phi), u))
            ]
        if any(v < 0 or v > dim for v, dim in zip(xyz, c.dims)):
            return None
        s = (*xyz, r)
        count = 0
        wall_valid = False
        root = False
        loss = cap(r, max(0.0, xyz[2] + r - c.box_z)) if not c.wall_top_mm else 0.0
        for j, v, n, _ in contacts(s, stones, grid, faces):
            if v > (c.overlap_max + 1e-10) * volume(
                min(stones[j][3], r) if j >= 0 else r
            ):
                return None
            loss += v
            if n + 1e-8 >= c.neck_min:
                count += 1
                wall_valid |= j < 0
                root |= j == parent if parent >= 0 else j == -1 - face_id
        if root:
            return (count, s, parent, wall_valid, volume(r) - loss)
        return None

    radius = c.r_max
    while True:
        misses = n = 0
        while (
            misses < c.failures
            and estimated / box < c.target_solid_fraction
            and len(stones) < c.max_spheres
        ):
            r = max(NOZZLE / 2, radius * (1 + (2 * rng.random() - 1) * c.radius_noise))
            big = r >= c.large_stone_threshold * c.r_max
            anchor = not stones or (
                big and anchored_large + 1e-12 < c.anchor_fraction * (large + 1)
            )
            best = None
            ties = 0
            for _ in range(1 if anchor else c.candidates):
                cand = propose(r, anchor)
                if cand is None:
                    misses += 1
                    if misses >= c.failures:
                        break
                    continue
                misses = 0
                if best is None or cand[0] > best[0]:
                    best = cand
                    ties = 1
                elif cand[0] == best[0]:
                    ties += 1
                    if pick(ties) == 0:
                        best = cand
            if best is None:
                continue
            _, s, parent, anch, increment = best
            grid.add(s, len(stones))
            stones.append(s)
            parents.append(parent)
            estimated += increment
            large += big
            anchored_large += int(big and anch)
            n += 1
        reason = (
            "estimate reached target"
            if estimated / box >= c.target_solid_fraction
            else "stone budget"
            if len(stones) >= c.max_spheres
            else "consecutive failures"
        )
        log.append(dict(radius=radius, placed=n, stop=reason))
        if reason != "consecutive failures" or radius == c.r_min:
            break
        radius = max(c.r_min, radius * c.class_ratio)
    anchored, missing, components, support, fs, ns, loss = graph(c, stones)
    removed = 0
    if missing and c.floating_stones == "remove":
        skip = set(missing)
        keep = [i for i in range(len(stones)) if i not in skip]
        remap = {old: new for new, old in enumerate(keep)}
        parents = [remap.get(parents[i], -1) for i in keep]
        stones = [stones[i] for i in keep]
        removed = len(skip)
        anchored, _, components, support, fs, ns, loss = graph(c, stones)
    stone_vol = sum(volume(s[3]) for s in stones)
    roof_loss = (
        sum(cap(r, max(0.0, z + r - c.box_z)) for _, _, z, r in stones)
        if not c.wall_top_mm
        else 0.0
    )
    estimated = walls + stone_vol - loss - roof_loss
    big = [i for i, s in enumerate(stones) if s[3] >= c.large_stone_threshold * c.r_max]
    warnings = [
        "Side-wall-only attachments can sag; supports trapped inside pores cannot be removed."
    ]
    if missing:
        warnings.append(
            f"{len(missing)} stones unreachable from walls ({c.floating_stones})."
        )
    if any(n < NOZZLE for n in ns):
        warnings.append("Incidental necks below nozzle line width.")
    if any(s[3] > 5 for s in stones):
        warnings.append("Diameter above 10 mm: TPU overhang risk.")
    if len(stones) >= 3000:
        warnings.append("Large sphere count: mesh may be expensive.")
    if estimated / box < c.target_solid_fraction:
        warnings.append("Packing estimate below target.")
    return Packing(
        c,
        stones,
        dict(
            seed=c.seed,
            sphere_count=len(stones),
            expected_material_fraction=estimated / box,
            estimated_solid_volume_mm3=estimated,
            boundary_volume_mm3=box,
            target_solid_fraction=c.target_solid_fraction,
            target_reached=None,
            class_log=log,
            graph_components=components,
            unreachable_ids_before_removal=missing,
            stones_removed=removed,
            anchored_large_fraction=sum(anchored[i] for i in big) / len(big)
            if big
            else None,
            supported_percent=100 * len(support) / len(stones) if stones else 0.0,
            mean_overlap_fraction=sum(fs) / len(fs) if fs else 0.0,
            max_overlap_fraction=max(fs, default=0.0),
            mean_neck_diameter_mm=sum(ns) / len(ns) if ns else 0.0,
            volume_weighted_diameter_mm=sum(2 * s[3] * volume(s[3]) for s in stones)
            / stone_vol
            if stones
            else 0.0,
            warnings=warnings,
        ),
        parents,
        anchored,
    )
