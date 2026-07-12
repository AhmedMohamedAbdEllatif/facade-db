"""
Facade AI - STP (STEP) Generator
System: Technal MX Toggle (Geode)

Strategy
--------
Each supplied template .stp (FM158, SP0077, FM093, SG043, JM010, MX5017) is a
*prismatic* solid: one constant cross-section extruded along the bar axis.
To make a part of any required length we:

  1. load the template solid,
  2. auto-detect the extrusion axis = the longest bounding-box dimension,
  3. non-uniformly SCALE the solid along that axis so its length becomes the
     member's cut length, keeping the section identical and one end fixed.

For a straight 90-degree-cut bar this is geometrically exact (scaling a prism
along its own axis only changes length). End machining / notches / holes are
added later as boolean cuts (Phase 2 - see add_machining()).

This module has two layers:

  * build_job_list(cfg, bom)  -> PURE PYTHON, no CAD kernel. Produces the
    per-member cutting manifest (mark, profile, template, length, qty,
    machining note). Runs anywhere, including offline.

  * generate_stp(jobs, ...)   -> needs a CAD kernel (cadquery / OCP).
    Re-lengths each template and writes one .stp per member mark.

Install the kernel (in the sandbox / locally):  pip install cadquery
"""
import json, os

# profile code (as used in the BOM)  ->  template file in stp-templates/
TEMPLATE_MAP = {
    "FM158":       "FM158-7001_4.stp",
    "SP077":       "SP0077-7002_8.stp",   # BOM code SP077  ==  file SP0077
    "FM093":       "FM093-7000_200.stp",
    "SG043":       "SG043-7005_16.stp",
    "JM010":       "JM010-7001_16.stp",
    "MX5017":      "MX50177011_44.stp",
    "TMX5017":     "MX50177011_44.stp",
}

# which roles get a machined STP part (linear aluminium / steel members)
STP_ROLES = {"FM158", "SP077", "SG043", "FM093"}


# ----------------------------------------------------------------------
# LAYER 1 : kernel-free cutting manifest
# ----------------------------------------------------------------------
def build_job_list(cfg, bom):
    """Return list of STP jobs from the BOM. No CAD kernel needed."""
    jobs = []
    H = cfg["mullion_length_mm"]

    # named members (mullions + transoms) -> one job per unique MARK
    for m in bom["members"]:
        code = m["code"]
        if code not in TEMPLATE_MAP:
            continue
        jobs.append({
            "mark": m["name"],
            "code": code,
            "template": TEMPLATE_MAP[code],
            "length_mm": m["length_mm"],
            "qty": m["qty"],
            "machining": m.get("machining", ""),
        })

    # companion linear members that share the mullion (isolator) and the
    # cleat, taken from the bulk part list (deduped by code+length)
    seen = {(j["code"], j["length_mm"]) for j in jobs}
    for it in bom["part_list"]:
        code, L = it["code"], it["cut_length_mm"]
        if code in ("SG043", "FM093") and L and (code, L) not in seen:
            seen.add((code, L))
            mark = "ISO-01" if code == "SG043" else "CLT-01"
            jobs.append({
                "mark": mark,
                "code": code,
                "template": TEMPLATE_MAP[code],
                "length_mm": L,
                "qty": it["qty"],
                "machining": "isolator, full mullion length" if code == "SG043"
                             else "cleat, drilled for transom fixing",
            })
    return jobs


def write_job_list(cfg, bom, path):
    jobs = build_job_list(cfg, bom)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"project": cfg.get("project", ""),
                   "system": "TECHNAL MX Toggle",
                   "stp_jobs": jobs}, f, indent=2)
    return jobs


# ----------------------------------------------------------------------
# LAYER 2 : actual STEP solid generation  (needs cadquery / OCP)
# ----------------------------------------------------------------------
def _has_kernel():
    try:
        from OCP.STEPControl import STEPControl_Reader  # noqa
        return True
    except Exception:
        return False


def _read_step(path):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    r = STEPControl_Reader()
    if r.ReadFile(path) != IFSelect_RetDone:
        raise RuntimeError(f"cannot read STEP: {path}")
    r.TransferRoots()
    return r.OneShape()


def _write_step(shape, path):
    from OCP.STEPControl import STEPControl_Writer, STEPControl_StepModelType
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Interface import Interface_Static
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    w = STEPControl_Writer()
    w.Transfer(shape, STEPControl_StepModelType.STEPControl_AsIs)
    if w.Write(path) != IFSelect_RetDone:
        raise RuntimeError(f"cannot write STEP: {path}")


def _relength_solid(shape, target_len_mm):
    """Non-uniformly scale a prismatic solid along its longest axis to target_len."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.gp import gp_GTrsf, gp_Mat, gp_XYZ, gp_Trsf, gp_Vec
    from OCP.BRepBuilderAPI import (BRepBuilderAPI_GTransform,
                                    BRepBuilderAPI_Transform)

    bb = Bnd_Box()
    BRepBndLib.Add_s(shape, bb)
    xmin, ymin, zmin, xmax, ymax, zmax = bb.Get()
    dims = [xmax - xmin, ymax - ymin, zmax - zmin]
    axis = dims.index(max(dims))            # 0=X 1=Y 2=Z
    cur_len = dims[axis]
    lo = [xmin, ymin, zmin][axis]
    if cur_len <= 1e-6:
        return shape, cur_len, 1.0
    factor = target_len_mm / cur_len

    # translate fixed end to origin along axis
    t1 = gp_Trsf()
    vec = [0, 0, 0]; vec[axis] = -lo
    t1.SetTranslation(gp_Vec(*vec))
    s = BRepBuilderAPI_Transform(shape, t1, True).Shape()

    # non-uniform scale along axis (1,1,f)
    sx = sy = sz = 1.0
    if axis == 0: sx = factor
    elif axis == 1: sy = factor
    else: sz = factor
    mat = gp_Mat(sx, 0, 0, 0, sy, 0, 0, 0, sz)
    g = gp_GTrsf(mat, gp_XYZ(0, 0, 0))
    s = BRepBuilderAPI_GTransform(s, g, True).Shape()

    # translate back
    t2 = gp_Trsf()
    vec2 = [0, 0, 0]; vec2[axis] = lo
    t2.SetTranslation(gp_Vec(*vec2))
    s = BRepBuilderAPI_Transform(s, t2, True).Shape()
    return s, cur_len, factor


def generate_stp(jobs, templates_dir, out_dir):
    """Re-length each template to its member length, write one .stp per mark."""
    if not _has_kernel():
        raise RuntimeError("CAD kernel (OCP) not available in this environment.")
    os.makedirs(out_dir, exist_ok=True)
    report = []
    for j in jobs:
        tpl = os.path.join(templates_dir, j["template"])
        if not os.path.exists(tpl):
            report.append({**j, "status": "MISSING TEMPLATE"})
            continue
        shape = _read_step(tpl)
        new_shape, cur_len, factor = _relength_solid(shape, j["length_mm"])
        out = os.path.join(out_dir, f"{j['mark']}_{j['code']}_{int(j['length_mm'])}.stp")
        _write_step(new_shape, out)
        report.append({**j, "template_len_mm": round(cur_len, 1),
                       "scale_factor": round(factor, 4), "file": os.path.basename(out),
                       "status": "OK"})
    return report


def add_machining(shape, ops):
    """Phase 2 placeholder: boolean-cut holes / notches / drainage slots.
    ops = [{type:'hole', d:.., at:(x,y,z), dir:..}, {type:'notch', ...}].
    To be implemented once Phase-1 length parts are validated in AutoCAD/CAD."""
    raise NotImplementedError("Machining cuts are Phase 2.")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from engine import generate_bom
    cfg = {
        "project": "HARBOUR LIGHTS (demo)", "series": "MX Toggle (Geode)",
        "infill_mm": 30, "glazing": "double",
        "mullion": "FM158", "transom": "SP077", "mullion_length_mm": 3128,
        "bays_mm": [975, 975, 1200, 1200], "rows_mm": [1000, 1128, 1000],
        "wind_pressure_pa": 1800, "steel_reinforcement": "60x40x4",
    }
    bom = generate_bom(cfg)
    base = os.path.dirname(__file__)
    out = os.path.join(base, "output")
    os.makedirs(out, exist_ok=True)

    jobs = write_job_list(cfg, bom, os.path.join(out, "stp_job_list.json"))
    print(f"Job list: {len(jobs)} STP jobs (kernel-free) ->")
    for j in jobs:
        print(f"  {j['mark']:7s} {j['code']:7s} L={j['length_mm']:>5}mm  x{j['qty']:<3} <- {j['template']}")

    if _has_kernel():
        rep = generate_stp(jobs, os.path.join(base, "stp-templates"), os.path.join(out, "stp"))
        print("\nGenerated STP files:")
        for r in rep:
            print(f"  {r.get('file','-'):28s} {r['status']:16s} factor={r.get('scale_factor','-')}")
    else:
        print("\n[CAD kernel not installed] - job list written; run generate_stp() "
              "in the sandbox after `pip install cadquery`.")
