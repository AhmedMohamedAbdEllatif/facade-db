"""
Facade AI - GCL (Glass Cutting List) PDF generator
Produces a printable multi-page PDF:
  Page 1  : Fabrication Order (FWR) cover
  Page 2  : Glass Cutting List table (+ make-up header + WT reference legend)
  Page 3+ : one page per glass type - dimensioned rectangle + full spec table

Usage:
  python3 gcl_generator.py gcl_template.json                # use glass_list in template
  python3 gcl_generator.py gcl_template.json --bom bom.json # auto-fill rows from a project BOM
  python3 gcl_generator.py gcl_template.json -o out.pdf
"""
import json, os, sys
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.colors import HexColor, black, white
from reportlab.pdfgen import canvas

GREEN = HexColor("#cfe2c0")
GREEN_D = HexColor("#7faf5a")
GREY = HexColor("#d9d9d9")
YELLOW = HexColor("#ffff66")
ORANGE = HexColor("#fbe2cf")
LINE = HexColor("#333333")
mm = 72 / 25.4


# ---------- low-level helpers ----------
def box(c, x, y, w, h, fill=None, stroke=LINE, lw=0.7):
    if fill is not None:
        c.setFillColor(fill); c.rect(x, y, w, h, fill=1, stroke=0)
    c.setStrokeColor(stroke); c.setLineWidth(lw); c.rect(x, y, w, h, fill=0, stroke=1)


def txt(c, x, y, s, size=8, font="Helvetica", color=black, align="l"):
    c.setFillColor(color); c.setFont(font, size)
    if align == "c": c.drawCentredString(x, y, str(s))
    elif align == "r": c.drawRightString(x, y, str(s))
    else: c.drawString(x, y, str(s))


def labelcell(c, x, y, w, h, label, value, lw_frac=0.42, lblsize=8, valsize=8, lblfill=GREEN):
    box(c, x, y, w * lw_frac, h, fill=lblfill)
    box(c, x + w * lw_frac, y, w * (1 - lw_frac), h, fill=white)
    txt(c, x + 4, y + h / 2 - 3, label, size=lblsize, font="Helvetica-Bold")
    txt(c, x + w * lw_frac + 5, y + h / 2 - 3, value, size=valsize)


# ---------- page 1: FWR cover ----------
def page_cover(c, D):
    W, H = A4
    m = 18 * mm
    x0, x1 = m, W - m
    y = H - m
    fwr = D["fwr"]
    # top band
    bh = 13 * mm
    colL = (x1 - x0) * 0.46
    rows = [("Client Ref#", fwr["client_ref"]), ("Dome Ref#", fwr["dome_ref"]),
            ("Revision", fwr["revision"]), ("Date of submission", fwr["date_of_submission"])]
    rh = bh / 4 * 1.6
    yy = y - rh
    for lbl, val in rows:
        labelcell(c, x0, yy, colL, rh, lbl, val)
        yy -= rh
    # center title + logo
    cx0 = x0 + colL
    cw = (x1 - x0) - colL
    box(c, cx0, yy + rh, cw * 0.62, rh * 4, fill=white)
    txt(c, cx0 + cw * 0.31, yy + rh + rh * 2 + 4, "Fabrication Order", size=15, font="Helvetica-Bold", align="c")
    txt(c, cx0 + cw * 0.31, yy + rh + rh * 2 - 13, "(FWR)", size=13, font="Helvetica-Bold", align="c")
    box(c, cx0 + cw * 0.62, yy + rh, cw * 0.38, rh * 4, fill=white)
    txt(c, cx0 + cw * 0.81, yy + rh + rh * 2 + 6, D["company"]["name"], size=20, font="Helvetica-Bold", color=GREEN_D, align="c")
    txt(c, cx0 + cw * 0.81, yy + rh + rh * 2 - 8, D["company"]["tagline"], size=6.5, align="c")
    y = yy - 6 * mm

    # project block
    pr = [("Project Code:", fwr["project_code"]), ("Project Name:", fwr["project_name"]),
          ("Location :", fwr["location"]), ("Fabrication Type:", fwr["fabrication_type"]),
          ("Description :", fwr["description"])]
    rh = 7 * mm
    for lbl, val in pr:
        y -= rh
        labelcell(c, x0, y, x1 - x0, rh, lbl, val, lw_frac=0.22)
    y -= 8 * mm

    # content checklist header
    rh = 7 * mm
    box(c, x0, y, x1 - x0, rh, fill=GREEN)
    txt(c, x0 + 4, y + rh / 2 - 3, "Content Check list", size=9, font="Helvetica-Bold")
    cl = D["checklist"]
    items = [("1", "Total Quantity", D["_totals"]["qty_txt"]),
             ("2", "Total Area", D["_totals"]["area_txt"]),
             ("3", "Material Type & Colour", cl["material_type_colour"]),
             ("4", "Area of Application", cl["area_of_application"]),
             ("5", "Approved Shop Drawing", cl["approved_shop_drawing"]),
             ("6", "Material Submittal", cl["material_submittal"]),
             ("7", "Structural Calculation", cl["structural_calculation"]),
             ("8", "Optimization", cl["optimization"])]
    rh = 8 * mm
    for n, lbl, val in items:
        y -= rh
        box(c, x0, y, 7 * mm, rh, fill=white); txt(c, x0 + 2.5 * mm, y + rh / 2 - 3, n, align="c")
        box(c, x0 + 7 * mm, y, 48 * mm, rh, fill=white); txt(c, x0 + 9 * mm, y + rh / 2 - 3, lbl, size=8, font="Helvetica-Bold")
        box(c, x0 + 7 * mm + 48 * mm, y, (x1 - x0) - 7 * mm - 48 * mm, rh, fill=white)
        txt(c, x0 + 7 * mm + 50 * mm, y + rh / 2 - 3, val, size=8)
    y -= 9 * mm

    # signoff
    so = D["signoff"]
    half = (x1 - x0) / 2
    box(c, x0, y, half, 7 * mm, fill=ORANGE); txt(c, x0 + half / 2, y + 2.2 * mm, "Preparing", size=9, font="Helvetica-Bold", align="c")
    box(c, x0 + half, y, half, 7 * mm, fill=ORANGE); txt(c, x0 + half + half / 2, y + 2.2 * mm, "Approval", size=9, font="Helvetica-Bold", align="c")
    y -= 22 * mm
    box(c, x0, y, half, 22 * mm); box(c, x0 + half, y, half / 2, 22 * mm); box(c, x0 + half + half / 2, y, half / 2, 22 * mm)
    txt(c, x0 + 3, y + 18 * mm, f"Prepared By : {so['prepared_by']}", size=8)
    txt(c, x0 + 3, y + 3 * mm, f"Date: {so['date']}", size=8)
    txt(c, x0 + half + 3, y + 18 * mm, f"Checked By : {so['checked_by']}", size=8)
    txt(c, x0 + half + half / 2 + 3, y + 18 * mm, f"Approved By : {so['approved_by']}", size=8)
    c.showPage()


# ---------- page 2: cutting list table ----------
def page_list(c, D):
    W, H = landscape(A4)
    m = 12 * mm
    x0, x1 = m, W - m
    y = H - m
    txt(c, x0, y - 6, "GLASS CUTTING LIST", size=14, font="Helvetica-Bold")
    txt(c, x1, y - 6, D["company"]["name"], size=14, font="Helvetica-Bold", color=GREEN_D, align="r")
    y -= 12 * mm

    gm = D["glass_make_up"]; iss = D["issue"]; fwr = D["fwr"]
    hdr = [("Project Name :", fwr["project_name"], "Job Number :", iss["job_number"]),
           ("Total Qty.:", D["_totals"]["qty_txt"], "Total Sqm.:", D["_totals"]["area_txt"]),
           ("Glass Type :", gm["glass_type"], "Issue Date :", iss["issue_date"]),
           ("Outer Pane :", gm["outer_pane"], "Ref.Number :", iss["ref_number"]),
           ("Airspacer/PVB :", gm["airspacer_pvb"], "Del.Location :", iss["del_location"]),
           ("Inner Pane :", gm["inner_pane"], "", "")]
    rh = 6.5 * mm
    cw = (x1 - x0)
    for a, b, cc, d in hdr:
        y -= rh
        labelcell(c, x0, y, cw * 0.62, rh, a, b, lw_frac=0.18, lblfill=GREEN)
        if cc:
            labelcell(c, x0 + cw * 0.62, y, cw * 0.38, rh, cc, d, lw_frac=0.34, lblfill=GREEN)
        else:
            box(c, x0 + cw * 0.62, y, cw * 0.38, rh, fill=white)
    y -= 6 * mm

    # table header
    cols = [("Sl", 0.05), ("Glass Code", 0.16), ("Width", 0.10), ("Height", 0.10),
            ("Qty.", 0.07), ("Sqm.", 0.10), ("Glass Cutting Dwg. Ref.", 0.22), ("Remarks", 0.20)]
    rh = 7 * mm
    y -= rh
    cx = x0
    for name, frac in cols:
        box(c, cx, y, cw * frac, rh, fill=GREY)
        txt(c, cx + cw * frac / 2, y + rh / 2 - 3, name, size=8, font="Helvetica-Bold", align="c")
        cx += cw * frac
    # size sub-header note row could be added; keep simple
    rh = 7 * mm
    for i, g in enumerate(D["glass_list"], 1):
        y -= rh
        sqm = g["width"] * g["height"] / 1e6 * g["qty"]
        vals = [i, g["code"], g["width"], g["height"], g["qty"], f"{sqm:.4f}", g.get("dwg_ref", ""), g.get("remarks", "")]
        cx = x0
        for (name, frac), v in zip(cols, vals):
            box(c, cx, y, cw * frac, rh, fill=white)
            al = "c" if name in ("Sl", "Width", "Height", "Qty.", "Sqm.") else "l"
            xx = cx + cw * frac / 2 if al == "c" else cx + 3
            txt(c, xx, y + rh / 2 - 3, v, size=8, align=al)
            cx += cw * frac
    # legend note
    y -= 10 * mm
    box(c, x0, y, cw, 7 * mm, fill=YELLOW)
    txt(c, x0 + cw / 2, y + 2.2 * mm, "This Section only for WT Reference  -  Notching & Holes: provide detailed drawings  |  Edge: Flat/Polished/Round/Bull-nose/Mitred/Beveled  |  Temper: ANN / HS / FT", size=8, font="Helvetica-Bold", align="c")
    c.showPage()


# ---------- per-glass drawing page ----------
def page_glass(c, D, g, idx):
    W, H = A4
    m = 16 * mm
    x0, x1 = m, W - m
    y = H - m
    txt(c, x0, y - 4, f"GLASS DETAIL  -  {g['code']}", size=14, font="Helvetica-Bold")
    txt(c, x1, y - 4, f"{D['fwr']['project_name']}", size=9, align="r")
    txt(c, x1, y - 18, f"Ref: {g.get('dwg_ref','')}", size=9, align="r")
    y -= 14 * mm

    # ---- dimensioned rectangle (left) ----
    draw_w = (x1 - x0) * 0.52
    draw_h = 150 * mm
    dx0, dy0 = x0, y - draw_h
    box(c, dx0, dy0, draw_w, draw_h, fill=HexColor("#fbfbfb"))
    gw, gh = g["width"], g["height"]
    pad = 26 * mm
    s = min((draw_w - 2 * pad) / gw, (draw_h - 2 * pad) / gh)
    pw, ph = gw * s, gh * s
    px = dx0 + (draw_w - pw) / 2
    py = dy0 + (draw_h - ph) / 2
    c.setFillColor(HexColor("#cfe6f5")); c.setStrokeColor(HexColor("#2b6c8f")); c.setLineWidth(1.2)
    c.rect(px, py, pw, ph, fill=1, stroke=1)
    txt(c, px + pw / 2, py + ph / 2, g["code"], size=11, font="Helvetica-Bold", color=HexColor("#1a4a63"), align="c")
    # width dim (bottom)
    dyb = py - 9 * mm
    c.setStrokeColor(black); c.setLineWidth(0.6)
    c.line(px, py, px, dyb - 2); c.line(px + pw, py, px + pw, dyb - 2)
    c.line(px, dyb, px + pw, dyb)
    txt(c, px + pw / 2, dyb + 2, f"{gw} mm", size=9, font="Helvetica-Bold", align="c")
    # height dim (left)
    dxl = px - 9 * mm
    c.line(px, py, dxl - 2, py); c.line(px, py + ph, dxl - 2, py + ph)
    c.line(dxl, py, dxl, py + ph)
    c.saveState(); c.translate(dxl - 2, py + ph / 2); c.rotate(90)
    txt(c, 0, 2, f"{gh} mm", size=9, font="Helvetica-Bold", align="c"); c.restoreState()
    txt(c, dx0 + draw_w / 2, dy0 + 4, "Glass elevation (viewed from outside) - NOT TO SCALE", size=7, color=HexColor("#666"), align="c")

    # ---- full spec table (right) ----
    tx0 = x0 + draw_w + 6 * mm
    tw = x1 - tx0
    sqm = gw * gh / 1e6
    rows = [("Glass Code", g["code"]),
            ("Width (mm)", gw), ("Height (mm)", gh),
            ("Quantity", g["qty"]), ("Area each (m²)", f"{sqm:.4f}"),
            ("Total area (m²)", f"{sqm * g['qty']:.4f}"),
            ("Make-up", g.get("make_up", D["defaults"].get("make_up", "________"))),
            ("Edge work", g.get("edge", D["defaults"]["edge"])),
            ("Tempering", g.get("tempering", D["defaults"]["tempering"])),
            ("Notching & Holes", g.get("notching", D["defaults"]["notching"])),
            ("Remarks", g.get("remarks", ""))]
    rh = 11 * mm
    ty = y
    box(c, tx0, ty - rh, tw, rh, fill=GREEN); txt(c, tx0 + 4, ty - rh / 2 - 3, "GLASS SPECIFICATION", size=9, font="Helvetica-Bold")
    ty -= rh
    for lbl, val in rows:
        ty -= rh
        labelcell(c, tx0, ty, tw, rh, lbl, val, lw_frac=0.42, lblsize=8, valsize=8, lblfill=GREY)

    # title block bottom
    by = m
    iss = D["issue"]; so = D["signoff"]
    box(c, x0, by, x1 - x0, 16 * mm, fill=white)
    txt(c, x0 + 4, by + 11 * mm, f"Project: {D['fwr']['project_name']}   |   Code: {D['fwr']['project_code']}", size=8)
    txt(c, x0 + 4, by + 6 * mm, f"GCL Ref: {iss['ref_number']}   |   Issue: {iss['issue_date']}   |   Sheet {idx}", size=8)
    txt(c, x1 - 4, by + 11 * mm, f"Prepared: {so['prepared_by']}", size=8, align="r")
    txt(c, x1 - 4, by + 6 * mm, f"Approved: {so['approved_by']}", size=8, align="r")
    c.showPage()


def compute_totals(D):
    qty = sum(g["qty"] for g in D["glass_list"])
    area = sum(g["width"] * g["height"] / 1e6 * g["qty"] for g in D["glass_list"])
    D["_totals"] = {"qty": qty, "area": area,
                    "qty_txt": f"{qty} Panels", "area_txt": f"{area:.2f} m2"}


def build(D, out_path):
    compute_totals(D)
    c = canvas.Canvas(out_path, pagesize=A4)
    page_cover(c, D)
    c.setPageSize(landscape(A4)); page_list(c, D)
    c.setPageSize(A4)
    for i, g in enumerate(D["glass_list"], 1):
        page_glass(c, D, g, i)
    c.save()
    return out_path


def main():
    args = sys.argv[1:]
    tpl = args[0] if args and not args[0].startswith("-") else "gcl_template.json"
    out = None; bom = None
    for i, a in enumerate(args):
        if a == "-o": out = args[i + 1]
        if a == "--bom": bom = args[i + 1]
    D = json.load(open(tpl))
    if bom:
        b = json.load(open(bom))
        gl = b.get("glass_list", b.get("inputs", {}).get("glass_list"))
        if gl:
            D["glass_list"] = [{"code": x["name"], "width": x["width_mm"], "height": x["height_mm"],
                                "qty": x["qty"], "dwg_ref": f"SKETCH-{i:03d}",
                                "make_up": D["defaults"].get("make_up", "________"),
                                "edge": D["defaults"]["edge"], "tempering": D["defaults"]["tempering"],
                                "notching": D["defaults"]["notching"], "remarks": ""}
                               for i, x in enumerate(gl, 1)]
    if not out:
        base = os.path.dirname(os.path.abspath(tpl))
        out = os.path.join(base, "output", "GCL_" + (D["fwr"]["project_code"].replace("_", "") or "demo") + ".pdf")
        os.makedirs(os.path.dirname(out), exist_ok=True)
    build(D, out)
    print("GCL PDF ->", out, f"({2 + len(D['glass_list'])} pages: cover + list + {len(D['glass_list'])} glass)")


if __name__ == "__main__":
    main()
