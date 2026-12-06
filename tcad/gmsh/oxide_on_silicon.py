"""Generate a small 2D oxide-on-silicon stack mesh with the official gmsh Python API.

Lengths are in cm (the DEVSIM convention). Physical groups: surfaces `silicon`, `oxide`; lines
`body_contact` (silicon bottom), `gate_contact` (oxide top), `si_ox_interface`. Side walls are
left unnamed (natural zero-normal-field boundary). `gmsh` is imported inside the function so a
missing install reports `unavailable`. Output is MSH 2.2 ASCII, which DEVSIM's reader accepts.
"""

from __future__ import annotations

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


def mesh_quality(msh_file: Path) -> dict[str, float]:
    """Node count, triangle count, largest angle (deg) and number of obtuse triangles.

    Parses the MSH 2.2 ASCII file written above; no gmsh import needed. A triangle is counted
    obtuse if its largest angle exceeds 90 deg by more than 1e-6 deg.
    """
    import math

    lines = msh_file.read_text().split("\n")
    i = lines.index("$Nodes")
    n_nodes = int(lines[i + 1])
    xy: dict[int, tuple[float, float]] = {}
    for row in lines[i + 2 : i + 2 + n_nodes]:
        a = row.split()
        xy[int(a[0])] = (float(a[1]), float(a[2]))
    j = lines.index("$Elements")
    max_angle, n_obtuse, n_tri = 0.0, 0, 0
    for row in lines[j + 2 : j + 2 + int(lines[j + 1])]:
        a = row.split()
        if a[1] != "2":  # gmsh element type 2 = 3-node triangle
            continue
        n_tri += 1
        ids = [int(v) for v in a[3 + int(a[2]) :]]
        worst = 0.0
        for q in range(3):
            o, u, w = xy[ids[q]], xy[ids[(q + 1) % 3]], xy[ids[(q + 2) % 3]]
            ux, uy, wx, wy = u[0] - o[0], u[1] - o[1], w[0] - o[0], w[1] - o[1]
            cosang = (ux * wx + uy * wy) / math.hypot(ux, uy) / math.hypot(wx, wy)
            worst = max(worst, math.degrees(math.acos(max(-1.0, min(1.0, cosang)))))
        max_angle = max(max_angle, worst)
        n_obtuse += worst > 90.0 + 1e-6
    return {
        "n_nodes": float(n_nodes),
        "n_triangles": float(n_tri),
        "max_angle_deg": max_angle,
        "n_obtuse": float(n_obtuse),
    }
