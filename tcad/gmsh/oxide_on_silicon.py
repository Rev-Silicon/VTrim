"""Generate a small 2D oxide-on-silicon stack mesh with the official gmsh Python API.

Lengths are in cm (the DEVSIM convention). Physical groups: surfaces `silicon`, `oxide`; lines
`body_contact` (silicon bottom), `gate_contact` (oxide top), `si_ox_interface`. Side walls are
left unnamed (natural zero-normal-field boundary). `gmsh` is imported inside the function so a
missing install reports `unavailable`. Output is MSH 2.2 ASCII, which DEVSIM's reader accepts.
"""

from __future__ import annotations

import math
from pathlib import Path


def gmsh_status() -> tuple[bool, str]:
    """(available, version or reason). Never raises."""
    try:
        import gmsh

        return True, str(gmsh.__version__)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def build_stack_mesh(
    out_file: Path,
    width_cm: float = 1.0e-5,
    t_si_cm: float = 1.0e-6,
    t_ox_cm: float = 2.0e-7,
    mesh_size_cm: float = 1.0e-7,
) -> Path:
    """Write the .msh file to `out_file` (the caller injects the path) and return it."""
    import gmsh

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
        gmsh.option.setNumber("Mesh.Binary", 0)
        gmsh.model.add("oxide_on_silicon")
        g = gmsh.model.geo
        lc = mesh_size_cm
        p1 = g.addPoint(0.0, 0.0, 0.0, lc)
        p2 = g.addPoint(width_cm, 0.0, 0.0, lc)
        p3 = g.addPoint(width_cm, t_si_cm, 0.0, lc)
        p4 = g.addPoint(0.0, t_si_cm, 0.0, lc)
        p5 = g.addPoint(width_cm, t_si_cm + t_ox_cm, 0.0, lc)
        p6 = g.addPoint(0.0, t_si_cm + t_ox_cm, 0.0, lc)
        l_bot, l_r1 = g.addLine(p1, p2), g.addLine(p2, p3)
        l_int, l_l1 = g.addLine(p3, p4), g.addLine(p4, p1)
        l_r2, l_top, l_l2 = g.addLine(p3, p5), g.addLine(p5, p6), g.addLine(p6, p4)
        s_si = g.addPlaneSurface([g.addCurveLoop([l_bot, l_r1, l_int, l_l1])])
        s_ox = g.addPlaneSurface([g.addCurveLoop([-l_int, l_r2, l_top, l_l2])])
        g.synchronize()
        pg = gmsh.model.addPhysicalGroup
        for dim, tags, name in (
            (2, [s_si], "silicon"),
            (2, [s_ox], "oxide"),
            (1, [l_bot], "body_contact"),
            (1, [l_top], "gate_contact"),
            (1, [l_int], "si_ox_interface"),
        ):
            gmsh.model.setPhysicalName(dim, pg(dim, tags), name)
        gmsh.model.mesh.generate(2)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        gmsh.write(str(out_file))
    finally:
        gmsh.finalize()
    return out_file


def build_structured_stack_mesh(
    out_file: Path,
    width_cm: float = 1.0e-5,
    t_si_cm: float = 1.0e-6,
    t_ox_cm: float = 2.0e-7,
    mesh_size_cm: float = 1.0e-7,
) -> Path:
    """Same stack and physical groups as `build_stack_mesh`, but transfinite right triangles.

    Control case for the mesh study: every angle is <= 90 degrees, so the Voronoi dual used by
    the finite-volume scheme is well centred. Cell counts are round(length / mesh_size_cm) per
    direction (at least one in the oxide).
    """
    import gmsh

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
        gmsh.option.setNumber("Mesh.Binary", 0)
        gmsh.model.add("oxide_on_silicon_structured")
        g = gmsh.model.geo
        pts = [(0.0, 0.0), (width_cm, 0.0), (width_cm, t_si_cm), (0.0, t_si_cm)]
        pts += [(width_cm, t_si_cm + t_ox_cm), (0.0, t_si_cm + t_ox_cm)]
        p = [g.addPoint(x, y, 0.0) for x, y in pts]
        l_bot, l_r1 = g.addLine(p[0], p[1]), g.addLine(p[1], p[2])
        l_int, l_l1 = g.addLine(p[2], p[3]), g.addLine(p[3], p[0])
        l_r2, l_top, l_l2 = g.addLine(p[2], p[4]), g.addLine(p[4], p[5]), g.addLine(p[5], p[3])
        nx = round(width_cm / mesh_size_cm)
        ns = round(t_si_cm / mesh_size_cm)
        no = max(1, round(t_ox_cm / mesh_size_cm))
        for line, cells in (
            (l_bot, nx),
            (l_int, nx),
            (l_top, nx),
            (l_r1, ns),
            (l_l1, ns),
            (l_r2, no),
            (l_l2, no),
        ):
            g.mesh.setTransfiniteCurve(line, cells + 1)
        s_si = g.addPlaneSurface([g.addCurveLoop([l_bot, l_r1, l_int, l_l1])])
        s_ox = g.addPlaneSurface([g.addCurveLoop([-l_int, l_r2, l_top, l_l2])])
        g.mesh.setTransfiniteSurface(s_si)
        g.mesh.setTransfiniteSurface(s_ox)
        g.synchronize()
        pg = gmsh.model.addPhysicalGroup
        for dim, tags, name in (
            (2, [s_si], "silicon"),
            (2, [s_ox], "oxide"),
            (1, [l_bot], "body_contact"),
            (1, [l_top], "gate_contact"),
            (1, [l_int], "si_ox_interface"),
        ):
            gmsh.model.setPhysicalName(dim, pg(dim, tags), name)
        gmsh.model.mesh.generate(2)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        gmsh.write(str(out_file))
    finally:
        gmsh.finalize()
    return out_file


def _mesh_sections(msh_file: Path) -> dict[str, list[str]]:
    """Read the three required sections and check section boundaries."""
    required = {"$MeshFormat", "$Nodes", "$Elements"}
    sections: dict[str, list[str]] = {}
    lines = iter(line.strip() for line in msh_file.read_text(encoding="utf-8").splitlines())
    for section in lines:
        if not section:
            continue
        if not section.startswith("$") or section.startswith("$End"):
            raise ValueError(f"expected an MSH section, got {section!r}")
        if section in sections:
            raise ValueError(f"duplicate {section} section")
        rows: list[str] = []
        end = f"$End{section[1:]}"
        for line in lines:
            if line == end:
                break
            if line.startswith("$"):
                raise ValueError(f"missing {end} before {line}")
            if section in required:
                rows.append(line)
        else:
            raise ValueError(f"missing {end}")
        if section in required:
            sections[section] = rows
    if missing := required.difference(sections):
        raise ValueError(f"missing MSH section(s): {', '.join(sorted(missing))}")
    return sections


def _counted_mesh_rows(section: str, rows: list[str]) -> list[str]:
    count = rows[0].split() if rows else []
    if len(count) != 1 or not count[0].isdecimal():
        raise ValueError(f"invalid {section} count")
    if int(count[0]) != len(rows) - 1:
        raise ValueError(f"{section} count does not match the number of rows")
    return rows[1:]


def _triangle_max_angle(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], element: int
) -> float:
    # Map the parsed binary coordinates to a common integer grid. Every denominator
    # is a power of two. Integer products preserve nonzero area across mixed scales.
    ratios = [value.as_integer_ratio() for point in (a, b, c) for value in point]
    denominator = max(divisor for _, divisor in ratios)
    ax, ay, bx, by, cx, cy = (value * (denominator // divisor) for value, divisor in ratios)
    ux, uy = bx - ax, by - ay
    vx, vy = cx - ax, cy - ay
    cross = abs(ux * vy - uy * vx)
    if cross == 0:
        raise ValueError(f"zero-area triangle in element {element}")

    # All three angles have the same absolute cross product. The smallest dot
    # product gives the largest angle. Bound the ratios before converting to float.
    dot = ux * vx + uy * vy
    min_dot = min(dot, ux * ux + uy * uy - dot, vx * vx + vy * vy - dot)
    scale = max(cross, abs(min_dot))
    return math.degrees(math.atan2(cross / scale, min_dot / scale))


def mesh_quality(msh_file: Path) -> dict[str, float]:
    """Node count, triangle count, largest angle (deg) and number of obtuse triangles.

    Supports XY-planar MSH 2.2 ASCII meshes with first-order triangles and point/line
    boundaries. Raises ValueError for malformed sections or unsupported geometry.
    A triangle is counted obtuse if its largest angle exceeds 90 deg by more than 1e-6 deg.
    This is an obtuse-angle check only. It is not a Delaunay (empty-circumcircle) check:
    a mesh can have no obtuse triangle and still violate the Delaunay criterion, and the
    reverse. Quadrilateral elements (type 3) are rejected.
    """
    sections = _mesh_sections(msh_file)
    header = sections["$MeshFormat"]
    if len(header) != 1 or header[0].split() != ["2.2", "0", "8"]:
        raise ValueError("expected MSH 2.2 ASCII format with 8-byte coordinates")
    xy: dict[int, tuple[float, float]] = {}
    positions: set[tuple[float, float]] = set()
    plane_z: float | None = None
    for row in _counted_mesh_rows("$Nodes", sections["$Nodes"]):
        tokens = row.split()
        if len(tokens) != 4:
            raise ValueError(f"invalid node record: {row!r}")
        try:
            node = int(tokens[0])
            x, y, z = map(float, tokens[1:])
        except ValueError as exc:
            raise ValueError(f"invalid node record: {row!r}") from exc
        if node <= 0 or not all(map(math.isfinite, (x, y, z))):
            raise ValueError(f"invalid node ID or nonfinite coordinates: {row!r}")
        if node in xy or (x, y) in positions:
            raise ValueError(f"duplicate node ID or coordinates: {row!r}")
        if plane_z is not None and z != plane_z:
            raise ValueError("mesh nodes must lie in one XY plane")
        plane_z = z
        xy[node] = (x, y)
        positions.add((x, y))

    element_ids: set[int] = set()
    triangles: set[tuple[int, ...]] = set()
    max_angle, n_obtuse = 0.0, 0
    node_counts = {1: 2, 2: 3, 15: 1}  # first-order lines, triangles and points
    for row in _counted_mesh_rows("$Elements", sections["$Elements"]):
        try:
            element, element_type, n_tags, *values = map(int, row.split())
        except ValueError as exc:
            raise ValueError(f"invalid element record: {row!r}") from exc
        if element <= 0 or element in element_ids or not 0 <= n_tags < len(values):
            raise ValueError(f"invalid element ID or tag count: {row!r}")
        expected_nodes = node_counts.get(element_type)
        if expected_nodes is None:
            raise ValueError(
                f"unsupported element type {element_type} in element {element}: "
                "use linear triangles with first-order point and line boundaries"
            )
        element_ids.add(element)
        ids = values[n_tags:]
        if len(ids) != expected_nodes or any(node not in xy for node in ids):
            raise ValueError(f"invalid node connectivity for element {element}")
        if element_type != 2:
            continue
        face = tuple(sorted(ids))
        if len(set(ids)) != 3 or face in triangles:
            raise ValueError(f"duplicate triangle or vertex in element {element}")
        triangles.add(face)
        worst = _triangle_max_angle(xy[ids[0]], xy[ids[1]], xy[ids[2]], element)
        max_angle = max(max_angle, worst)
        n_obtuse += worst > 90.0 + 1e-6
    if not triangles:
        raise ValueError("mesh contains no first-order triangles")
    return {
        "n_nodes": float(len(xy)),
        "n_triangles": float(len(triangles)),
        "max_angle_deg": max_angle,
        "n_obtuse": float(n_obtuse),
    }
