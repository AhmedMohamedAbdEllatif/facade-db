"""
Facade AI - STP kernel (OCP / OpenCASCADE)
System: Technal MX Toggle (Geode)

Re-length a prismatic profile WITHOUT distorting end machining:
  split the bar at mid-length, keep both machined ends, and
  insert (lengthen) or remove (shorten) a clean prismatic slice in the middle.

Also a data-driven machining engine: boolean-cut holes / notches.

Public:
  read_step(path) -> shape
  write_step(shape, path)
  axis_info(shape) -> (axis, length, lo, hi, bbox)
  relength_midbar(shape, target_len) -> shape
  drill(shape, ops) -> shape          # ops: list of hole/notch dicts
"""
from OCP.STEPControl import (STEPControl_Reader, STEPControl_Writer,
                             STEPControl_StepModelType)
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.gp import (gp_Pnt, gp_Vec, gp_Dir, gp_Ax2, gp_Trsf, gp_GTrsf,
                    gp_Mat, gp_XYZ)
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.BRepBuilderAPI import (BRepBuilderAPI_Transform,
                                BRepBuilderAPI_GTransform)
from OCP.BRepAlgoAPI import (BRepAlgoAPI_Common, BRepAlgoAPI_Fuse,
                             BRepAlgoAPI_Cut)


def read_step(path):
    r = STEPControl_Reader()
    if r.ReadFile(path) != IFSelect_RetDone:
        raise RuntimeError(f"cannot read {path}")
    r.TransferRoots()
    return r.OneShape()


def write_step(shape, path):
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    w = STEPControl_Writer()
    w.Transfer(shape, STEPControl_StepModelType.STEPControl_AsIs)
    if w.Write(path) != IFSelect_RetDone:
        raise RuntimeError(f"cannot write {path}")


def _bbox(shape):
    bb = Bnd_Box()
    BRepBndLib.Add_s(shape, bb)
    return bb.Get()   # xmin,ymin,zmin,xmax,ymax,zmax


def axis_info(shape):
    xmin, ymin, zmin, xmax, ymax, zmax = _bbox(shape)
    dims = [xmax - xmin, ymax - ymin, zmax - zmin]
    axis = dims.index(max(dims))
    lo = [xmin, ymin, zmin][axis]
    hi = [xmax, ymax, zmax][axis]
    return axis, dims[axis], lo, hi, (xmin, ymin, zmin, xmax, ymax, zmax)


def _clip(shape, axis, a, b, bbox, pad=50.0):
    """Intersect shape with an axis-aligned box that keeps slice [a,b] along axis."""
    xmin, ymin, zmin, xmax, ymax, zmax = bbox
    c0 = [xmin - pad, ymin - pad, zmin - pad]
    c1 = [xmax + pad, ymax + pad, zmax + pad]
    c0[axis] = a
    c1[axis] = b
    box = BRepPrimAPI_MakeBox(gp_Pnt(*c0), gp_Pnt(*c1)).Shape()
    return BRepAlgoAPI_Common(shape, box).Shape()


def _translate(shape, axis, d):
    t = gp_Trsf()
    v = [0.0, 0.0, 0.0]; v[axis] = d
    t.SetTranslation(gp_Vec(*v))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def _scale_axis(shape, axis, factor, center):
    """Scale only along `axis` about `center` (keeps section, changes length)."""
    t1 = gp_Trsf(); v = [0.0, 0.0, 0.0]; v[axis] = -center
    t1.SetTranslation(gp_Vec(*v))
    s = BRepBuilderAPI_Transform(shape, t1, True).Shape()
    sx = sy = sz = 1.0
    if axis == 0: sx = factor
    elif axis == 1: sy = factor
    else: sz = factor
    g = gp_GTrsf(gp_Mat(sx, 0, 0, 0, sy, 0, 0, 0, sz), gp_XYZ(0, 0, 0))
    s = BRepBuilderAPI_GTransform(s, g, True).Shape()
    t2 = gp_Trsf(); v2 = [0.0, 0.0, 0.0]; v2[axis] = center
    t2.SetTranslation(gp_Vec(*v2))
    return BRepBuilderAPI_Transform(s, t2, True).Shape()


def relength_midbar(shape, target_len, slab=20.0):
    """Keep both ends, insert/remove a prismatic slice at mid-bar."""
    axis, L0, lo, hi, bbox = axis_info(shape)
    delta = target_len - L0
    if abs(delta) < 1e-3:
        return shape, L0, axis, "unchanged"
    c = (lo + hi) / 2.0                      # mid cut plane

    if delta > 0:
        lower = _clip(shape, axis, lo - 1, c, bbox)
        upper = _clip(shape, axis, c, hi + 1, bbox)
        upper = _translate(upper, axis, delta)
        # prismatic filler = thin mid slab scaled to length delta
        mid = _clip(shape, axis, c - slab / 2, c + slab / 2, bbox)
        filler = _scale_axis(mid, axis, delta / slab, c)
        filler = _translate(filler, axis, delta / 2.0)   # center slab now spans [c, c+delta]
        res = BRepAlgoAPI_Fuse(lower, filler).Shape()
        res = BRepAlgoAPI_Fuse(res, upper).Shape()
        return res, L0, axis, "extended"
    else:
        cut = -delta                          # length to remove
        lower = _clip(shape, axis, lo - 1, c, bbox)
        upper = _clip(shape, axis, c + cut, hi + 1, bbox)
        upper = _translate(upper, axis, delta)   # delta negative -> meets lower at c
        res = BRepAlgoAPI_Fuse(lower, upper).Shape()
        return res, L0, axis, "shortened"


def drill(shape, ops):
    """Apply boolean-cut machining ops.
    op = {type:'hole', axis_pos: float (mm along bar from lo end),
          face:'+y'|'-y'|'+x'|'-x', dia: float, depth: float, offset: float}
    op = {type:'notch', axis_pos, length, face, depth, width}
    Coordinates are bar-local; face = transverse direction to enter from.
    """
    axis, L0, lo, hi, bbox = axis_info(shape)
    xmin, ymin, zmin, xmax, ymax, zmax = bbox
    cx = (xmin + xmax) / 2; cy = (ymin + ymax) / 2; cz = (zmin + zmax) / 2
    centre = [cx, cy, cz]
    facevec = {"+x": (0, (1, 0, 0)), "-x": (0, (-1, 0, 0)),
               "+y": (1, (0, 1, 0)), "-y": (1, (0, -1, 0)),
               "+z": (2, (0, 0, 1)), "-z": (2, (0, 0, -1))}
    res = shape
    for op in ops:
        pos = [cx, cy, cz]
        pos[axis] = lo + op["axis_pos"]
        fa, fdir = facevec[op["face"]]
        # start point on outer face, cutter points inward
        fmin = [xmin, ymin, zmin][fa]; fmax = [xmax, ymax, zmax][fa]
        start = fmax if sum(fdir) > 0 else fmin
        pos[fa] = start
        pos[fa] += op.get("offset", 0.0) * (-1 if sum(fdir) > 0 else 1)
        if op["type"] == "hole":
            depth = op.get("depth", (fmax - fmin) + 4)
            ax = gp_Ax2(gp_Pnt(*pos), gp_Dir(*[-c for c in fdir]))
            cutter = BRepPrimAPI_MakeCylinder(ax, op["dia"] / 2.0, depth).Shape()
            res = BRepAlgoAPI_Cut(res, cutter).Shape()
        elif op["type"] == "notch":
            depth = op.get("depth", 30.0); width = op["width"]; length = op["length"]
            c0 = [pos[0], pos[1], pos[2]]; c1 = [pos[0], pos[1], pos[2]]
            # notch box: length along axis, width across the OTHER transverse, depth into face
            other = ({0, 1, 2} - {axis, fa}).pop()
            c0[axis] -= length / 2; c1[axis] += length / 2
            c0[other] -= width / 2; c1[other] += width / 2
            if sum(fdir) > 0:
                c0[fa] = start - depth; c1[fa] = start + 1
            else:
                c0[fa] = start - 1; c1[fa] = start + depth
            box = BRepPrimAPI_MakeBox(gp_Pnt(*[min(a, b) for a, b in zip(c0, c1)]),
                                      gp_Pnt(*[max(a, b) for a, b in zip(c0, c1)])).Shape()
            res = BRepAlgoAPI_Cut(res, box).Shape()
    return res
