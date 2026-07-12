"""
Facade AI - Phase 2: real parametric machining (catalogue p.68 + OM004)
Self-contained: re-length each member (mid-bar) then drill the real hole
patterns, positioned in BOTH transverse axes. Writes machined STP + report.

Usage: python3 phase2.py [project.json | bom.json]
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
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp

RULES = json.load(open(os.path.join(BASE, "machining_rules.json")))
TEMPLATE_MAP = {"FM158": "FM158-7001_4.stp", "SP077": "SP0077-7002_8.stp",
                "FM093": "FM093-7000_200.stp", "SG043": "SG043-7005_16.stp"}
MODULE = 52


def _bbox(shape):
    bb = Bnd_Box(); BRepBndLib.Add_s(shape, bb)
    return bb.Get()


def vol(shape):
    p = GProp_GProps(); BRepGProp.VolumeProperties_s(shape, p); return p.Mass()


def drill_at(shape, axis, length_pos, face, along_pos, dia, bbox):
    """Drill one hole.
    axis: length axis (0/1/2). length_pos: mm from lo end along axis.
    face: '+x'/'-x'/'+y'/'-y'/'+z'/'-z' entry direction.
    along_pos: position in the remaining transverse axis, from its MIN (or None=center).
    """
    xmin, ymin, zmin, xmax, ymax, zmax = bbox
    mins = [xmin, ymin, zmin]; maxs = [xmax, ymax, zmax]
    fmap = {"+x": (0, 1), "-x": (0, -1), "+y": (1, 1), "-y": (1, -1),
            "+z": (2, 1), "-z": (2, -1)}
    fa, sgn = fmap[face]
    oth = ({0, 1, 2} - {axis, fa}).pop()
    pos = [0.0, 0.0, 0.0]
    pos[axis] = mins[axis] + length_pos
    pos[oth] = (mins[oth] + along_pos) if along_pos is not None else (mins[oth] + maxs[oth]) / 2
    start = maxs[fa] if sgn > 0 else mins[fa]
    pos[fa] = start
    depth = (maxs[fa] - mins[fa]) + 6
    d = gp_Dir(*[(-sgn if i == fa else 0) for i in range(3)])
    cutter = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*pos), d), dia / 2.0, depth).Shape()
    return BRepAlgoAPI_Cut(shape, cutter).Shape()


def toggle_points(side_len, d, edge=100):
    n = max(2, math.ceil((side_len - 2 * edge) / d) + 1)
    if n == 1:
        return [side_len / 2]
    step = (side_len - 2 * edge) / (n - 1)
    return [edge + i * step for i in range(n)]


def machine_mullion(shape, cfg, levels, side, reinforced):
    axis, L0, lo, hi, bbox = K.axis_info(shape)
    em = RULES["mullion_connector"]["EM017"]
    dia = em["dia_reinforced_mm"] if reinforced else em["dia_mm"]
    offsets = em["depth_offsets_mm"]          # across depth from interior face
    # depth axis = the transverse axis with the larger extent (140 vs 52-ish)
    xmin, ymin, zmin, xmax, ymax, zmax = bbox
    dims = [xmax - xmin, ymax - ymin, zmax - zmin]
    tvs = [i for i in range(3) if i != axis]
    depth_axis = tvs[0] if dims[tvs[0]] >= dims[tvs[1]] else tvs[1]
    face_axis = tvs[0] if depth_axis == tvs[1] else tvs[1]
    # entry faces (the two side faces along face_axis) per side
    fa_name = {0: ("+x", "-x"), 1: ("+y", "-y"), 2: ("+z", "-z")}[face_axis]
    faces = {"RIGHT": [fa_name[0]], "LEFT": [fa_name[1]], "BOTH": list(fa_name)}[side]
    n = 0
    for lvl in levels:
        lp = lvl  # axis_pos already mm from lo (levels measured from sill=0)
        for f in faces:
            for off in offsets:
                shape = drill_at(shape, axis, lp, f, off, dia, _bbox(shape))
                n += 1
    return shape, n


def machine_transom(shape, cfg, bay_glass_w, d):
    axis, L0, lo, hi, bbox = K.axis_info(shape)
    xmin, ymin, zmin, xmax, ymax, zmax = bbox
    dims = [xmax - xmin, ymax - ymin, zmax - zmin]
    tvs = [i for i in range(3) if i != axis]
    # 'height' face axis = smaller transverse (52); front nose = larger transverse
    height_axis = tvs[0] if dims[tvs[0]] <= dims[tvs[1]] else tvs[1]
    front_axis = tvs[0] if height_axis == tvs[1] else tvs[1]
    front_face = {0: "+x", 1: "+y", 2: "+z"}[front_axis]
    n = 0
    # end holes (OM004): 2 per end, dia 5.2, 30 from end, heights from top
    te = RULES["transom_end"]
    height_len = dims[height_axis]
    for end_pos in (te["from_end_mm"], L0 - te["from_end_mm"]):
        for ht in te["heights_from_top_mm"]:
            along = height_len - ht  # from top -> from min
            shape = drill_at(shape, axis, end_pos, front_face, along, te["dia_mm"], _bbox(shape))
            n += 1
    # toggle holes: 1 per toggle along the glass width, centred in height
    tg = RULES["toggle_fix"]
    for p in toggle_points(bay_glass_w, d, tg["edge_min_mm"]):
        shape = drill_at(shape, axis, p, front_face, None, tg["dia_mm"], _bbox(shape))
        n += 1
    return shape, n


def levels_of(cfg):
    ys = [0]
    for r in cfg["rows_mm"]:
        ys.append(ys[-1] + r)
    H = cfg["mullion_length_mm"]
    return [26] + ys[1:-1] + [H - 26]


def main(cfg_path=None):
    if cfg_path:
        d0 = json.load(open(cfg_path)); cfg = d0["inputs"] if "inputs" in d0 else d0
    else:
        cfg = {"project": "HARBOUR LIGHTS (demo)", "series": "MX Toggle (Geode)",
               "infill_mm": 30, "glazing": "double", "mullion": "FM158", "transom": "SP077",
               "mullion_length_mm": 3128, "bays_mm": [975, 975, 1200, 1200],
               "rows_mm": [1000, 1128, 1000], "wind_pressure_pa": 1800,
               "steel_reinforcement": "60x40x4"}
    bom = generate_bom(cfg)
    proj = (cfg.get("project") or "facade").replace(" ", "_").replace("(", "").replace(")", "")
    outdir = os.path.join(BASE, "output", proj, "stp_machined")
    os.makedirs(outdir, exist_ok=True)
    reinforced = cfg.get("steel_reinforcement", "None") not in (None, "None", "")
    d_gov = bom["derived"]["toggle_spacing_d_governing_mm"]
    levels = levels_of(cfg)

    report = []
    tdir = os.path.join(BASE, "stp-templates")

    # mullions
    for m in [x for x in bom["members"] if x["name"].startswith("M")]:
        side = "BOTH"
        if "RIGHT" in m["machining"]: side = "RIGHT"
        elif "LEFT" in m["machining"]: side = "LEFT"
        sh = K.read_step(os.path.join(tdir, TEMPLATE_MAP[m["code"]]))
        sh, _, _, _ = K.relength_midbar(sh, m["length_mm"])
        v0 = vol(sh)
        sh, n = machine_mullion(sh, cfg, levels, side, reinforced)
        fn = f"{m['name']}_{m['code']}_{int(m['length_mm'])}.stp"
        K.write_step(sh, os.path.join(outdir, fn))
        report.append((m["name"], m["code"], side, n, round((v0 - vol(sh)), 0), fn))

    # transoms (one per unique mark); glass width for that bay = length+52-22
    for t in [x for x in bom["members"] if x["name"].startswith("TR")]:
        glass_w = t["length_mm"] + MODULE - 22
        sh = K.read_step(os.path.join(tdir, TEMPLATE_MAP[t["code"]]))
        sh, _, _, _ = K.relength_midbar(sh, t["length_mm"])
        v0 = vol(sh)
        sh, n = machine_transom(sh, cfg, glass_w, d_gov)
        fn = f"{t['name']}_{t['code']}_{int(t['length_mm'])}.stp"
        K.write_step(sh, os.path.join(outdir, fn))
        report.append((t["name"], t["code"], "-", n, round((v0 - vol(sh)), 0), fn))

    print(f"machined STP -> output/{proj}/stp_machined/  (reinforced={reinforced}, d={d_gov}mm)")
    print(f"{'mark':7s} {'code':7s} {'side':6s} {'holes':>5} {'vol_removed_mm3':>15}  file")
    for r in report:
        print(f"{r[0]:7s} {r[1]:7s} {r[2]:6s} {r[3]:5d} {r[4]:15.0f}  {r[5]}")
    return outdir


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
