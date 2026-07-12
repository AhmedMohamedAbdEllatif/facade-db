"""
Facade AI - one-command pipeline
=================================
Reads a project config (or the BOM .json downloaded from the HTML tool, which
carries its "inputs"), then produces a full deliverable folder:

    output/<project>/
        bom.json                 - full BOM (members, glass list, parts, LM)
        <project>-drawing.dxf    - elevation + plan + vertical section, dimensioned
        stp_job_list.json        - per-member cutting/machining manifest
        stp/<MARK>_<CODE>_<LEN>.stp   - one machined solid per unique member

Usage:
    python3 run_all.py                 # demo config
    python3 run_all.py myproject.json  # cfg OR bom.json from the HTML tool

The .stp parts use the mid-bar re-length method (end machining preserved) and
the boolean machining engine (cleat-level holes on mullions).
"""
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from engine import generate_bom
from dxfgen import write_production_dxf
import stp_kernel as K

TEMPLATE_MAP = {
    "FM158": "FM158-7001_4.stp", "SP077": "SP0077-7002_8.stp",
    "FM093": "FM093-7000_200.stp", "SG043": "SG043-7005_16.stp",
}
CLEAT_SCREW_DIA = 4.8   # TVE101


def load_cfg(path=None):
    if not path:
        return {
            "project": "HARBOUR LIGHTS (demo)", "series": "MX Toggle (Geode)",
            "infill_mm": 30, "glazing": "double",
            "mullion": "FM158", "transom": "SP077", "mullion_length_mm": 3128,
            "bays_mm": [975, 975, 1200, 1200], "rows_mm": [1000, 1128, 1000],
            "wind_pressure_pa": 1800, "steel_reinforcement": "60x40x4",
        }
    data = json.load(open(path))
    return data["inputs"] if "inputs" in data else data


def build_jobs(cfg, bom):
    jobs = []
    for m in bom["members"]:
        if m["code"] in TEMPLATE_MAP:
            jobs.append({"mark": m["name"], "code": m["code"],
                         "template": TEMPLATE_MAP[m["code"]],
                         "length_mm": m["length_mm"], "qty": m["qty"],
                         "machining": m.get("machining", ""),
                         "role": "mullion" if m["name"].startswith("M") else "transom"})
    seen = {(j["code"], j["length_mm"]) for j in jobs}
    for it in bom["part_list"]:
        code, L = it["code"], it["cut_length_mm"]
        if code in ("SG043", "FM093") and L and (code, L) not in seen:
            seen.add((code, L))
            jobs.append({"mark": "ISO-01" if code == "SG043" else "CLT-01",
                         "code": code, "template": TEMPLATE_MAP[code],
                         "length_mm": L, "qty": it["qty"],
                         "machining": "isolator" if code == "SG043" else "cleat",
                         "role": "isolator" if code == "SG043" else "cleat"})
    return jobs


def cleat_levels(cfg):
    ys = [0]
    for r in cfg["rows_mm"]:
        ys.append(ys[-1] + r)
    H = cfg["mullion_length_mm"]
    return [26] + ys[1:-1] + [H - 26]


def machining_ops(job, cfg):
    """Return boolean-cut ops for a member. Axial positions exact; transverse
    offset is a documented placeholder (needs fab-drawing coordinates)."""
    if job["role"] != "mullion":
        return []
    side = "BOTH"
    if "side: RIGHT" in job["machining"]: side = "RIGHT"
    elif "side: LEFT" in job["machining"]: side = "LEFT"
    faces = {"RIGHT": ["+x"], "LEFT": ["-x"], "BOTH": ["+x", "-x"]}[side]
    ops = []
    for lvl in cleat_levels(cfg):
        for f in faces:
            ops.append({"type": "hole", "axis_pos": lvl, "face": f,
                        "dia": CLEAT_SCREW_DIA, "offset": 0.0})
    return ops


def main(cfg_path=None):
    cfg = load_cfg(cfg_path)
    bom = generate_bom(cfg)
    proj = (cfg.get("project") or "facade").replace(" ", "_").replace("(", "").replace(")", "")
    out = os.path.join(BASE, "output", proj)
    stp_dir = os.path.join(out, "stp")
    os.makedirs(stp_dir, exist_ok=True)

    # 1) BOM json (strip private marks)
    pub = {k: v for k, v in bom.items() if not k.startswith("_")}
    json.dump(pub, open(os.path.join(out, "bom.json"), "w"), indent=2)

    # 2) production DXF
    write_production_dxf(cfg, bom, os.path.join(out, f"{proj}-drawing.dxf"))

    # 3) jobs + STP
    jobs = build_jobs(cfg, bom)
    json.dump({"project": cfg.get("project"), "stp_jobs": jobs},
              open(os.path.join(out, "stp_job_list.json"), "w"), indent=2)

    tdir = os.path.join(BASE, "stp-templates")
    report = []
    for j in jobs:
        tpl = os.path.join(tdir, j["template"])
        if not os.path.exists(tpl):
            report.append((j["mark"], "MISSING TEMPLATE")); continue
        shape = K.read_step(tpl)
        shape, L0, axis, mode = K.relength_midbar(shape, j["length_mm"])
        ops = machining_ops(j, cfg)
        if ops:
            shape = K.drill(shape, ops)
        fn = f"{j['mark']}_{j['code']}_{int(j['length_mm'])}.stp"
        K.write_step(shape, os.path.join(stp_dir, fn))
        report.append((j["mark"], f"{mode}, {len(ops)} holes -> {fn}"))

    print(f"\nProject folder: output/{proj}/")
    print(f"  bom.json, {proj}-drawing.dxf, stp_job_list.json, stp/ ({len(jobs)} parts)")
    for r in report:
        print(f"   {r[0]:7s} {r[1]}")
    return out


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
