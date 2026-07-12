"""Self-contained STP generation driver (OCP kernel). Reads output/stp_job_list.json."""
import json, os

def read_step(path):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    r = STEPControl_Reader()
    if r.ReadFile(path) != IFSelect_RetDone:
        raise RuntimeError(f"cannot read {path}")
    r.TransferRoots()
    return r.OneShape()

def write_step(shape, path):
    from OCP.STEPControl import STEPControl_Writer, STEPControl_StepModelType
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Interface import Interface_Static
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    w = STEPControl_Writer()
    w.Transfer(shape, STEPControl_StepModelType.STEPControl_AsIs)
    if w.Write(path) != IFSelect_RetDone:
        raise RuntimeError(f"cannot write {path}")

def relength(shape, target):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.gp import gp_GTrsf, gp_Mat, gp_XYZ, gp_Trsf, gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform, BRepBuilderAPI_Transform
    bb = Bnd_Box(); BRepBndLib.Add_s(shape, bb)
    xmin, ymin, zmin, xmax, ymax, zmax = bb.Get()
    dims = [xmax-xmin, ymax-ymin, zmax-zmin]
    axis = dims.index(max(dims)); cur = dims[axis]; lo = [xmin,ymin,zmin][axis]
    if cur <= 1e-6: return shape, cur, 1.0
    f = target/cur
    t1 = gp_Trsf(); v=[0,0,0]; v[axis]=-lo; t1.SetTranslation(gp_Vec(*v))
    s = BRepBuilderAPI_Transform(shape, t1, True).Shape()
    sx=sy=sz=1.0
    if axis==0: sx=f
    elif axis==1: sy=f
    else: sz=f
    g = gp_GTrsf(gp_Mat(sx,0,0,0,sy,0,0,0,sz), gp_XYZ(0,0,0))
    s = BRepBuilderAPI_GTransform(s, g, True).Shape()
    t2 = gp_Trsf(); v2=[0,0,0]; v2[axis]=lo; t2.SetTranslation(gp_Vec(*v2))
    s = BRepBuilderAPI_Transform(s, t2, True).Shape()
    return s, cur, f

base = os.path.dirname(os.path.abspath(__file__))
jobs = json.load(open(os.path.join(base, "output", "stp_job_list.json")))["stp_jobs"]
tdir = os.path.join(base, "stp-templates")
odir = os.path.join(base, "output", "stp"); os.makedirs(odir, exist_ok=True)
report = []
for j in jobs:
    tpl = os.path.join(tdir, j["template"])
    if not os.path.exists(tpl):
        report.append((j["mark"], "MISSING TEMPLATE", "-", "-")); continue
    shape = read_step(tpl)
    ns, cur, f = relength(shape, j["length_mm"])
    out = os.path.join(odir, f"{j['mark']}_{j['code']}_{int(j['length_mm'])}.stp")
    write_step(ns, out)
    report.append((j["mark"], "OK", f"tpl_len={cur:.1f}", f"factor={f:.4f}->L={j['length_mm']}"))
for r in report:
    print(f"  {r[0]:7s} {r[1]:16s} {r[2]:18s} {r[3]}")
