"""
FWR machining sheet refinement: real DIM A-F values + hole positions.
Overrides fwr_gen.page_machining with a detailed version, then builds the FWR.

DIM A-F per part:
  Mullion : A=Length  B=Depth(140)  C=Face(52)  D=First cleat lvl  E=Top cleat lvl  F=Hole dia
  Transom : A=Length  B=Depth(139)  C=Face(52)  D=End hole(30)     E=Toggle pitch   F=Hole dia
  Cleat   : A=Length  B=Depth        C=Face       D=Hole dia          E=-              F=-
  Isolator: A=Length  B=Depth        C=Face       D=-                 E=-              F=-

Hole positions (from machining_rules.json / catalogue p.68 + OM004):
  Mullion connector holes: depth offsets 25 / 60.5 / 92 from interior face, Ø4 (Ø10 reinforced),
    at every transom (cleat) level.
  Transom end holes: Ø5.2, 30 mm from each end, heights 16 & 20 from top.
  Transom toggle holes: Ø5.5, one per toggle along the glass width.

Usage: python3 fwr_machining2.py fwr_template.json --bom output/<project>/bom.json [-o out.pdf]
"""
import json, os, sys, math
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import engine
import fwr_gen as F
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.colors import HexColor, black, white

mm = 72 / 25.4
GREYL = HexColor("#eef1f4"); ALU = HexColor("#c9d2da")
EDGE = 100; TOGGLE_F = 600.0; GLJ = 22; MODULE = 52


def get_dims(D, job):
    prof = D["profiles"].get(job["code"], {"depth": 100, "face": 52})
    L = int(job["length_mm"]); depth = prof["depth"]; face = prof["face"]
    role = job.get("role", "")
    inp = D["_inp"]
    if role == "mullion":
        lv = F.levels_of(inp)
        reinforced = inp.get("steel_reinforcement", "None") not in (None, "None", "")
        dia = "ø10" if reinforced else "ø4"
        return {"A": L, "B": depth, "C": face, "D": lv[0], "E": lv[-1], "F": dia}
    if role == "transom":
        glass_w = job["length_mm"] + MODULE - GLJ
        d = TOGGLE_F / (inp["wind_pressure_pa"] * (glass_w / 1000) / 2) * 1000
        pts = F.toggle_pts(glass_w, d)
        pitch = int(round(pts[1] - pts[0])) if len(pts) > 1 else 0
        return {"A": L, "B": depth, "C": face, "D": 30, "E": pitch, "F": "ø5.2/5.5"}
    if role == "cleat":
        return {"A": L, "B": depth, "C": face, "D": "ø10", "E": "-", "F": "-"}
    return {"A": L, "B": depth, "C": face, "D": "-", "E": "-", "F": "-"}


def section_holes(D, job):
    """Return list of (pos_along_depth_mm, height_from_bottom_mm, dia_str) for the SIDE/section view."""
    prof = D["profiles"].get(job["code"], {"depth": 100, "face": 52})
    depth, face = prof["depth"], prof["face"]
    role = job.get("role", ""); inp = D["_inp"]
    out = []
    if role == "mullion":
        reinforced = inp.get("steel_reinforcement", "None") not in (None, "None", "")
        dia = "O10" if reinforced else "O4"
        for off in [25, 60.5, 92]:
            out.append((off, face / 2, dia))    # across depth from interior, mid-face
    elif role == "transom":
        for ht in [16, 20]:
            out.append((depth * 0.5, face - ht, "O5.2"))   # near top face, two end holes
        out.append((depth * 0.5, face / 2, "O5.5"))         # toggle hole centred
    return out


def header_filled(c, x0, x1, ytop, dims, part_number, qty, assemble_on, remarks, rev="00", checked=""):
    cols = [("Rev.", 0.04, rev), ("CHECKED", 0.08, checked), ("PART NUMBER", 0.14, part_number),
            ("DIM 'A'", 0.05, dims["A"]), ("DIM 'B'", 0.05, dims["B"]), ("DIM 'C'", 0.05, dims["C"]),
            ("DIM 'D'", 0.05, dims["D"]), ("DIM 'E'", 0.05, dims["E"]), ("DIM 'F'", 0.05, dims["F"]),
            ("Total Qty.", 0.07, qty), ("ASSEMBLE ON PARTS", 0.20, assemble_on), ("REMARKS", 0.12, remarks)]
    w = x1 - x0; hh = 6 * mm; cx = x0
    for name, frac, _ in cols:
        F.box(c, cx, ytop - hh, w * frac, hh, fill=white)
        F.T(c, cx + w * frac / 2, ytop - hh / 2 - 2.5, name, size=7, font="Helvetica-Bold", align="c"); cx += w * frac
    cx = x0
    for name, frac, val in cols:
        F.box(c, cx, ytop - hh - 5 * mm, w * frac, 5 * mm, fill=white)
        F.T(c, cx + w * frac / 2, ytop - hh - 5 * mm + 1.5 * mm, str(val), size=7, align="c"); cx += w * frac
    for r in range(2):
        cx = x0
        for name, frac, _ in cols:
            F.box(c, cx, ytop - hh - 5 * mm - (r + 1) * 4 * mm, w * frac, 4 * mm, fill=white); cx += w * frac


def page_machining_v2(c, D, job, sk_no):
    W, H = landscape(A4); m = 10 * mm; x0, x1 = m, W - m
    prof = D["profiles"].get(job["code"], {"depth": 100, "face": 52, "name": job["code"]})
    L = job["length_mm"]; depth = prof["depth"]; face = prof["face"]; role = job.get("role", "")
    dims = get_dims(D, job)
    assemble_on = {"mullion": "Transoms via cleats", "transom": "Mullions / toggles",
                   "cleat": "Mullion + Transom", "isolator": "Mullion"}.get(role, "-")
    header_filled(c, x0, x1, H - m, dims, job["name"], job["qty"], assemble_on,
                  job.get("machining", "")[:40], checked=D["signoff"].get("checked_by", ""))

    vx = x0 + 8 * mm; vw = (x1 - x0) * 0.42
    sL = min((vw - 12 * mm) / L, 0.06); barlen = L * sL
    sd = min(26 * mm / depth, 0.45)
    holes = F.machining_marks(D, job)

    # TOP VIEW
    ty = H - m - 42 * mm
    c.setFillColor(white); c.setStrokeColor(black); c.setLineWidth(0.7); c.rect(vx, ty, barlen, depth * sd, fill=1, stroke=1)
    F.dimH(c, vx, vx + barlen, ty - 4, f"{int(L)}", tick=2, size=7); F.dimV(c, ty, ty + depth * sd, vx - 5, f"{depth}", tick=1.5, size=6)
    F.T(c, vx + barlen / 2, ty - 10, "TOP VIEW  Scale 1:10", size=7, font="Helvetica-Bold", align="c")

    # FRONT VIEW with holes + dimension chain
    fy = ty - 34 * mm
    c.setFillColor(white); c.setStrokeColor(black); c.setLineWidth(0.7); c.rect(vx, fy, barlen, face * sd, fill=1, stroke=1)
    c.setFillColor(black)
    for hp in holes:
        c.circle(vx + hp * sL, fy + face * sd / 2, 0.9, fill=1, stroke=0)
    # dimension chain (segments between holes incl. ends)
    chain = [0] + list(holes) + [L]
    dchain = fy - 5
    for a, b in zip(chain[:-1], chain[1:]):
        if b - a > 0.5:
            F.dimH(c, vx + a * sL, vx + b * sL, dchain, f"{int(round(b - a))}", tick=1.4, size=5.5)
    F.dimH(c, vx, vx + barlen, fy - 11, f"{int(L)}", tick=2, size=7)
    dia_note = dims["F"].replace("O", "ø")
    F.T(c, vx + barlen / 2, fy + face * sd + 4, f"FRONT VIEW  Scale 1:10   holes {dia_note}  ({len(holes)} pts)", size=7, font="Helvetica-Bold", align="c")

    # SIDE VIEW (section) with hole offsets
    syv = fy - 40 * mm
    ssc = min(30 * mm / max(depth, face), 0.5)
    c.setFillColor(ALU); c.setStrokeColor(black); c.setLineWidth(0.8); c.rect(vx, syv, depth * ssc, face * ssc, fill=1, stroke=1)
    sh = section_holes(D, job)
    c.setFillColor(black)
    for (pos, ht, dia) in sh:
        c.circle(vx + pos * ssc, syv + ht * ssc, 1.1, fill=1, stroke=0)
    # depth offset dim chain (for mullion) / face heights (for transom)
    if role == "mullion":
        offs = [0, 25, 60.5, 92]
        for a, b in zip(offs[:-1], offs[1:]):
            F.dimH(c, vx + a * ssc, vx + b * ssc, syv + face * ssc + 4, f"{b - a:g}", tick=1.2, size=5.5)
        F.T(c, vx + 92 * ssc / 2, syv - 6, "from INTERIOR face", size=5.5, align="c")
    elif role == "transom":
        for ht in [16, 20]:
            F.dimV(c, syv + (face - ht) * ssc, syv + face * ssc, vx + depth * ssc + 5, f"{ht}", tick=1.2, size=5.5)
        F.T(c, vx + depth * ssc / 2, syv - 6, "heights from TOP", size=5.5, align="c")
    F.dimH(c, vx, vx + depth * ssc, syv - 12, f"{depth}", tick=1.5, size=6)
    F.dimV(c, syv, syv + face * ssc, vx - 4, f"{face}", tick=1.5, size=6)
    F.T(c, vx + depth * ssc / 2, syv - 18, "SIDE VIEW (Section)  Scale 1:5", size=7, font="Helvetica-Bold", align="c")

    # right tables (reuse style)
    tx = x0 + (x1 - x0) * 0.62; tw = (x1 - x0) * 0.36; ty2 = H - m - 42 * mm
    def tbl(title, header, data):
        nonlocal ty2
        F.box(c, tx, ty2, tw, 6 * mm, fill=GREYL); F.T(c, tx + tw / 2, ty2 + 1.8 * mm, title, size=8, font="Helvetica-Bold", align="c"); ty2 -= 6 * mm
        cw = tw / len(header)
        for i, h in enumerate(header): F.box(c, tx + i * cw, ty2, cw, 5.5 * mm, fill=white); F.T(c, tx + i * cw + cw / 2, ty2 + 1.6 * mm, h, size=7, font="Helvetica-Bold", align="c")
        ty2 -= 5.5 * mm
        for row in data:
            for i, v in enumerate(row): F.box(c, tx + i * cw, ty2, cw, 5.5 * mm, fill=white); F.T(c, tx + i * cw + 2, ty2 + 1.6 * mm, v, size=7)
            ty2 -= 5.5 * mm
        ty2 -= 5 * mm
    comps = F.machining_components(D, job)
    tbl(f"Part List for each {role.title() or 'Part'}", ["Type", "Count"],
        [[f"{job['code']}-{depth}mm", "1"]] + [[c0[0].replace("O", "ø"), str(c0[1])] for c0 in comps])
    tbl(job["name"], ["Type", "Count", "Length"], [[f"{job['code']}-{depth}mm", "1", str(int(L))]])
    # machining schedule table (NEW): explicit feature list
    feat = []
    if role == "mullion":
        for lv in F.levels_of(D["_inp"]):
            feat.append([f"Conn. holes @ {lv}", "3", dims["F"].replace("O", "ø")])
    elif role == "transom":
        feat.append(["End holes @ 30 / L-30", "4", "ø5.2"])
        feat.append([f"Toggle holes @ {dims['E']} pitch", "per dist.", "ø5.5"])
    if feat:
        tbl("Machining Schedule", ["Feature", "Qty", "Dia"], feat)
    tbl(f"Assembly Schedule {job['name']}", ["Type", "Count", "Remarks"], [[job["name"], str(job["qty"]), "As Shown"]])
    F.title_block(c, D, x0, x1, D["work_order"]["project_name"], sk_no)
    c.showPage()


def run(tpl, bom_path, out=None):
    D = json.load(open(os.path.join(BASE, tpl)))
    raw = json.load(open(bom_path))
    bom = engine.generate_bom(raw["inputs"])
    D["_bom"] = bom; D["_inp"] = raw["inputs"]
    if D["work_order"]["project_name"] in ("________", ""):
        D["work_order"]["project_name"] = raw["inputs"].get("project", "________")
    rp = os.path.join(BASE, "machining_rules.json")
    if os.path.exists(rp): F.RULES = json.load(open(rp))
    F.page_machining = page_machining_v2          # monkey-patch the detailed page
    if not out:
        out = os.path.join(BASE, "output", "FWR_" + D["work_order"]["project_name"].replace(" ", "_") + "_detailed.pdf")
        os.makedirs(os.path.dirname(out), exist_ok=True)
    F.build(D, out)
    sys.stderr.write("FWR (detailed machining) -> " + out + "\n")
    return out


if __name__ == "__main__":
    tpl = "fwr_template.json"; bom_path = None; out = None
    a = sys.argv[1:]; i = 0
    while i < len(a):
        if a[i] == "--bom": bom_path = a[i + 1]; i += 2
        elif a[i] == "-o": out = a[i + 1]; i += 2
        else: tpl = a[i]; i += 1
    run(tpl, bom_path, out)
