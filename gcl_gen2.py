"""
Facade AI - GCL PDF generator v2 (shop-drawing per-glass pages)
Per-glass page (landscape) now matches the Walltech SKETCH layout:
  - Glass External Elevation with TOGGLE positions + dimension chains
  - Section + Glass Plan strips
  - Glass make-up cross-section detail (outer / airspacer / inner thickness)
  - U-insert detail (TMX2422 / LA024) with length + qty
  - title block
Cover + cutting-list pages unchanged in spirit.

Usage:
  python3 gcl_gen2.py gcl_template.json [--bom bom.json] [-o out.pdf]
"""
import json, os, sys, math
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.colors import HexColor, black, white
from reportlab.pdfgen import canvas

GREEN = HexColor("#cfe2c0"); GREEN_D = HexColor("#7faf5a"); GREY = HexColor("#d9d9d9")
YELLOW = HexColor("#ffff66"); ORANGE = HexColor("#fbe2cf"); BLUEG = HexColor("#cfe6f5")
GLASS_BLUE = HexColor("#bcd6ea"); mm = 72 / 25.4
EDGE_MIN = 100; TOGGLE_F = 600.0; INSERT_DEDUCT = 115


def box(c, x, y, w, h, fill=None, lw=0.6):
    if fill is not None: c.setFillColor(fill); c.rect(x, y, w, h, fill=1, stroke=0)
    c.setStrokeColor(HexColor("#333333")); c.setLineWidth(lw); c.rect(x, y, w, h, fill=0, stroke=1)


def txt(c, x, y, s, size=8, font="Helvetica", color=black, align="l"):
    c.setFillColor(color); c.setFont(font, size)
    if align == "c": c.drawCentredString(x, y, str(s))
    elif align == "r": c.drawRightString(x, y, str(s))
    else: c.drawString(x, y, str(s))


def labelcell(c, x, y, w, h, label, value, lw_frac=0.42, fill=GREEN, sz=8):
    box(c, x, y, w * lw_frac, h, fill=fill); box(c, x + w * lw_frac, y, w * (1 - lw_frac), h, fill=white)
    txt(c, x + 4, y + h / 2 - 3, label, size=sz, font="Helvetica-Bold")
    txt(c, x + w * lw_frac + 5, y + h / 2 - 3, value, size=sz)


# ---------- toggle distribution ----------
def toggle_layout(gw, gh, wind):
    x = min(gw, gh) / 1000.0
    d = TOGGLE_F / (wind * x / 2.0) * 1000.0
    def npts(side):
        span = side - 2 * EDGE_MIN
        return 2 if span <= 0 else max(2, math.ceil(span / d) + 1)
    nw, nh = npts(gw), npts(gh)
    sw = (gw - 2 * EDGE_MIN) / (nw - 1)
    sh = (gh - 2 * EDGE_MIN) / (nh - 1)
    return nw, nh, sw, sh, d


# ---------- dimension helpers (canvas, mm units already applied) ----------
def dim_line_h(c, x1, x2, y, label, tick=2.0, size=7):
    c.setStrokeColor(black); c.setLineWidth(0.4)
    c.line(x1, y, x2, y)
    c.line(x1, y - tick, x1, y + tick); c.line(x2, y - tick, x2, y + tick)
    txt(c, (x1 + x2) / 2, y + 1.5, label, size=size, align="c")


def dim_line_v(c, y1, y2, x, label, tick=2.0, size=7):
    c.setStrokeColor(black); c.setLineWidth(0.4)
    c.line(x, y1, x, y2)
    c.line(x - tick, y1, x + tick, y1); c.line(x - tick, y2, x + tick, y2)
    c.saveState(); c.translate(x - 1.5, (y1 + y2) / 2); c.rotate(90)
    txt(c, 0, 0, label, size=size, align="c"); c.restoreState()


# ---------- pages: cover & list (compact, same as v1) ----------
def page_cover(c, D):
    W, H = A4; m = 18 * mm; x0, x1 = m, W - m; y = H - m; fwr = D["fwr"]
    colL = (x1 - x0) * 0.46; rh = 13 * mm / 4 * 1.6; yy = y - rh
    for lbl, val in [("Client Ref#", fwr["client_ref"]), ("Dome Ref#", fwr["dome_ref"]),
                     ("Revision", fwr["revision"]), ("Date of submission", fwr["date_of_submission"])]:
        labelcell(c, x0, yy, colL, rh, lbl, val); yy -= rh
    cx0 = x0 + colL; cw = (x1 - x0) - colL
    box(c, cx0, yy + rh, cw * 0.62, rh * 4, fill=white)
    txt(c, cx0 + cw * 0.31, yy + rh + rh * 2 + 4, "Fabrication Order", size=15, font="Helvetica-Bold", align="c")
    txt(c, cx0 + cw * 0.31, yy + rh + rh * 2 - 13, "(FWR)", size=13, font="Helvetica-Bold", align="c")
    box(c, cx0 + cw * 0.62, yy + rh, cw * 0.38, rh * 4, fill=white)
    txt(c, cx0 + cw * 0.81, yy + rh + rh * 2 + 6, D["company"]["name"], size=20, font="Helvetica-Bold", color=GREEN_D, align="c")
    txt(c, cx0 + cw * 0.81, yy + rh + rh * 2 - 8, D["company"]["tagline"], size=6.5, align="c")
    y = yy - 6 * mm
    for lbl, val in [("Project Code:", fwr["project_code"]), ("Project Name:", fwr["project_name"]),
                     ("Location :", fwr["location"]), ("Fabrication Type:", fwr["fabrication_type"]),
                     ("Description :", fwr["description"])]:
        y -= 7 * mm; labelcell(c, x0, y, x1 - x0, 7 * mm, lbl, val, lw_frac=0.22)
    y -= 8 * mm; box(c, x0, y, x1 - x0, 7 * mm, fill=GREEN); txt(c, x0 + 4, y + 7 * mm / 2 - 3, "Content Check list", size=9, font="Helvetica-Bold")
    cl = D["checklist"]
    items = [("1", "Total Quantity", D["_totals"]["qty_txt"]), ("2", "Total Area", D["_totals"]["area_txt"]),
             ("3", "Material Type & Colour", cl["material_type_colour"]), ("4", "Area of Application", cl["area_of_application"]),
             ("5", "Approved Shop Drawing", cl["approved_shop_drawing"]), ("6", "Material Submittal", cl["material_submittal"]),
             ("7", "Structural Calculation", cl["structural_calculation"]), ("8", "Optimization", cl["optimization"])]
    for n, lbl, val in items:
        y -= 8 * mm
        box(c, x0, y, 7 * mm, 8 * mm, fill=white); txt(c, x0 + 3.5 * mm, y + 8 * mm / 2 - 3, n, align="c")
        box(c, x0 + 7 * mm, y, 48 * mm, 8 * mm, fill=white); txt(c, x0 + 9 * mm, y + 8 * mm / 2 - 3, lbl, size=8, font="Helvetica-Bold")
        box(c, x0 + 55 * mm, y, (x1 - x0) - 55 * mm, 8 * mm, fill=white); txt(c, x0 + 57 * mm, y + 8 * mm / 2 - 3, val, size=8)
    y -= 9 * mm; so = D["signoff"]; half = (x1 - x0) / 2
    box(c, x0, y, half, 7 * mm, fill=ORANGE); txt(c, x0 + half / 2, y + 2.2 * mm, "Preparing", size=9, font="Helvetica-Bold", align="c")
    box(c, x0 + half, y, half, 7 * mm, fill=ORANGE); txt(c, x0 + half + half / 2, y + 2.2 * mm, "Approval", size=9, font="Helvetica-Bold", align="c")
    y -= 22 * mm; box(c, x0, y, half, 22 * mm); box(c, x0 + half, y, half / 2, 22 * mm); box(c, x0 + half + half / 2, y, half / 2, 22 * mm)
    txt(c, x0 + 3, y + 18 * mm, f"Prepared By : {so['prepared_by']}", size=8); txt(c, x0 + 3, y + 3 * mm, f"Date: {so['date']}", size=8)
    txt(c, x0 + half + 3, y + 18 * mm, f"Checked By : {so['checked_by']}", size=8)
    txt(c, x0 + half + half / 2 + 3, y + 18 * mm, f"Approved By : {so['approved_by']}", size=8)
    c.showPage()


def page_list(c, D):
    W, H = landscape(A4); m = 12 * mm; x0, x1 = m, W - m; y = H - m
    txt(c, x0, y - 6, "GLASS CUTTING LIST", size=14, font="Helvetica-Bold")
    txt(c, x1, y - 6, D["company"]["name"], size=14, font="Helvetica-Bold", color=GREEN_D, align="r"); y -= 12 * mm
    gm = D["glass_make_up"]; iss = D["issue"]; fwr = D["fwr"]; cw = x1 - x0
    for a, b, cc, dd in [("Project Name :", fwr["project_name"], "Job Number :", iss["job_number"]),
                         ("Total Qty.:", D["_totals"]["qty_txt"], "Total Sqm.:", D["_totals"]["area_txt"]),
                         ("Glass Type :", gm["glass_type"], "Issue Date :", iss["issue_date"]),
                         ("Outer Pane :", gm["outer_pane"], "Ref.Number :", iss["ref_number"]),
                         ("Airspacer/PVB :", gm["airspacer_pvb"], "Del.Location :", iss["del_location"]),
                         ("Inner Pane :", gm["inner_pane"], "", "")]:
        y -= 6.5 * mm; labelcell(c, x0, y, cw * 0.62, 6.5 * mm, a, b, lw_frac=0.18)
        if cc: labelcell(c, x0 + cw * 0.62, y, cw * 0.38, 6.5 * mm, cc, dd, lw_frac=0.34)
        else: box(c, x0 + cw * 0.62, y, cw * 0.38, 6.5 * mm, fill=white)
    y -= 6 * mm
    cols = [("Sl", 0.05), ("Glass Code", 0.16), ("Width", 0.10), ("Height", 0.10), ("Qty.", 0.07), ("Sqm.", 0.10), ("Glass Cutting Dwg. Ref.", 0.22), ("Remarks", 0.20)]
    y -= 7 * mm; cx = x0
    for name, frac in cols:
        box(c, cx, y, cw * frac, 7 * mm, fill=GREY); txt(c, cx + cw * frac / 2, y + 7 * mm / 2 - 3, name, size=8, font="Helvetica-Bold", align="c"); cx += cw * frac
    for i, g in enumerate(D["glass_list"], 1):
        y -= 7 * mm; cx = x0; sqm = g["width"] * g["height"] / 1e6 * g["qty"]
        vals = [i, g["code"], g["width"], g["height"], g["qty"], f"{sqm:.4f}", g.get("dwg_ref", ""), g.get("remarks", "")]
        for (name, frac), v in zip(cols, vals):
            box(c, cx, y, cw * frac, 7 * mm, fill=white)
            al = "c" if name in ("Sl", "Width", "Height", "Qty.", "Sqm.") else "l"
            txt(c, cx + cw * frac / 2 if al == "c" else cx + 3, y + 7 * mm / 2 - 3, v, size=8, align=al); cx += cw * frac
    y -= 10 * mm; box(c, x0, y, cw, 7 * mm, fill=YELLOW)
    txt(c, x0 + cw / 2, y + 2.2 * mm, "This Section only for WT Reference  -  Notching & Holes: provide detailed drawings  |  Edge: Flat/Polished/Round/Bull-nose/Mitred/Beveled  |  Temper: ANN / HS / FT", size=8, font="Helvetica-Bold", align="c")
    c.showPage()


# ---------- per-glass shop drawing (landscape) ----------
def page_glass(c, D, g, idx):
    W, H = landscape(A4); m = 10 * mm; x0, x1 = m, W - m
    sec = D.get("glass_section", {"outer_mm": 8, "air_mm": 16, "inner_mm": 6})
    wind = D.get("wind_pressure_pa", 1800)
    gw, gh = g["width"], g["height"]
    nw, nh, sw, sh, d = toggle_layout(gw, gh, wind)

    # top header strip (part table)
    th = 9 * mm; ty = H - m - th
    hdr = [("Rev", "00", 0.05), ("Checked", D["signoff"]["checked_by"], 0.10), ("Part Number", g["code"], 0.16),
           ("Total Qty.", str(g["qty"]), 0.10), ("Assemble on", "Curtain Wall", 0.22), ("Remarks", g.get("remarks", ""), 0.37)]
    cx = x0
    for name, val, frac in hdr:
        w = (x1 - x0) * frac
        box(c, cx, ty + th / 2, w, th / 2, fill=GREY); txt(c, cx + 2, ty + th / 2 + 2, name, size=7, font="Helvetica-Bold")
        box(c, cx, ty, w, th / 2, fill=white); txt(c, cx + 2, ty + 2, val, size=7); cx += w
    top = ty - 4 * mm

    # ===== Glass External Elevation (center) =====
    ew_box_x = x0 + 95 * mm; ew_box_w = 120 * mm
    eb_y = 95 * mm; eb_h = 95 * mm
    avail_w = ew_box_w - 40 * mm; avail_h = eb_h - 40 * mm
    s = min(avail_w / gw, avail_h / gh)
    pw, ph = gw * s, gh * s
    ex = ew_box_x + (ew_box_w - pw) / 2
    ey = eb_y + (eb_h - ph) / 2
    c.setFillColor(white); c.setStrokeColor(black); c.setLineWidth(1.0); c.rect(ex, ey, pw, ph, fill=1, stroke=1)
    txt(c, ex + pw / 2, ey + ph / 2 + 6, g["code"], size=9, font="Helvetica-Bold", align="c")
    txt(c, ex + pw / 2, ey + ph / 2 - 6, "GLASS EXTERNAL ELEVATION", size=7, font="Helvetica-Bold", align="c")
    # toggle marks
    xs_t = [EDGE_MIN + i * sw for i in range(nw)]
    ys_t = [EDGE_MIN + i * sh for i in range(nh)]
    c.setFillColor(black)
    tlen = 5
    for xt in xs_t:
        xp = ex + xt * s
        c.rect(xp - 1.2, ey + ph - 0.5, 2.4, tlen, fill=1, stroke=0)      # top edge toggle
        c.rect(xp - 1.2, ey - tlen + 0.5, 2.4, tlen, fill=1, stroke=0)    # bottom edge toggle
    for yt in ys_t:
        yp = ey + yt * s
        c.rect(ex - tlen + 0.5, yp - 1.2, tlen, 2.4, fill=1, stroke=0)    # left
        c.rect(ex + pw - 0.5, yp - 1.2, tlen, 2.4, fill=1, stroke=0)      # right
    # dimension chain top (toggle spacings): 100, sw, sw..., 100
    dyt = ey + ph + 7
    chain = [0] + xs_t + [gw]
    for a, b in zip(chain[:-1], chain[1:]):
        dim_line_h(c, ex + a * s, ex + b * s, dyt, f"{int(round(b - a))}", tick=1.8, size=6)
    dim_line_h(c, ex, ex + pw, ey + ph + 13, f"{gw}", tick=2.2, size=7)
    # dimension chain left (height): 100, sh..., 100
    dxl = ex - 7
    chainv = [0] + ys_t + [gh]
    for a, b in zip(chainv[:-1], chainv[1:]):
        dim_line_v(c, ey + a * s, ey + b * s, dxl, f"{int(round(b - a))}", tick=1.8, size=6)
    dim_line_v(c, ey, ey + ph, ex - 13, f"{gh}", tick=2.2, size=7)

    # ===== Section strip (right of elevation) =====
    sx = ew_box_x + ew_box_w + 16 * mm
    box_total = sec["outer_mm"] + sec["air_mm"] + sec["inner_mm"]
    c.setFillColor(GLASS_BLUE); c.setStrokeColor(black); c.setLineWidth(0.8)
    c.rect(sx, ey, 5 * mm, ph, fill=1, stroke=1)
    txt(c, sx + 2.5 * mm, ey + ph + 12, "SECTION", size=7, font="Helvetica-Bold", align="c")
    txt(c, sx + 2.5 * mm, ey + ph + 4, "INSIDE", size=6, align="r"); txt(c, sx + 2.5 * mm, ey - 6, "OUTSIDE", size=6, align="c")
    dim_line_v(c, ey, ey + ph, sx + 5 * mm + 9, f"{gh}", tick=2, size=7)

    # ===== Glass Plan strip (below elevation) =====
    pyy = eb_y - 22 * mm
    c.setFillColor(GLASS_BLUE); c.rect(ex, pyy, pw, 4 * mm, fill=1, stroke=1)
    txt(c, ex + pw / 2, pyy + 4 * mm + 2, "INSIDE", size=6, align="c")
    txt(c, ex + pw / 2, pyy - 4, "OUTSIDE", size=6, align="c")
    dim_line_h(c, ex, ex + pw, pyy - 9, f"{gw}", tick=2, size=7)
    txt(c, ex + pw / 2, pyy - 15, "GLASS PLAN", size=7, font="Helvetica-Bold", align="c")

    # ===== Glass make-up cross-section detail (top-left) =====
    gx = x0 + 4 * mm; gy = top - 52 * mm; gwid = 70 * mm; ghei = 46 * mm
    txt(c, gx, gy + ghei + 4, "CW-NON ACC. GLASS-DETAIL", size=8, font="Helvetica-Bold")
    # draw IGU section: outer | air | inner (horizontal stack), scaled
    scale = 34 * mm / box_total
    ox = gx + 12 * mm; oy = gy + 8 * mm; oh = 26 * mm
    cur = ox
    panes = [("outer", sec["outer_mm"], GLASS_BLUE), ("air", sec["air_mm"], white), ("inner", sec["inner_mm"], GLASS_BLUE)]
    for nm, t, col in panes:
        ww = t * scale
        if nm == "air":
            c.setFillColor(HexColor("#eeeeee")); c.rect(cur, oy, ww, oh, fill=1, stroke=1)
            # hatch
            c.setStrokeColor(HexColor("#999")); c.setLineWidth(0.3)
            k = cur
            while k < cur + ww:
                c.line(k, oy, k + 2, oy + oh); k += 2
        else:
            c.setFillColor(col); c.setStrokeColor(black); c.setLineWidth(0.8); c.rect(cur, oy, ww, oh, fill=1, stroke=1)
        dim_line_h(c, cur, cur + ww, oy + oh + 3, f"{t}", tick=1.5, size=6)
        cur += ww
    dim_line_h(c, ox, cur, oy + oh + 9, f"{box_total}", tick=2, size=7)
    txt(c, ox, oy - 4, "INSIDE", size=6); txt(c, cur, oy - 4, "OUTSIDE", size=6, align="r")
    # spec note lines
    ny = gy - 4
    for ln in [f"# {sec['outer_mm']}C Heat Strengthened Glass Outer Panel.",
               f"# {sec['air_mm']}mm AIR SPACER WITH U-CHANNEL.",
               f"# {sec['inner_mm']}C Clear Fully Tempered Glass."]:
        txt(c, gx, ny, ln, size=7); ny -= 4 * mm

    # ===== U-insert detail (bottom-left) =====
    insert_len = max(0, round(sw - INSERT_DEDUCT))
    insert_qty = 2 * nw + 2 * nh
    ux = x0 + 4 * mm; uy = m + 22 * mm
    txt(c, ux, uy + 16 * mm, "Glass U-insert-detail", size=8, font="Helvetica-Bold")
    insert_code = D.get("u_insert_code", "TMX2422 / LA024")
    c.setFillColor(GLASS_BLUE); c.setStrokeColor(black); c.setLineWidth(0.8)
    c.rect(ux + 14 * mm, uy + 6 * mm, 56 * mm, 3 * mm, fill=1, stroke=1)        # the channel bar
    c.rect(ux + 10 * mm, uy + 4 * mm, 4 * mm, 7 * mm, fill=1, stroke=1)         # U end
    dim_line_h(c, ux + 14 * mm, ux + 70 * mm, uy + 3 * mm, f"L = {insert_len}", tick=2, size=7)
    txt(c, ux, uy + 13.5 * mm, insert_code, size=7, font="Helvetica-Bold")
    txt(c, ux + 14 * mm, uy + 11 * mm, f"Qty: {insert_qty} per panel  (length = toggle spacing - {INSERT_DEDUCT})", size=7)

    # ===== title block (bottom) =====
    tbx = x0; tby = m; tbw = x1 - x0; tbh = 18 * mm
    box(c, tbx, tby, tbw, tbh, fill=white)
    txt(c, tbx + 3, tby + tbh - 6, D["company"]["name"] + "  -  " + D["company"]["tagline"], size=9, font="Helvetica-Bold", color=GREEN_D)
    txt(c, tbx + 3, tby + 4, f"Project: {D['fwr']['project_name']}", size=8)
    txt(c, tbx + tbw * 0.45, tby + tbh - 6, f"Drawing Title: {D['fwr'].get('description','')}", size=8)
    txt(c, tbx + tbw * 0.45, tby + 4, f"Material: GLASS", size=8)
    txt(c, tbx + tbw * 0.78, tby + tbh - 6, f"Drawing No.: {g.get('dwg_ref','')}", size=9, font="Helvetica-Bold")
    txt(c, tbx + tbw * 0.78, tby + 4, f"Issue: {D['issue']['issue_date']}   Rev: 00   Sheet {idx}", size=8)
    c.showPage()


def compute_totals(D):
    qty = sum(g["qty"] for g in D["glass_list"]); area = sum(g["width"] * g["height"] / 1e6 * g["qty"] for g in D["glass_list"])
    D["_totals"] = {"qty": qty, "area": area, "qty_txt": f"{qty} Panels", "area_txt": f"{area:.2f} m2"}


def build(D, out_path):
    compute_totals(D)
    c = canvas.Canvas(out_path, pagesize=A4)
    page_cover(c, D)
    c.setPageSize(landscape(A4)); page_list(c, D)
    for i, g in enumerate(D["glass_list"], 1):
        c.setPageSize(landscape(A4)); page_glass(c, D, g, i)
    c.save(); return out_path


def main():
    args = sys.argv[1:]
    tpl = args[0] if args and not args[0].startswith("-") else "gcl_template.json"
    out = None; bom = None
    for i, a in enumerate(args):
        if a == "-o": out = args[i + 1]
        if a == "--bom": bom = args[i + 1]
    D = json.load(open(tpl))
    if bom:
        b = json.load(open(bom)); gl = b.get("glass_list")
        if gl:
            D["glass_list"] = [{"code": x["name"], "width": x["width_mm"], "height": x["height_mm"], "qty": x["qty"],
                                "dwg_ref": f"SKETCH-{i:03d}", "make_up": "________", "edge": D["defaults"]["edge"],
                                "tempering": D["defaults"]["tempering"], "notching": D["defaults"]["notching"], "remarks": ""}
                               for i, x in enumerate(gl, 1)]
        if "inputs" in b and "wind_pressure_pa" in b["inputs"]:
            D["wind_pressure_pa"] = b["inputs"]["wind_pressure_pa"]
    if not out:
        base = os.path.dirname(os.path.abspath(tpl))
        out = os.path.join(base, "output", "GCL2_" + (D["fwr"]["project_code"].replace("_", "") or "demo") + ".pdf")
        os.makedirs(os.path.dirname(out), exist_ok=True)
    build(D, out)
    print("GCL v2 PDF ->", out, f"({2 + len(D['glass_list'])} pages)")


if __name__ == "__main__":
    main()
