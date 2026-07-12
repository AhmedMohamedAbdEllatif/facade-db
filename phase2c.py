"""
Facade AI - Phase 2 machining (robust: fuse all cutters, single fuzzy cut).
Usage: python3 phase2c.py [project.json | bom.json]
"""
import json, os, sys, math
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from engine import generate_bom
import stp_kernel as K
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.TopoDS import TopoDS_Compound
from OCP.BRep import BRep_Builder
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from OCP.BRepCheck import BRepCheck_Analyzer

RULES = json.load(open(os.path.join(BASE, "machining_rules.json")))
TEMPLATE_MAP = {"FM158": "FM158-7001_4.stp", "SP077": "SP0077-7002_8.stp"}
MODULE = 52


def vol(s):
    p = GProp_GProps(); BRepGProp.VolumeProperties_s(s, p); return p.Mass()


def cutter(axis, length_pos, face, along_pos, dia, bb):
    xmin, ymin, zmin, xmax, ymax, zmax = bb
    mins = [xmin, ymin, zmin]; maxs = [xmax, ymax, zmax]
    fmap = {"+x": (0, 1), "-x": (0, -1), "+y": (1, 1), "-y": (1, -1), "+z": (2, 1), "-z": (2, -1)}
    fa, sgn = fmap[face]
    oth = ({0, 1, 2} - {axis, fa}).pop()
    pos = [0.0, 0.0, 0.0]
    pos[axis] = mins[axis] + length_pos
    pos[oth] = (mins[oth] + along_pos) if along_pos is not None else (mins[oth] + maxs[oth]) / 2
    pos[fa] = (maxs[fa] if sgn > 0 else mins[fa]) + sgn * 3   # start 3mm outside the face
    depth = (maxs[fa] - mins[fa]) + 12
    d = gp_Dir(*[(-sgn if i == fa else 0.0) for i in range(3)])
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*pos), d), dia / 2.0, depth).Shape()


def apply_cuts(shape, cutters):
    if not cutters:
        return shape
    # fuse all cutters into one tool
    tool = cutters[0]
    for c in cutters[1:]:
        tool = BRepAlgoAPI_Fuse(tool, c).Shape()
    op = BRepAlgoAPI_Cut(shape, tool)
    op.SetFuzzyValue(0.01)
    op.Build()
    res = op.Shape()
    return res if (not res.IsNull() and vol(res) > 0.5 * vol(shape)) else shape


def toggle_points(side_len, d, edge=100):
    n = max(2, math.ceil((side_len - 2 * edge) / d) + 1)
    step = (side_len - 2 * edge) / (n - 1)
    return [edge + i * step for i in range(n)]


def axes_of(bb, axis):
    dims = [bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]]
    tvs = [i for i in range(3) if i != axis]
    big = tvs[0] if dims[tvs[0]] >= dims[tvs[1]] else tvs[1]
    small = tvs[1] if big == tvs[0] else tvs[0]
    return big, small, dims


def mullion_cutters(bb, axis, levels, side, reinforced):
    em = RULES["mullion_connector"]["EM017"]
    dia = em["dia_reinforced_mm"] if reinforced else em["dia_mm"]
    depth_axis, face_axis, _ = axes_of(bb, axis)
    fa_name = {0: ("+x", "-x"), 1: ("+y", "-y"), 2: ("+z", "-z")}[face_axis]
    faces = {"RIGHT": [fa_name[0]], "LEFT": [fa_name[1]], "BOTH": list(fa_name)}[side]
    cs = []
    for lvl in levels:
        for f in faces:
            for off in em["depth_offsets_mm"]:
                cs.append(cutter(axis, lvl, f, off, dia, bb))
    return cs


def transom_cutters(bb, axis, L0, glass_w, d):
    big, small, dims = axes_of(bb, axis)       # big=front(nose), small=height
    front_face = {0: "+x", 1: "+y", 2: "+z"}[big]
    height_len = dims[small]
    te = RULES["transom_end"]; tg = RULES["toggle_fix"]
    cs = []
    for end_pos in (te["from_end_mm"], L0 - te["from_end_mm"]):
        for ht in te["heights_from_top_mm"]:
            cs.append(cutter(axis, end_pos, front_face, height_len - ht, te["dia_mm"], bb))
    for p in toggle_points(glass_w, d, tg["edge_min_mm"]):
        cs.append(cutter(axis, p, front_face, None, tg["dia_mm"], bb))
    return cs


def levels_of(cfg):
    ys = [0]
    for r in cfg["rows_mm"]:
        ys.append(ys[-1] + r)
    H = cfg["mullion_length_mm"]
    return [26] + ys[1:-1] + [H - 26]


def main(cfg_path=None):
    if cfg_path:
        d0 = json.load(open(cfg_path)); cfg = d0.get("inputs", d0)
    else:
        cfg = {"project": "HARBOUR LIGHTS (demo)", "series": "MX Toggle (Geode)",
               "infill_mm": 30, "glazing": "double", "mullion": "FM158", "transom": "SP077",
               "mullion_length_mm": 3128, "bays_mm": [975, 975, 1200, 1200],
               "rows_mm": [1000, 1128, 1000], "wind_pressure_pa": 1800, "steel_reinforcement": "60x40x4"}
    bom = generate_bom(cfg)
    proj = (cfg.get("project") or "facade").replace(" ", "_").replace("(", "").replace(")", "")
    outdir = os.path.join(BASE, "output", proj, "stp_machined")
    os.makedirs(outdir, exist_ok=True)
    reinforced = cfg.get("steel_reinforcement", "None") not in (None, "None", "")
    d_gov = bom["derived"]["toggle_spacing_d_governing_mm"]
    levels = levels_of(cfg)
    tdir = os.path.join(BASE, "stp-templates")
    report = []

    for m in [x for x in bom["members"] if x["name"].startswith("M")]:
        side = "BOTH"
        if "RIGHT" in m["machining"]: side = "RIGHT"
        elif "LEFT" in m["machining"]: side = "LEFT"
        sh = K.read_step(os.path.join(tdir, TEMPLATE_MAP[m["code"]]))
        sh, *_ = K.relength_midbar(sh, m["length_mm"])
        axis, L0, lo, hi, bb = K.axis_info(sh); v0 = vol(sh)
        cs = mullion_cutters(bb, axis, levels, side, reinforced)
        sh = apply_cuts(sh, cs)
        ok = BRepCheck_Analyzer(sh).IsValid()
        K.write_step(sh, os.path.join(outdir, f"{m['name']}_{m['code']}_{int(m['length_mm'])}.stp"))
        report.append((m["name"], m["code"], side, len(cs), v0 - vol(sh), ok))

    for t in [x for x in bom["members"] if x["name"].startswith("TR")]:
        glass_w = t["length_mm"] + MODULE - 22
        sh = K.read_step(os.path.join(tdir, TEMPLATE_MAP[t["code"]]))
        sh, *_ = K.relength_midbar(sh, t["length_mm"])
        axis, L0, lo, hi, bb = K.axis_info(sh); v0 = vol(sh)
        cs = transom_cutters(bb, axis, L0, glass_w, d_gov)
        sh = apply_cuts(sh, cs)
        ok = BRepCheck_Analyzer(sh).IsValid()
        K.write_step(sh, os.path.join(outdir, f"{t['name']}_{t['code']}_{int(t['length_mm'])}.stp"))
        report.append((t["name"], t["code"], "-", len(cs), v0 - vol(sh), ok))

    print(f"machined STP -> output/{proj}/stp_machined/  (reinforced={reinforced}, d={d_gov}mm)")
    print(f"{'mark':7s}{'code':8s}{'side':7s}{'holes':>6}{'vol_removed':>13}{'valid':>7}")
    for r in report:
        print(f"{r[0]:7s}{r[1]:8s}{r[2]:7s}{r[3]:6d}{r[4]:13.0f}{str(r[5]):>7}")
    return outdir


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
