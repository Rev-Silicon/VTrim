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
