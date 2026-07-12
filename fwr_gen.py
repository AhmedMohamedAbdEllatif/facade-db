"""
Facade AI - FWR (Fabrication Work Release) generator for ALUMINIUM.
Mirrors the Walltech ACL FWR structure:
  1. Work Order cover
  2. Output List (OL) - part list table
  3. Elevation(s) with mullion + transom marks and C-C dimensions
  4. Assembly drawings (per assembly type)
  5. Machining drawing per part (TOP/FRONT/SIDE views, dims, holes,
     part-list + assembly-schedule tables, title block)

Usage: python3 fwr_gen.py fwr_template.json --bom output/<project>/bom.json [-o out.pdf]
"""
import json, os, sys, math
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.colors import HexColor, black, white
from reportlab.pdfgen import canvas

GREY = HexColor("#d9d9d9"); GREYL = HexColor("#eef1f4"); ALU = HexColor("#c9d2da")
BLUE = HexColor("#1f4e79"); mm = 72 / 25.4
MODULE = 52; GLJ = 22; EDGE = 100; TOGGLE_F = 600.0
RULES = {}


def box(c, x, y, w, h, fill=None, lw=0.5, stroke="#333333"):
    if fill is not None: c.setFillColor(fill); c.rect(x, y, w, h, fill=1, stroke=0)
    c.setStrokeColor(HexColor(stroke)); c.setLineWidth(lw); c.rect(x, y, w, h, fill=0, stroke=1)


def T(c, x, y, s, size=8, font="Helvetica", color=black, align="l"):
    c.setFillColor(color); c.setFont(font, size)
    if align == "c": c.drawCentredString(x, y, str(s))
    elif align == "r": c.drawRightString(x, y, str(s))
    else: c.drawString(x, y, str(s))


def dimH(c, x1, x2, y, label, tick=2.0, size=7):
    c.setStrokeColor(black); c.setLineWidth(0.4); c.line(x1, y, x2, y)
    c.line(x1, y - tick, x1, y + tick); c.line(x2, y - tick, x2, y + tick)
    T(c, (x1 + x2) / 2, y + 1.3, label, size=size, align="c")


def dimV(c, y1, y2, x, label, tick=2.0, size=7):
    c.setStrokeColor(black); c.setLineWidth(0.4); c.line(x, y1, x, y2)
    c.line(x - tick, y1, x + tick, y1); c.line(x - tick, y2, x + tick, y2)
    c.saveState(); c.translate(x - 1.3, (y1 + y2) / 2); c.rotate(90)
    T(c, 0, 0, label, size=size, align="c"); c.restoreState()


# ---------- shared header table + title block ----------
def header_table(c, x0, x1, ytop):
    cols = [("Rev.", 0.04), ("CHECKED", 0.08), ("PART NUMBER", 0.14), ("DIM 'A'", 0.05), ("DIM 'B'", 0.05),
            ("DIM 'C'", 0.05), ("DIM 'D'", 0.05), ("DIM 'E'", 0.05), ("DIM 'F'", 0.05), ("Total Qty.", 0.07),
            ("ASSEMBLE ON PARTS", 0.20), ("REMARKS", 0.12)]
    w = x1 - x0; hh = 6 * mm
    cx = x0
    for name, frac in cols:
        box(c, cx, ytop - hh, w * frac, hh, fill=white)
        T(c, cx + w * frac / 2, ytop - hh / 2 - 2.5, name, size=7, font="Helvetica-Bold", align="c"); cx += w * frac
    for r in range(3):
        cx = x0
        for name, frac in cols:
            box(c, cx, ytop - hh - (r + 1) * 4 * mm, w * frac, 4 * mm, fill=white); cx += w * frac
    return ytop - hh - 3 * 4 * mm


def title_block(c, D, x0, x1, dwg_title, dwg_no):
    wo = D["work_order"]; co = D["company"]; so = D["signoff"]
    y = 12 * mm; h = 20 * mm; w = x1 - x0
    box(c, x0, y, w, h, fill=white)
    # notes
    box(c, x0, y, w * 0.22, h, fill=white)
    T(c, x0 + 2, y + h - 5, "Notes :", size=7, font="Helvetica-Bold")
    T(c, x0 + 2, y + h - 11, "1. ALL UNITS IN MILLIMETER (mm), UNLESS NOTED.", size=6)
    T(c, x0 + 2, y + h - 16, "2. QUANTITIES AS PER SHOP DRAWING REFERENCE.", size=6)
    # logo block
    lx = x0 + w * 0.22
    box(c, lx, y, w * 0.18, h, fill=white)
    T(c, lx + w * 0.09, y + h - 8, co["name"], size=12, font="Helvetica-Bold", color=BLUE, align="c")
    T(c, lx + w * 0.09, y + h - 13, co["tagline"], size=5.5, align="c")
    T(c, lx + w * 0.09, y + 3, co["pobox"], size=6, align="c")
    # project block
    px = lx + w * 0.18
    box(c, px, y + h / 2, w * 0.22, h / 2, fill=white); T(c, px + 2, y + h - 6, "Project :", size=6.5); T(c, px + w * 0.11, y + h / 2 + 3, co["code"], size=8, font="Helvetica-Bold", align="c")
    box(c, px, y, w * 0.22, h / 2, fill=white); T(c, px + 2, y + h / 2 - 6, "Drawing Title :", size=6.5); T(c, px + w * 0.11, y + 3, dwg_title, size=8, font="Helvetica-Bold", align="c")
    # right block
    rx = px + w * 0.22
    box(c, rx, y, w * 0.22, h, fill=white)
    T(c, rx + 2, y + h - 6, "Date : " + so.get("date", ""), size=6.5)
    T(c, rx + 2, y + h - 12, "Drawn : " + so.get("drawn", ""), size=6.5)
    T(c, rx + 2, y + h - 18, "Checked : " + so.get("checked_by", ""), size=6.5)
    dx = rx + w * 0.22
    box(c, dx, y, w * 0.16, h, fill=white)
    T(c, dx + 2, y + h - 6, "Drawing No. :", size=6.5)
    T(c, dx + w * 0.08, y + h / 2 - 2, dwg_no, size=11, font="Helvetica-Bold", align="c")


# ---------- helpers ----------
def jobs_from_bom(bom):
    members = bom["members"]
    jobs = []
    for m in members:
        jobs.append(dict(m, role=("mullion" if m["name"].startswith("M") else "transom")))
    seen = {(j["code"], j["length_mm"]) for j in jobs}
    for it in bom["part_list"]:
        if it["code"] in ("SG043", "FM093") and it["cut_length_mm"] and (it["code"], it["cut_length_mm"]) not in seen:
            seen.add((it["code"], it["cut_length_mm"]))
            jobs.append({"name": "ISO-01" if it["code"] == "SG043" else "CLT-01", "code": it["code"],
                         "length_mm": it["cut_length_mm"], "qty": it["qty"],
                         "machining": "", "role": "isolator" if it["code"] == "SG043" else "cleat"})
    return jobs


def levels_of(inp):
    ys = [0]
    for r in inp["rows_mm"]:
        ys.append(ys[-1] + r)
    H = inp["mullion_length_mm"]
    return [26] + ys[1:-1] + [H - 26]


def toggle_pts(side, d):
    span = side - 2 * EDGE
    n = 2 if span <= 0 else max(2, math.ceil(span / d) + 1)
    step = span / (n - 1)
    return [EDGE + i * step for i in range(n)]


# ================= PAGE 1: WORK ORDER =================
def page_cover(c, D):
    W, H = A4; m = 16 * mm; x0, x1 = m, W - m; y = H - m; wo = D["work_order"]; co = D["company"]
    box(c, x0, y - 28 * mm, x1 - x0, 28 * mm, fill=white)
    T(c, x0 + 4, y - 7 * mm, "WORK ORDER", size=15, font="Helvetica-Bold")
    T(c, x0 + 4, y - 12 * mm, f"Rev. {wo['revision']},  Date : {wo['date']}", size=8)
    T(c, x1 - 4, y - 8 * mm, co["name"], size=18, font="Helvetica-Bold", color=BLUE, align="r")
    T(c, x1 - 4, y - 13 * mm, co["tagline"], size=7, align="r")
    y -= 32 * mm
    rows = [("Project Name", wo["project_name"], "Job No.", wo["job_no"]),
            ("BOQ Item Description", wo["boq_item"], "W/O Ref.", wo["wo_ref"]),
            ("Trade", wo["trade"], "T.D. Ref.", wo["td_ref"]),
            ("Material", wo["material"], "Finish", wo["finish"]),
            ("Colour / Finish", wo["color"], "Revision", wo["revision"])]
    rh = 9 * mm
    for a, b, cc, dd in rows:
        y -= rh
        box(c, x0, y, (x1 - x0) * 0.18, rh, fill=GREY); T(c, x0 + 3, y + rh / 2 - 3, a, size=8, font="Helvetica-Bold")
        box(c, x0 + (x1 - x0) * 0.18, y, (x1 - x0) * 0.47, rh, fill=white); T(c, x0 + (x1 - x0) * 0.18 + 3, y + rh / 2 - 3, b, size=8)
        box(c, x0 + (x1 - x0) * 0.65, y, (x1 - x0) * 0.15, rh, fill=GREY); T(c, x0 + (x1 - x0) * 0.65 + 3, y + rh / 2 - 3, cc, size=8, font="Helvetica-Bold")
        box(c, x0 + (x1 - x0) * 0.80, y, (x1 - x0) * 0.20, rh, fill=white); T(c, x0 + (x1 - x0) * 0.80 + 3, y + rh / 2 - 3, dd, size=8)
    y -= 10 * mm
    # scope summary
    box(c, x0, y, x1 - x0, 7 * mm, fill=GREY); T(c, x0 + 3, y + 2.2 * mm, "Scope of Work - Item Summary", size=9, font="Helvetica-Bold")
    hdr = [("Sl", 0.06), ("Item Code", 0.20), ("Item Description", 0.40), ("Colour / Finish", 0.22), ("Qty", 0.12)]
    y -= 7 * mm; cx = x0
    for name, frac in hdr:
        box(c, cx, y, (x1 - x0) * frac, 7 * mm, fill=GREYL); T(c, cx + (x1 - x0) * frac / 2, y + 2.2 * mm, name, size=7, font="Helvetica-Bold", align="c"); cx += (x1 - x0) * frac
    for sl, (code, desc, qty) in enumerate(D["_summary"], 1):
        y -= 7 * mm; cx = x0
        for (name, frac), v in zip(hdr, [sl, code, desc, wo["color"], qty]):
            box(c, cx, y, (x1 - x0) * frac, 7 * mm, fill=white)
            al = "c" if name in ("Sl", "Qty") else "l"
            T(c, cx + (x1 - x0) * frac / 2 if al == "c" else cx + 2, y + 2.2 * mm, v, size=7, align=al); cx += (x1 - x0) * frac
    # signoff
    y -= 16 * mm; so = D["signoff"]; third = (x1 - x0) / 3
    for i, (lbl, who) in enumerate([("Prepared By", so["prepared_by"]), ("Checked By", so["checked_by"]), ("Approved By", so["approved_by"])]):
        box(c, x0 + i * third, y, third, 14 * mm, fill=white)
        T(c, x0 + i * third + 3, y + 14 * mm - 5, lbl, size=8, font="Helvetica-Bold")
        T(c, x0 + i * third + 3, y + 3, "Name : " + who, size=8)
    c.showPage()


# ================= PAGE 2: OUTPUT LIST =================
def page_output_list(c, D):
    rows = D["_ol_rows"]
    per = 26
    for pg in range(0, len(rows), per):
        W, H = landscape(A4); m = 10 * mm; x0, x1 = m, W - m; y = H - m
        co = D["company"]; wo = D["work_order"]
        T(c, x0, y - 4, co["name"], size=16, font="Helvetica-Bold", color=BLUE)
        T(c, (x0 + x1) / 2, y - 4, "Output List (OL)", size=14, font="Helvetica-Bold", align="c")
        box(c, x1 - 60 * mm, y - 18 * mm, 60 * mm, 16 * mm, fill=white)
        for i, (k, v) in enumerate([("Project", wo["project_name"]), ("Trade", wo["trade"]), ("Date", wo["date"]), ("T.D. Ref.", wo["td_ref"])]):
            T(c, x1 - 58 * mm, y - 5 - i * 4 * mm, f"{k}: {v}", size=7)
        y -= 22 * mm
        cols = [("S.N", 0.04), ("Part Number", 0.13), ("Description", 0.22), ("Colour", 0.22),
                ("W", 0.05), ("H", 0.05), ("Unit", 0.04), ("QTY", 0.05), ("Related Drawings", 0.20)]
        cx = x0
        for name, frac in cols:
            box(c, cx, y - 7 * mm, (x1 - x0) * frac, 7 * mm, fill=GREYL); T(c, cx + (x1 - x0) * frac / 2, y - 7 * mm + 2.3, name, size=7, font="Helvetica-Bold", align="c"); cx += (x1 - x0) * frac
        yy = y - 7 * mm
        for idx, r in enumerate(rows[pg:pg + per], pg + 1):
            yy -= 6.5 * mm; cx = x0
            vals = [idx, r["part"], r["desc"], r["color"], "-", r["height"], "MM", r["qty"], r["dwg"]]
            fillrow = GREYL if idx % 2 == 0 else white
            for (name, frac), v in zip(cols, vals):
                box(c, cx, yy, (x1 - x0) * frac, 6.5 * mm, fill=fillrow)
                al = "c" if name in ("S.N", "W", "H", "Unit", "QTY") else "l"
                T(c, cx + (x1 - x0) * frac / 2 if al == "c" else cx + 2, yy + 2, v, size=7, align=al); cx += (x1 - x0) * frac
        c.showPage()


# ================= PAGE 3: ELEVATION =================
def page_elevation(c, D):
    inp = D["_inp"]; bays = inp["bays_mm"]; rws = inp["rows_mm"]; Hm = inp["mullion_length_mm"]
    mull_marks = D["_bom"]["_marks"]["mullions"]; tran_marks = D["_bom"]["_marks"]["transoms"]
    W, H = landscape(A4); m = 10 * mm; x0, x1 = m, W - m
    ytop = H - m
    header_table(c, x0, x1, ytop)
    half = MODULE / 2
    xs = [0]
    for b in bays: xs.append(xs[-1] + b)
    ys = [0]
    for r in rws: ys.append(ys[-1] + r)
    Wel = xs[-1] + MODULE
    topY = 40 * mm; botY = 35 * mm
    availW = (x1 - x0) * 0.66; availH = (H - topY) - botY
    s = min(availW / Wel, availH / Hm)
    ox = x0 + 30 * mm; oy = botY
    def rc(xmm, wbot, wmm, hmm, fill):
        c.setFillColor(fill); c.setStrokeColor(black); c.setLineWidth(0.5)
        c.rect(ox + (xmm + half) * s, oy + wbot * s, wmm * s, hmm * s, fill=1, stroke=1)
    for xm in xs: rc(xm - half, 0, MODULE, Hm, ALU)
    for k, yb in enumerate(ys):
        y1 = 0 if k == 0 else (Hm - MODULE if k == len(ys) - 1 else yb - half)
        for i in range(len(bays)): rc(xs[i] + half, y1, bays[i] - MODULE, MODULE, ALU)
    # C-C dims (top)
    yC = oy + Hm * s + 6
    for i in range(len(bays)):
        dimH(c, ox + (xs[i] + half) * s, ox + (xs[i + 1] + half) * s, yC, f"{bays[i]} C-C", tick=2, size=7)
        dimH(c, ox + (xs[i] + MODULE) * s, ox + (xs[i + 1]) * s, yC - 5, f"{bays[i] - MODULE} TRANSOM", tick=1.5, size=6)
    # mullion mark labels
    for i, xm in enumerate(xs):
        c.saveState(); c.translate(ox + (xm + half) * s, oy + Hm * s * 0.4); c.rotate(90)
        T(c, 0, 0, mull_marks[i], size=7, font="Helvetica-Bold", align="c"); c.restoreState()
    # transom mark labels (box at first bay each level)
    for k, yb in enumerate(ys):
        if k == 0 or k == len(ys) - 1: continue
        T(c, ox + (xs[0] + bays[0] / 2 + half) * s, oy + yb * s + 2, tran_marks[0], size=6, align="c")
    dimV(c, oy, oy + Hm * s, ox - 8, f"{Hm} MULLION", tick=2, size=7)
    T(c, ox + Wel * s + 16, oy + Hm * s / 2, "LEVEL HEIGHT", size=9)
    title_block(c, D, x0, x1, D["work_order"]["project_name"], "ELEV-01")
    c.showPage()


# ================= PAGE 4: ASSEMBLY =================
def page_assembly(c, D, kind, comps, main, marks):
    W, H = landscape(A4); m = 10 * mm; x0, x1 = m, W - m
    header_table(c, x0, x1, H - m)
    T(c, x0 + 4, H - m - 30 * mm, f"{kind} ASSEMBLY  ({main})", size=12, font="Helvetica-Bold")
    # component table
    ty = H - m - 40 * mm
    box(c, x0, ty, (x1 - x0) * 0.5, 7 * mm, fill=GREY); T(c, x0 + 3, ty + 2.2 * mm, f"Components per {kind} assembly", size=9, font="Helvetica-Bold")
    cols = [("Code", 0.16), ("Description", 0.5), ("Qty", 0.12), ("Length (mm)", 0.22)]
    ty -= 7 * mm; cx = x0
    for name, frac in cols:
        box(c, cx, ty, (x1 - x0) * 0.5 * frac, 7 * mm, fill=GREYL); T(c, cx + (x1 - x0) * 0.5 * frac / 2, ty + 2.2 * mm, name, size=7, font="Helvetica-Bold", align="c"); cx += (x1 - x0) * 0.5 * frac
    for comp in comps:
        ty -= 6.5 * mm; cx = x0
        for (name, frac), v in zip(cols, [comp["code"], comp["desc"], comp["qty"], comp["len"]]):
            box(c, cx, ty, (x1 - x0) * 0.5 * frac, 6.5 * mm, fill=white)
            al = "c" if name in ("Qty",) else "l"
            T(c, cx + (x1 - x0) * 0.5 * frac / 2 if al == "c" else cx + 2, ty + 2, v, size=7, align=al); cx += (x1 - x0) * 0.5 * frac
    # schematic of assembly (right): main profile bar with component ticks
    sx = x0 + (x1 - x0) * 0.55; sw = (x1 - x0) * 0.4; sy = 60 * mm
    c.setFillColor(ALU); c.setStrokeColor(black); c.setLineWidth(0.8)
    c.rect(sx, sy, sw, 8 * mm, fill=1, stroke=1)
    T(c, sx + sw / 2, sy + 10 * mm, f"{main} assembly schematic", size=8, font="Helvetica-Bold", align="c")
    T(c, sx + sw / 2, sy - 6, "components fixed along the main profile", size=7, align="c")
    title_block(c, D, x0, x1, D["work_order"]["project_name"], "ASM-" + kind[:3])
    c.showPage()


# ================= PAGE 5: MACHINING (per part) =================
def page_machining(c, D, job, sk_no):
    W, H = landscape(A4); m = 10 * mm; x0, x1 = m, W - m
    header_table(c, x0, x1, H - m)
    prof = D["profiles"].get(job["code"], {"depth": 100, "face": 52, "name": job["code"]})
    L = job["length_mm"]; depth = prof["depth"]; face = prof["face"]
    role = job.get("role", "")
    # left ortho views, scaled
    vx = x0 + 6 * mm; vw = (x1 - x0) * 0.40
    sL = min((vw - 10 * mm) / L, 0.06)
    barlen = L * sL
    # TOP VIEW (length x depth)
    ty = H - m - 40 * mm
    sd = min(28 * mm / depth, 0.5)
    c.setFillColor(white); c.setStrokeColor(black); c.setLineWidth(0.7); c.rect(vx, ty, barlen, depth * sd, fill=1, stroke=1)
    dimH(c, vx, vx + barlen, ty - 4, f"{int(L)}", tick=2, size=7); dimV(c, ty, ty + depth * sd, vx - 5, f"{depth}", tick=1.5, size=6)
    T(c, vx + barlen / 2, ty - 10, "TOP VIEW  Scale 1:10", size=7, font="Helvetica-Bold", align="c")
    # FRONT VIEW (length x face) + machining holes
    fy = ty - 30 * mm
    c.setFillColor(white); c.setStrokeColor(black); c.setLineWidth(0.7)
    c.rect(vx, fy, barlen, face * sd, fill=1, stroke=1)
    holes = machining_marks(D, job)
    c.setFillColor(black)
    for hp in holes:
        xp = vx + hp * sL
        c.circle(xp, fy + face * sd / 2, 0.8, fill=1, stroke=0)
    dimH(c, vx, vx + barlen, fy - 4, f"{int(L)}", tick=2, size=7)
    T(c, vx + barlen / 2, fy - 10, f"FRONT VIEW  Scale 1:10   ({len(holes)} machining points)", size=7, font="Helvetica-Bold", align="c")
    # SIDE VIEW (section depth x face)
    syv = fy - 34 * mm
    ssc = min(26 * mm / max(depth, face), 0.4)
    c.setFillColor(ALU); c.rect(vx, syv, depth * ssc, face * ssc, fill=1, stroke=1)
    dimH(c, vx, vx + depth * ssc, syv - 4, f"{depth}", tick=1.5, size=6); dimV(c, syv, syv + face * ssc, vx - 4, f"{face}", tick=1.5, size=6)
    T(c, vx + depth * ssc / 2, syv - 10, "SIDE VIEW (Section)  Scale 1:5", size=7, font="Helvetica-Bold", align="c")

    # right tables
    tx = x0 + (x1 - x0) * 0.62; tw = (x1 - x0) * 0.36
    ty2 = H - m - 40 * mm
    def tbl(title, header, data):
        nonlocal ty2
        box(c, tx, ty2, tw, 6 * mm, fill=GREYL); T(c, tx + tw / 2, ty2 + 1.8 * mm, title, size=8, font="Helvetica-Bold", align="c"); ty2 -= 6 * mm
        cw = tw / len(header)
        for i, h in enumerate(header): box(c, tx + i * cw, ty2, cw, 5.5 * mm, fill=white); T(c, tx + i * cw + cw / 2, ty2 + 1.6 * mm, h, size=7, font="Helvetica-Bold", align="c")
        ty2 -= 5.5 * mm
        for row in data:
            for i, v in enumerate(row): box(c, tx + i * cw, ty2, cw, 5.5 * mm, fill=white); T(c, tx + i * cw + 2, ty2 + 1.6 * mm, v, size=7)
            ty2 -= 5.5 * mm
        ty2 -= 5 * mm
    tbl(f"Part List for each {role.title() or 'Part'}", ["Type", "Count"],
        [[f"{job['code']}-{depth}mm", "1"]] + [[mc[0], str(mc[1])] for mc in machining_components(D, job)])
    tbl(job["name"], ["Type", "Count", "Length"], [[f"{job['code']}-{depth}mm", "1", str(int(L))]])
    tbl(f"Assembly Schedule {job['name']}", ["Type", "Count", "Remarks"],
        [[job["name"], str(job["qty"]), "As Shown"]])
    title_block(c, D, x0, x1, D["work_order"]["project_name"], sk_no)
    c.showPage()


def machining_marks(D, job):
    inp = D["_inp"]
    if job["role"] == "mullion":
        return levels_of(inp)
    if job["role"] == "transom":
        d = TOGGLE_F / (inp["wind_pressure_pa"] * min(job["length_mm"] + MODULE - GLJ, 1e9) / 1000 / 2) * 1000
        glass_w = job["length_mm"] + MODULE - GLJ
        pts = [30, job["length_mm"] - 30]
        pts += toggle_pts(glass_w, d)
        return sorted(pts)
    return []


def machining_components(D, job):
    if job["role"] == "mullion":
        reinforced = D["_inp"].get("steel_reinforcement", "None") not in (None, "None", "")
        dia = 10 if reinforced else 4
        n = len(levels_of(D["_inp"])) * 3
        return [(f"Connector hole ø{dia}", n)]
    if job["role"] == "transom":
        return [("End hole ø5.2", 4), ("Toggle hole ø5.5", "as dist.")]
    return []


def build(D, out_path):
    bom = D["_bom"]; inp = D["_inp"]
    # build OL rows + summary
    color = D["work_order"]["color"]
    ol = []
    jobs = jobs_from_bom(bom)
    sk_map = {}
    sk_i = {"mullion": 200, "transom": 100, "cleat": 300, "isolator": 400}
    for j in jobs:
        role = j["role"]; sk_i[role] = sk_i.get(role, 500) + 1
        sk = f"SK-{sk_i[role]}"; sk_map[j["name"]] = sk
        prof = D["profiles"].get(j["code"], {"name": j["code"]})
        ol.append({"part": j["name"], "desc": f"{j['code']}-{prof['name']}", "color": color,
                   "height": int(j["length_mm"]), "qty": j["qty"], "dwg": sk})
    D["_ol_rows"] = ol
    nM = sum(j["qty"] for j in jobs if j["role"] == "mullion")
    nT = sum(j["qty"] for j in jobs if j["role"] == "transom")
    D["_summary"] = [(inp.get("project", "CW"), "CURTAINWALL MULLION", str(nM)),
                     (inp.get("project", "CW"), "CURTAINWALL TRANSOM", str(nT))]

    c = canvas.Canvas(out_path, pagesize=A4)
    page_cover(c, D)
    c.setPageSize(landscape(A4)); page_output_list(c, D)
    c.setPageSize(landscape(A4)); page_elevation(c, D)
    # assembly pages
    inf_gasket = "JM010"
    mull_comps = [{"code": inp["mullion"], "desc": "Mullion profile", "qty": 1, "len": int(inp["mullion_length_mm"])},
                  {"code": "SG043", "desc": "Isolator", "qty": 1, "len": int(inp["mullion_length_mm"])},
                  {"code": "TMX5017", "desc": "Foam gasket", "qty": 1, "len": int(inp["mullion_length_mm"])},
                  {"code": "FM093", "desc": "Transom cleat", "qty": len(levels_of(inp)), "len": 126}]
    if inp.get("steel_reinforcement", "None") not in (None, "None", ""):
        mull_comps.insert(1, {"code": "STEEL", "desc": f"Steel reinf {inp['steel_reinforcement']}", "qty": 1, "len": int(inp["mullion_length_mm"])})
    c.setPageSize(landscape(A4)); page_assembly(c, D, "MULLION", mull_comps, inp["mullion"], bom["_marks"]["mullions"])
    tran_comps = [{"code": inp["transom"], "desc": "Transom profile", "qty": 1, "len": "= bay-52"},
                  {"code": "TCM014", "desc": "End seal", "qty": 2, "len": "-"},
                  {"code": "TVE101", "desc": "Fixing screw", "qty": 4, "len": "-"}]
    c.setPageSize(landscape(A4)); page_assembly(c, D, "TRANSOM", tran_comps, inp["transom"], bom["_marks"]["transoms"])
    # machining pages
    for j in jobs:
        c.setPageSize(landscape(A4)); page_machining(c, D, j, sk_map[j["name"]])
    c.save(); return out_path


def main():
    args = sys.argv[1:]
    tpl = args[0] if args and not args[0].startswith("-") else "fwr_template.json"
    out = None; bom_path = None
    for i, a in enumerate(args):
        if a == "-o": out = args[i + 1]
        if a == "--bom": bom_path = args[i + 1]
    D = json.load(open(tpl))
    if not bom_path:
        print("ERROR: --bom <bom.json> required (provides members, part list, layout)."); return
    raw = json.load(open(bom_path))
    base = os.path.dirname(os.path.abspath(tpl))
    sys.path.insert(0, base)
    import engine
    bom = engine.generate_bom(raw["inputs"])   # regenerate to get _marks + members
    D["_bom"] = bom; D["_inp"] = raw["inputs"]
    if D["work_order"]["project_name"] in ("________", ""):
        D["work_order"]["project_name"] = raw["inputs"].get("project", "________")
    global RULES
    rp = os.path.join(base, "machining_rules.json")
    if os.path.exists(rp): RULES = json.load(open(rp))
    if not out:
        out = os.path.join(base, "output", "FWR_" + (D["work_order"]["project_name"].replace(" ", "_") or "demo") + ".pdf")
        os.makedirs(os.path.dirname(out), exist_ok=True)
    build(D, out)
    jobs = jobs_from_bom(bom)
    print("FWR PDF ->", out)
    print(f"  pages: cover + output list + elevation + 2 assembly + {len(jobs)} machining")


if __name__ == "__main__":
    main()
