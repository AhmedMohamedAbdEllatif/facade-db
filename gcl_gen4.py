"""
Facade AI - GCL PDF generator v4
Adds a GLASS KEY ELEVATION page (full facade with each panel labelled by its
GL code) after the cutting list. Reuses cover/list/per-glass pages from gcl_gen3.

Layout (bays/rows) is taken from a project bom.json (its "inputs"). If no
layout is available, the key elevation page is skipped.

Usage: python3 gcl_gen4.py gcl_template.json --bom bom.json [-o out.pdf]
"""
import json, os, sys
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.colors import HexColor, black, white
from reportlab.pdfgen import canvas
import gcl_gen3 as G3

MODULE = 52; GLJ = 22
GLASS_BLUE = HexColor("#dff0fa"); GREY = HexColor("#b9c8d6"); GREEN_D = HexColor("#7faf5a")
mm = 72 / 25.4


def page_key_elevation(c, D):
    L = D["layout"]; bays = L["bays"]; rows = L["rows"]; Hm = L["H"]
    mull = L.get("mullion", ""); tran = L.get("transom", "")
    W, H = landscape(A4); m = 12 * mm; x0, x1 = m, W - m
    G3.txt(c, x0, H - m - 4, "GLASS KEY ELEVATION", size=14, font="Helvetica-Bold")
    G3.txt(c, x1, H - m - 4, D["company"]["name"], size=14, font="Helvetica-Bold", color=GREEN_D, align="r")

    xs = [0.0]
    for b in bays: xs.append(xs[-1] + b)
    ys = [0.0]
    for r in rows: ys.append(ys[-1] + r)
    Wel = xs[-1] + MODULE
    avail_w = (x1 - x0); avail_h = (H - m - 18 * mm) - (m + 14 * mm)
    s = min(avail_w / Wel, avail_h / Hm)
    ox = x0 + (avail_w - Wel * s) / 2
    oy = m + 14 * mm
    half = MODULE / 2.0

    def rc(xmm, ymm, wmm, hmm, fill):
        c.setFillColor(fill); c.setStrokeColor(HexColor("#33415588")); c.setLineWidth(0.5)
        c.rect(ox + (xmm + half) * s, oy + ymm * s, wmm * s, hmm * s, fill=1, stroke=1)

    # mullions
    for xm in xs:
        rc(xm - half, 0, MODULE, Hm, GREY)
    # transoms at every boundary incl head & sill
    for k, yb in enumerate(ys):
        if k == 0: y1 = 0
        elif k == len(ys) - 1: y1 = Hm - MODULE
        else: y1 = yb - half
        for i in range(len(bays)):
            rc(xs[i] + half, y1, bays[i] - MODULE, MODULE, GREY)
    # glass panels + codes
    glmap = {(g["width"], g["height"]): g["code"] for g in D["glass_list"]}
    for i in range(len(bays)):
        for j in range(len(rows)):
            gw, gh = bays[i] - GLJ, rows[j] - GLJ
            yb = ys[j] + (MODULE if j == 0 else half)
            yt = ys[j + 1] - (MODULE if j == len(rows) - 1 else half)
            rc(xs[i] + half, yb - 0, bays[i] - MODULE, yt - yb, GLASS_BLUE)
            cx = ox + ((xs[i] + xs[i + 1]) / 2 + half) * s
            cy = oy + (yb + yt) / 2 * s
            code = glmap.get((gw, gh), "GL")
            G3.txt(c, cx, cy + 3, code, size=9, font="Helvetica-Bold", color=HexColor("#0a5a8a"), align="c")
            G3.txt(c, cx, cy - 8, f"{gw} x {gh}", size=7, color=HexColor("#456"), align="c")
    G3.txt(c, ox + Wel * s / 2, oy - 6, f"ELEVATION   {mull} / {tran}   (NOT TO SCALE)", size=8, font="Helvetica-Bold", align="c")
    c.showPage()


def build(D, out_path):
    G3.compute_totals(D)
    c = canvas.Canvas(out_path, pagesize=A4)
    G3.page_cover(c, D)
    c.setPageSize(landscape(A4)); G3.page_list(c, D)
    if D.get("layout"):
        c.setPageSize(landscape(A4)); page_key_elevation(c, D)
    for i, g in enumerate(D["glass_list"], 1):
        c.setPageSize(landscape(A4)); G3.page_glass(c, D, g, i)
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
        b = json.load(open(bom)); gl = b.get("glass_list"); inp = b.get("inputs", {})
        if gl:
            D["glass_list"] = [{"code": x["name"], "width": x["width_mm"], "height": x["height_mm"], "qty": x["qty"],
                                "dwg_ref": f"SKETCH-{i:03d}", "make_up": "________", "edge": D["defaults"]["edge"],
                                "tempering": D["defaults"]["tempering"], "notching": D["defaults"]["notching"], "remarks": ""}
                               for i, x in enumerate(gl, 1)]
        if "wind_pressure_pa" in inp: D["wind_pressure_pa"] = inp["wind_pressure_pa"]
        if "bays_mm" in inp and "rows_mm" in inp:
            D["layout"] = {"bays": inp["bays_mm"], "rows": inp["rows_mm"], "H": inp["mullion_length_mm"],
                           "mullion": inp.get("mullion", ""), "transom": inp.get("transom", "")}
        if inp.get("project"): D["fwr"]["project_name"] = inp["project"]
    if not out:
        base = os.path.dirname(os.path.abspath(tpl))
        out = os.path.join(base, "output", "GCL4_" + (D["fwr"]["project_code"].replace("_", "") or "demo") + ".pdf")
        os.makedirs(os.path.dirname(out), exist_ok=True)
    build(D, out)
    npages = 2 + (1 if D.get("layout") else 0) + len(D["glass_list"])
    print("GCL v4 PDF ->", out, f"({npages} pages: cover + list + key elevation + {len(D['glass_list'])} glass)")


if __name__ == "__main__":
    main()
