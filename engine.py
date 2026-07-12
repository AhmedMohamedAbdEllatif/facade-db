"""
Facade AI - Calculation Engine v0.2
System: Technal MX Toggle (Geode)

v0.2: naming engine (part marks), glass size list, combined labeled DXF
Part NAME (mark, e.g. M-01) != part CODE (e.g. FM158).
Parts identical in profile + length + CNC machining share one mark.
"""
import json, math, os

MODULE = 52
GLASS_JOINT = 22   # glass size = axis-to-axis spacing - 22 (user rule, catalogue p.24 'L-22 / h-22')
CLEAT_LEN = 126
SCREW_GAP_MAX = 70
SCREWS_MIN = 2
TOGGLE_F = 600.0
EDGE_MIN = 100
TOGGLE_CUT = 50
INSERT_DEDUCT = 115
MULLION_DEPTH, TRANSOM_DEPTH, GLASS_OFFSET = 140, 139, 8

DB_PATH = os.path.join(os.path.dirname(__file__), "mx-toggle-seed.json")


def load_db():
    with open(DB_PATH, encoding="utf-8") as f:
        return json.load(f)


def infill_parts(db, infill_mm):
    for r in db["compatibility_rules"]["infill_to_parts"]:
        if r["infill_mm"] == infill_mm:
            return r
    raise ValueError(f"Infill {infill_mm}mm not available")


def toggle_spacing(wind_pa, w, h):
    x = min(w, h) / 1000.0
    return TOGGLE_F / (wind_pa * x / 2.0) * 1000.0


def points_per_side(side, d):
    span = side - 2 * EDGE_MIN
    return 2 if span <= 0 else max(2, math.ceil(span / d) + 1)


# ---------------- NAMING ENGINE ----------------
def name_members(cfg):
    """Assign marks. Group key = (profile, length, machining signature)."""
    bays, rows, H = cfg["bays_mm"], cfg["rows_mm"], cfg["mullion_length_mm"]
    nM = len(bays) + 1
    ys = [0]
    for r in rows:
        ys.append(ys[-1] + r)
    # cleat levels (transom centerlines): sill 26, intermediates, head H-26
    levels = [26] + [y for y in ys[1:-1]] + [H - 26]

    mull_groups, tran_groups, glass_groups = {}, {}, {}
    mull_marks, tran_marks, glass_marks = [], [], []

    for i in range(nM):
        side = "RIGHT" if i == 0 else ("LEFT" if i == nM - 1 else "BOTH")
        key = (cfg["mullion"], H, side, tuple(levels))
        if key not in mull_groups:
            mull_groups[key] = {"name": f"M-{len(mull_groups)+1:02d}", "code": cfg["mullion"],
                                "qty": 0, "length_mm": H,
                                "machining": f"cleat fixing @ levels {levels} mm, side: {side}"}
        mull_groups[key]["qty"] += 1
        mull_marks.append(mull_groups[key]["name"])

    n_lev = len(rows) + 1
    for bay in bays:
        cut = bay - MODULE
        key = (cfg["transom"], cut)
        if key not in tran_groups:
            tran_groups[key] = {"name": f"TR-{len(tran_groups)+1:02d}", "code": cfg["transom"],
                                "qty": 0, "length_mm": cut,
                                "machining": "end prep both ends, toggle holes per distribution"}
        tran_groups[key]["qty"] += n_lev
        tran_marks.append(tran_groups[key]["name"])

    for bay in bays:
        for rh in rows:
            w, h = bay - GLASS_JOINT, rh - GLASS_JOINT
            key = (w, h)
            if key not in glass_groups:
                glass_groups[key] = {"name": f"GL-{len(glass_groups)+1:02d}", "code": f"IGU-{cfg['infill_mm']}mm",
                                     "qty": 0, "width_mm": w, "height_mm": h}
            glass_groups[key]["qty"] += 1

    return (list(mull_groups.values()), list(tran_groups.values()), list(glass_groups.values()),
            mull_marks, tran_marks)


def generate_bom(cfg):
    db = load_db()
    inf = infill_parts(db, cfg["infill_mm"])
    bays, rows, H = cfg["bays_mm"], cfg["rows_mm"], cfg["mullion_length_mm"]
    if abs(sum(rows) - H) > 1:
        raise ValueError("rows sum != mullion length")
    nM, n_lev = len(bays) + 1, len(rows) + 1

    mull_members, tran_members, glass_list, mull_marks, tran_marks = name_members(cfg)

    items = {}
    def add(code, desc, qty, cut=None, unit="Pcs"):
        k = (code, cut)
        if k not in items:
            items[k] = {"code": code, "description": desc, "qty": 0, "cut_length_mm": cut, "unit": unit}
        items[k]["qty"] += qty

    scr = max(SCREWS_MIN, math.ceil((CLEAT_LEN - 2 * 28) / SCREW_GAP_MAX) + 1)
    for i in range(nM):
        conn = n_lev if i in (0, nM - 1) else n_lev * 2
        add(cfg["mullion"], f"Mullion {cfg['mullion']}", 1, H)
        add("SG043", "Isolator", 1, H)
        if cfg.get("steel_reinforcement"):
            add("STEEL-REINF", f"Steel tube {cfg['steel_reinforcement']} S275 (no part code)", 1, H)
        add(inf["inner_gasket"], f"Inner gasket {inf['gasket_size_mm']}mm", 2, H, "LM")
        add("TMX5017", "External foam gasket", 1, H, "LM")
        add("FM093", "Transom cleat", conn, CLEAT_LEN)
        add("TVE101", "Cleat screw CBLX SR2 4.8x16-C", conn * scr)

    for bay in bays:
        cut = bay - MODULE
        for _ in range(n_lev):
            add(cfg["transom"], f"Transom {cfg['transom']}", 1, cut)
            add(inf["inner_gasket"], f"Inner gasket {inf['gasket_size_mm']}mm", 2, cut, "LM")
            add("TMX5017", "External foam gasket", 1, cut, "LM")
            add("TCM014", "Transom block end seal", 2)
            add("TVE101", "Transom fixing screw CBLX SR2 4.8x16-C", 4)

    d_gov = None
    for bay in bays:
        pw = bay - GLASS_JOINT
        for rh in rows:
            ph = rh - GLASS_JOINT
            d = toggle_spacing(cfg["wind_pressure_pa"], pw, ph)
            d_gov = d if d_gov is None else min(d_gov, d)
            nw, nh = points_per_side(pw, d), points_per_side(ph, d)
            nt = 2 * (nw + nh)
            add("TSP0066", "Glass toggle (50mm)", nt, TOGGLE_CUT)
            add("CZ34068", "Toggle screw CBLX SR2 5.5x16-C", nt)
            add("MX2424", "Glass support (50mm)", 2, TOGGLE_CUT)
            if cfg.get("glazing", "double") == "double":
                add("LA024", "IGU insert channel", 2 * nw, round((pw - 2 * EDGE_MIN) / (nw - 1) - INSERT_DEDUCT))
                add("LA024", "IGU insert channel", 2 * nh, round((ph - 2 * EDGE_MIN) / (nh - 1) - INSERT_DEDUCT))

    part_list = sorted(items.values(), key=lambda x: (x["code"], x["cut_length_mm"] or 0))
    lm = {}
    for it in part_list:
        if it["unit"] == "LM" or it["code"] == "LA024":
            lm[it["code"]] = lm.get(it["code"], 0) + (it["cut_length_mm"] or 0) * it["qty"] / 1000.0
    return {
        "project": cfg.get("project", ""), "system": "TECHNAL MX Toggle", "inputs": cfg,
        "derived": {"n_mullions": nM, "n_transoms": len(bays) * n_lev,
                    "toggle_spacing_d_governing_mm": round(d_gov, 1)},
        "members": mull_members + tran_members,
        "glass_list": [dict(g, spec=inf["config"]) for g in glass_list],
        "part_list": part_list,
        "linear_meters": {k: round(v, 1) for k, v in lm.items()},
        "_marks": {"mullions": mull_marks, "transoms": tran_marks}
    }


# ---------------- DXF: combined drawing, labeled with marks ----------------
def write_dxf(cfg, bom, path):
    bays, rows, H = cfg["bays_mm"], cfg["rows_mm"], cfg["mullion_length_mm"]
    L, T = [], []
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

    def rect(x1, y1, x2, y2, layer):
        L.extend([(x1, y1, x2, y1, layer), (x2, y1, x2, y2, layer),
                  (x2, y2, x1, y2, layer), (x1, y2, x1, y1, layer)])

    # ===== ELEVATION =====
    for i, xm in enumerate(xs):
        L.append((xm - half, 0, xm - half, H, "MULLION"))
        L.append((xm + half, 0, xm + half, H, "MULLION"))
        T.append((xm + half + 15, H * 0.55, f"{mull_marks[i]} {cfg['mullion']} L={H}", 55, "LABEL"))
    for k, yb in enumerate(ys):
        if k == 0:               y1, y2 = 0, MODULE
        elif k == len(ys) - 1:   y1, y2 = H - MODULE, H
        else:                    y1, y2 = yb - half, yb + half
        for i in range(len(bays)):
            xa, xb = xs[i] + half, xs[i + 1] - half
            L.append((xa, y1, xb, y1, "TRANSOM"))
            L.append((xa, y2, xb, y2, "TRANSOM"))
            T.append(((xa + xb) / 2, y2 + 25, f"{tran_marks[i]} {cfg['transom']} L={int(xb - xa)}", 55, "LABEL"))
    # glass codes centered in panels
    for i in range(len(bays)):
        for j in range(len(rows)):
            w, h = bays[i] - GLASS_JOINT, rows[j] - GLASS_JOINT
            cx = (xs[i] + xs[i + 1]) / 2
            yb = ys[j] + (MODULE if j == 0 else half)
            yt = ys[j + 1] - (MODULE if j == len(rows) - 1 else half)
            cy = (yb + yt) / 2
            T.append((cx, cy + 35, gl_by_size[(w, h)], 70, "GLASS"))
            T.append((cx, cy - 70, f"{w} x {h}", 55, "GLASS"))
    T.append((W / 2, -250, "ELEVATION", 100, "TITLE"))

    # ===== PLAN SECTION (below elevation, same drawing) =====
    oy = -800 - MULLION_DEPTH
    for i, xm in enumerate(xs):
        rect(xm - half, oy, xm + half, oy + MULLION_DEPTH, "SECTION-MULLION")
        T.append((xm, oy - 70, mull_marks[i], 55, "LABEL"))
    for i in range(len(bays)):
        L.append((xs[i] + half, oy + MULLION_DEPTH - GLASS_OFFSET, xs[i + 1] - half, oy + MULLION_DEPTH - GLASS_OFFSET, "GLASS"))
    T.append((W / 2, oy - 250, f"PLAN SECTION - {cfg['mullion']} {MULLION_DEPTH}x{MODULE}", 100, "TITLE"))

    # ===== VERTICAL SECTION (right of elevation, same drawing) =====
    ox = W + 800
    for k, yb in enumerate(ys):
        if k == 0:               y1, y2 = 0, MODULE
        elif k == len(ys) - 1:   y1, y2 = H - MODULE, H
        else:                    y1, y2 = yb - half, yb + half
        rect(ox, y1, ox + TRANSOM_DEPTH, y2, "SECTION-TRANSOM")
        T.append((ox + TRANSOM_DEPTH + 30, (y1 + y2) / 2, f"{cfg['transom']} level {int(yb)}", 50, "LABEL"))
    L.append((ox + TRANSOM_DEPTH - GLASS_OFFSET, 0, ox + TRANSOM_DEPTH - GLASS_OFFSET, H, "GLASS"))
    T.append((ox + TRANSOM_DEPTH / 2, -250, f"VERTICAL SECTION - {cfg['transom']} {TRANSOM_DEPTH}x{MODULE}", 100, "TITLE"))

    def e(tag, val):
        return f"{tag}\n{val}\n"
    dxf = e(0, "SECTION") + e(2, "ENTITIES")
    for (x1, y1, x2, y2, layer) in L:
        dxf += e(0, "LINE") + e(8, layer) + e(10, x1) + e(20, y1) + e(11, x2) + e(21, y2)
    for (tx, ty, s, hgt, layer) in T:
        dxf += e(0, "TEXT") + e(8, layer) + e(10, tx) + e(20, ty) + e(40, hgt) + e(1, s) + e(72, 1) + e(11, tx) + e(21, ty)
    dxf += e(0, "ENDSEC") + e(0, "EOF")
    with open(path, "w") as f:
        f.write(dxf)


if __name__ == "__main__":
    demo = {617: 565, 975: 923, 1120: 1068, 1163: 1111, 1200: 1148}
    print("Transom rule vs ACL-00027:", "PASS" if all(b - MODULE == c for b, c in demo.items()) else "FAIL")
    cfg = {
        "project": "HARBOUR LIGHTS (demo)", "infill_mm": 30, "glazing": "double",
        "mullion": "FM158", "transom": "SP077", "mullion_length_mm": 3128,
        "bays_mm": [975, 975, 1200, 1200], "rows_mm": [1000, 1128, 1000],
        "wind_pressure_pa": 1800, "steel_reinforcement": "60x40x4"
    }
    bom = generate_bom(cfg)
    out = os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(out, exist_ok=True)
    pub = {k: v for k, v in bom.items() if not k.startswith("_")}
    with open(os.path.join(out, "demo-GL09-bom.json"), "w") as f:
        json.dump(pub, f, indent=2)
    write_dxf(cfg, bom, os.path.join(out, "demo-GL09-elevation.dxf"))

    print("\nMEMBERS (marks):")
    for m in bom["members"]:
        print(f"  {m['name']:7s} {m['code']:8s} x{m['qty']:3d} L={m['length_mm']}mm  {m['machining'][:60]}")
    print("\nGLASS LIST:")
    for g in bom["glass_list"]:
        print(f"  {g['name']:7s} {g['code']:10s} x{g['qty']:3d} {g['width_mm']} x {g['height_mm']}mm")
    print(f"\nBulk part list: {len(bom['part_list'])} lines | toggle d = {bom['derived']['toggle_spacing_d_governing_mm']}mm")
