"""
Facade AI - Production DXF Generator  (standalone, dependency-free)  [v1]
System: Technal MX Toggle (Geode)

Writes an AutoCAD R12 (AC1009) DXF with layers, elevation, plan section,
vertical section, dimension strings and a title block. Units = mm.
"""
import datetime

MODULE = 52
GLASS_JOINT = 22
MULLION_DEPTH = 140
TRANSOM_DEPTH = 139
GLASS_OFFSET = 8

LAYERS = {
    "FRAME": 7, "MULLION": 5, "TRANSOM": 3, "GLASS": 4, "GLASS-LINE": 4,
    "SECTION-MULLION": 5, "SECTION-TRANSOM": 3, "MARK-MEMBER": 1,
    "MARK-GLASS": 6, "DIM": 8, "TITLE": 7, "TEXT": 7,
}


class DXF:
    def __init__(self):
        self.ent = []
        self.minx = self.miny = 1e18
        self.maxx = self.maxy = -1e18

    def _bb(self, x, y):
        self.minx = min(self.minx, x); self.miny = min(self.miny, y)
        self.maxx = max(self.maxx, x); self.maxy = max(self.maxy, y)

    def line(self, x1, y1, x2, y2, layer="0"):
        self.ent.append(
            f"0\nLINE\n8\n{layer}\n10\n{x1:.3f}\n20\n{y1:.3f}\n30\n0.0\n"
            f"11\n{x2:.3f}\n21\n{y2:.3f}\n31\n0.0\n")
        self._bb(x1, y1); self._bb(x2, y2)

    def rect(self, x1, y1, x2, y2, layer="0"):
        self.line(x1, y1, x2, y1, layer); self.line(x2, y1, x2, y2, layer)
        self.line(x2, y2, x1, y2, layer); self.line(x1, y2, x1, y1, layer)

    def text(self, x, y, s, h=50, layer="TEXT", align="center", rot=0):
        halign = {"left": 0, "center": 1, "right": 2}[align]
        self.ent.append(
            f"0\nTEXT\n8\n{layer}\n10\n{x:.3f}\n20\n{y:.3f}\n30\n0.0\n"
            f"40\n{h:.3f}\n1\n{s}\n50\n{rot:.3f}\n72\n{halign}\n"
            f"11\n{x:.3f}\n21\n{y:.3f}\n31\n0.0\n")
        self._bb(x, y)

    def solid(self, pts, layer="DIM"):
        a, b, c = pts
        self.ent.append(
            f"0\nSOLID\n8\n{layer}\n"
            f"10\n{a[0]:.3f}\n20\n{a[1]:.3f}\n30\n0.0\n"
            f"11\n{b[0]:.3f}\n21\n{b[1]:.3f}\n31\n0.0\n"
            f"12\n{c[0]:.3f}\n22\n{c[1]:.3f}\n32\n0.0\n"
            f"13\n{c[0]:.3f}\n23\n{c[1]:.3f}\n33\n0.0\n")

    def dim_h(self, x1, x2, y, text=None, off=0, layer="DIM", tick=40):
        yy = y + off
        self.line(x1, y, x1, yy, layer); self.line(x2, y, x2, yy, layer)
        self.line(x1, yy, x2, yy, layer)
        self.solid([(x1, yy), (x1 + tick, yy + tick * 0.35), (x1 + tick, yy - tick * 0.35)], layer)
        self.solid([(x2, yy), (x2 - tick, yy + tick * 0.35), (x2 - tick, yy - tick * 0.35)], layer)
        self.text((x1 + x2) / 2, yy + tick * 0.6, text or str(int(round(abs(x2 - x1)))),
                  h=tick * 1.1, layer=layer, align="center")

    def dim_v(self, y1, y2, x, text=None, off=0, layer="DIM", tick=40):
        xx = x + off
        self.line(x, y1, xx, y1, layer); self.line(x, y2, xx, y2, layer)
        self.line(xx, y1, xx, y2, layer)
        self.solid([(xx, y1), (xx + tick * 0.35, y1 + tick), (xx - tick * 0.35, y1 + tick)], layer)
        self.solid([(xx, y2), (xx + tick * 0.35, y2 - tick), (xx - tick * 0.35, y2 - tick)], layer)
        self.text(xx + tick * 0.6, (y1 + y2) / 2, text or str(int(round(abs(y2 - y1)))),
                  h=tick * 1.1, layer=layer, align="left", rot=90)

    def render(self):
        g = []
        g.append("0\nSECTION\n2\nHEADER\n"
                 "9\n$ACADVER\n1\nAC1009\n"
                 "9\n$INSUNITS\n70\n4\n"
                 f"9\n$EXTMIN\n10\n{self.minx:.3f}\n20\n{self.miny:.3f}\n30\n0.0\n"
                 f"9\n$EXTMAX\n10\n{self.maxx:.3f}\n20\n{self.maxy:.3f}\n30\n0.0\n"
                 "0\nENDSEC\n")
        tbl = [f"0\nTABLE\n2\nLAYER\n70\n{len(LAYERS)}\n"]
        for name, color in LAYERS.items():
            tbl.append(f"0\nLAYER\n2\n{name}\n70\n0\n62\n{color}\n6\nCONTINUOUS\n")
        tbl.append("0\nENDTAB\n")
        g.append("0\nSECTION\n2\nTABLES\n" + "".join(tbl) + "0\nENDSEC\n")
        g.append("0\nSECTION\n2\nENTITIES\n" + "".join(self.ent) + "0\nENDSEC\n")
        g.append("0\nEOF\n")
        return "".join(g)


def write_production_dxf(cfg, bom, path):
    d = DXF()
    bays, rows, H = cfg["bays_mm"], cfg["rows_mm"], cfg["mullion_length_mm"]
    half = MODULE / 2.0
    xs = [0.0]
    for b in bays:
        xs.append(xs[-1] + b)
    W = xs[-1]
    ys = [0.0]
    for r in rows:
        ys.append(ys[-1] + r)
    mull_marks = bom["_marks"]["mullions"]
    tran_marks = bom["_marks"]["transoms"]
    gl_by_size = {(g["width_mm"], g["height_mm"]): g["name"] for g in bom["glass_list"]}
    mullion, transom = cfg["mullion"], cfg["transom"]

    # ELEVATION
    for i, xm in enumerate(xs):
        d.rect(xm - half, 0, xm + half, H, "MULLION")
        d.text(xm + half + 18, H * 0.5, f"{mull_marks[i]}  {mullion}  L={int(H)}",
               h=55, layer="MARK-MEMBER", align="left", rot=90)
    for k, yb in enumerate(ys):
        if k == 0:               y1, y2 = 0, MODULE
        elif k == len(ys) - 1:   y1, y2 = H - MODULE, H
        else:                    y1, y2 = yb - half, yb + half
        for i in range(len(bays)):
            xa, xb = xs[i] + half, xs[i + 1] - half
            d.rect(xa, y1, xb, y2, "TRANSOM")
            d.text((xa + xb) / 2, y2 + 22, f"{tran_marks[i]}  {transom}  L={int(xb - xa)}",
                   h=50, layer="MARK-MEMBER", align="center")
    for i in range(len(bays)):
        for j in range(len(rows)):
            gw, gh = bays[i] - GLASS_JOINT, rows[j] - GLASS_JOINT
            cx = (xs[i] + xs[i + 1]) / 2
            yb = ys[j] + (MODULE if j == 0 else half)
            yt = ys[j + 1] - (MODULE if j == len(rows) - 1 else half)
            cy = (yb + yt) / 2
            d.rect(cx - gw / 2, cy - gh / 2, cx + gw / 2, cy + gh / 2, "GLASS")
            d.text(cx, cy + 40, gl_by_size[(gw, gh)], h=80, layer="MARK-GLASS", align="center")
            d.text(cx, cy - 90, f"{gw} x {gh}", h=55, layer="TEXT", align="center")
    for i in range(len(bays)):
        d.dim_h(xs[i], xs[i + 1], H, off=350, tick=45)
    d.dim_h(0, W, H, off=650, tick=45, text=f"{int(W)}  OVERALL")
    for j in range(len(rows)):
        d.dim_v(ys[j], ys[j + 1], 0, off=-350, tick=45)
    d.dim_v(0, H, 0, off=-650, tick=45, text=f"{int(H)}  OVERALL")
    d.text(W / 2, -1100, "ELEVATION", h=120, layer="TITLE", align="center")

    # PLAN SECTION
    oy = -2000 - MULLION_DEPTH
    for i, xm in enumerate(xs):
        d.rect(xm - half, oy, xm + half, oy + MULLION_DEPTH, "SECTION-MULLION")
        d.text(xm, oy - 70, mull_marks[i], h=55, layer="MARK-MEMBER", align="center")
    for i in range(len(bays)):
        d.line(xs[i] + half, oy + MULLION_DEPTH - GLASS_OFFSET,
               xs[i + 1] - half, oy + MULLION_DEPTH - GLASS_OFFSET, "GLASS-LINE")
    d.text(W / 2, oy - 280, f"PLAN SECTION   {mullion}  {MULLION_DEPTH}x{MODULE}",
           h=120, layer="TITLE", align="center")

    # VERTICAL SECTION
    ox = W + 2000
    for k, yb in enumerate(ys):
        if k == 0:               y1, y2 = 0, MODULE
        elif k == len(ys) - 1:   y1, y2 = H - MODULE, H
        else:                    y1, y2 = yb - half, yb + half
        d.rect(ox, y1, ox + TRANSOM_DEPTH, y2, "SECTION-TRANSOM")
        d.text(ox + TRANSOM_DEPTH + 30, (y1 + y2) / 2, f"{transom} @ {int(yb)}",
               h=50, layer="TEXT", align="left")
    d.line(ox + TRANSOM_DEPTH - GLASS_OFFSET, 0, ox + TRANSOM_DEPTH - GLASS_OFFSET, H, "GLASS-LINE")
    d.text(ox + TRANSOM_DEPTH / 2, -1100, f"VERTICAL SECTION   {transom}  {TRANSOM_DEPTH}x{MODULE}",
           h=120, layer="TITLE", align="center")

    # TITLE BLOCK
    tb_x, tb_y = -650, oy - 700
    today = datetime.date.today().isoformat()
    lines = [
        f"PROJECT : {cfg.get('project','-')}",
        f"SYSTEM  : TECHNAL {cfg.get('series','MX Toggle')}",
        f"INFILL  : {cfg['infill_mm']}mm   GLAZING: {cfg.get('glazing','double')}",
        f"WIND    : {cfg['wind_pressure_pa']} Pa   TOGGLE d = {bom['derived']['toggle_spacing_d_governing_mm']}mm",
        f"DATE    : {today}   UNITS: mm   (NOT TO SCALE)",
    ]
    bw = 4200
    d.rect(tb_x, tb_y, tb_x + bw, tb_y - 60 * len(lines) - 40, "FRAME")
    for n, ln in enumerate(lines):
        d.text(tb_x + 60, tb_y - 60 * (n + 1), ln, h=55, layer="TEXT", align="left")

    with open(path, "w", encoding="utf-8") as f:
        f.write(d.render())
    return path


if __name__ == "__main__":
    import os, sys
    sys.path.insert(0, os.path.dirname(__file__))
    from engine import generate_bom
    cfg = {
        "project": "HARBOUR LIGHTS (demo)", "series": "MX Toggle (Geode)",
        "infill_mm": 30, "glazing": "double",
        "mullion": "FM158", "transom": "SP077", "mullion_length_mm": 3128,
        "bays_mm": [975, 975, 1200, 1200], "rows_mm": [1000, 1128, 1000],
        "wind_pressure_pa": 1800, "steel_reinforcement": "60x40x4"
    }
    bom = generate_bom(cfg)
    out = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(out, exist_ok=True)
    p = write_production_dxf(cfg, bom, os.path.join(out, "demo-production.dxf"))
    print("wrote", p)
