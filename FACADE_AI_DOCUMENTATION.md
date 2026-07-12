# Facade AI — Curtain Wall BOM, Drawing & 3D Generator

**Demo system:** Technal **MX Toggle (Géode)** · **Validated against** project **ACL-00027 (Harbour Lights)**
**Last updated:** 2026-06-19

Turn a simple wireframe + a few choices into a complete curtain-wall package:
bill of materials, named parts, glass schedule, a dimensioned DXF (elevation +
plan + vertical section), machined STEP (`.stp`) solids — one per member — and a
rotatable, selectable 3D model.

---

## 1. Concept

The AI is only the **conversation layer**. **Rules choose the parts**, never a guess —
every gasket, cleat, screw, toggle and hole comes from the catalogue tables stored
in the database. The user supplies the minimum: system, glass thickness, mullion,
transom, steel reinforcement, wind load, and the wireframe (mullion length + bay
spacings + row heights). Everything else is derived deterministically.

```
 user inputs ──> engine (rules) ──> BOM + marks + glass schedule
                                   ├─> DXF (elevation/plan/section, dimensioned)
                                   ├─> STP solids (re-length + machining)
                                   └─> 3D viewer (assembly, orbit + select)
```

---

## 2. Key engineering rules (catalogue + verified on ACL-00027)

| Rule | Value | Status |
|------|-------|--------|
| Transom cut length | bay spacing − 52 mm | ✅ verified on all 5 real spacings |
| Glass size | axis spacing − 22 mm (both directions) | ✅ confirmed |
| Transoms | at every row boundary **incl. head & sill** | ✅ confirmed |
| Module / face width | 52 mm | ✅ |
| Infill → parts | 6/8/28/30/31/32/34.76 mm → gasket + holder + support | ✅ catalogue p.20 |
| IGU insert LA024 (double glazing) | length = d − 115 | ✅ |
| Toggle spacing d | P = F /(d·x/2), F = 600 N, x = shortest glass side | ✅ catalogue p.9 |
| Cleats | 1 per transom end; ≥ 2 screws, ≤ 70 mm gap | ✅ confirmed |
| Part **name** ≠ part **code** | marks group parts identical in profile + length + machining | ✅ |

### Machining (Phase 2 — catalogue p.68 + tool OM004)

| Feature | Spec | Notes |
|---------|------|-------|
| Mullion connector holes (EM017 for FM158) | Ø4 mm (Ø10 mm if steel-reinforced) | depth offsets {25, 60.5, 92} mm from interior face, at each transom level, on RIGHT/LEFT/BOTH face(s) |
| Transom end holes (OM004) | Ø5.2 mm × 4 per transom | 30 mm from each end, heights 16 & 20 mm from top |
| Toggle fixing holes | Ø5.5 mm (screw CZ34068), 1 per toggle | count scales with glass width via the distribution |

> **To verify:** the exact EM017 active offset subset {25, 60.5, 92} is the best read
> of the p.68 drawing. If different, it is a one-line change in `machining_rules.json`
> (full candidate set 14/25/40.5/60.5/92/111 is recorded there).

---

## 3. Files

| File | Purpose |
|------|---------|
| `mx-toggle-seed.json` | Database: system, articles, compatibility, cutting & fastener rules |
| `machining_rules.json` | Machining feature dimensions (p.68 / OM004) |
| `engine.py` | Calc engine → BOM, members (marks), glass list, part list |
| `dxfgen.py` | Production DXF: elevation + plan + vertical section, dimensioned, layered |
| `stp_kernel.py` | STEP kernel: **mid-bar re-length** (keeps end machining) + boolean ops |
| `phase2d.py` | **Phase 2 machining** — drills the real hole patterns (robust, guarded cuts) |
| `viewer_export.py` | Tessellates solids → self-contained 3D `viewer3d.html` |
| `run_pipeline.py` | One command: cfg/bom.json → bom.json + DXF + STP set |
| `make_all.py` | Pipeline **+** 3D viewer in one command |
| `facade-tool.html` | Browser tool: chatbot + wireframe input + Drawing / 3D Model / Part List tabs |
| `stp-templates/` | The 7 supplied reference `.stp` profiles (geometry source) |
| `output/<project>/` | Generated deliverables per project |

*(Intermediate files `phase2.py`, `phase2b.py`, `phase2c.py` are superseded by `phase2d.py` and can be deleted.)*

---

## 4. How to run

```bash
# one-time: install the CAD kernel + DXF/preview libs
pip install cadquery-ocp ezdxf matplotlib

# full package for the demo (BOM + DXF + STP + 3D viewer)
python3 make_all.py

# for your own design (use the BOM .json downloaded from facade-tool.html)
python3 make_all.py myproject-bom.json

# Phase 2 machined solids (real hole patterns)
python3 phase2d.py myproject-bom.json
```

`facade-tool.html` opens in any browser — no install. Run the chat, then use the
**Drawing**, **3D Model** and **Part List** tabs. The Part List tab downloads the
BOM `.json`; feed that to `make_all.py` / `phase2d.py` for the production CAD output.

---

## 5. Outputs per project (`output/<project>/`)

| Output | What it is |
|--------|-----------|
| `bom.json` | Full BOM: members, glass schedule, bulk parts, linear metres |
| `<project>-drawing.dxf` | Dimensioned elevation + plan section + vertical section, layered |
| `stp_job_list.json` | Per-member cutting/machining manifest |
| `stp/` | Re-lengthed solids (one per member mark) |
| `stp_machined/` | Phase 2 — solids with the real drilled hole patterns |
| `viewer3d.html` | Self-contained 3D assembly (orbit, zoom, click-to-select, layer toggles) |

---

## 6. Status

| Stage | State |
|-------|-------|
| Database + rules | ✅ working, validated on ACL-00027 |
| BOM / marks / glass schedule | ✅ |
| Production DXF (3 views, dimensioned) | ✅ 0 audit errors, renders in AutoCAD |
| STP re-length (mid-bar, ends preserved) | ✅ valid solids at exact lengths |
| Phase 2 machining (holes) | ✅ valid machined solids; some holes auto-skipped (see below) |
| 3D viewer (standalone + in-tool tab) | ✅ |
| Generalisation | ✅ proven on a 2nd project (Tower B) |

**Machining notes:** a per-cut validity/volume guard skips holes that pass through
the hollow void (nothing to remove) or that would break the solid at an edge. All
manufacturable holes apply and every part validates. Applied counts are reported
per part when `phase2d.py` runs.

---

## 7. Next steps / Phase 2+

1. **Confirm EM017 offsets** and transom-end datum, then tune `machining_rules.json`.
2. **Transom end-prep notches** (coping where transom meets mullion) — framework
   exists in `stp_kernel.drill` (notch ops); needs the notch geometry.
3. **Fold `phase2d` into `make_all.py`** so machined STP is part of the one-command run.
4. **Feed machined solids into the 3D viewer** so holes display there too.
5. **Add more systems** (other Technal series, Schüco, Reynaers, Aluk…) by extending
   `mx-toggle-seed.json` — the schema and engine already generalise.

---

## 8. Known constraints

- The supplied template `.stp` files are **as-fabricated** parts, so their sections
  read larger than catalogue nominals (e.g. FM158 ≈ 153×84 vs 140×52). The generator
  faithfully reproduces the supplied geometry at the new length.
- The in-browser 3D tab uses clean parametric boxes (nominal sizes) for instant
  preview; `viewer3d.html` from the pipeline uses the true tessellated STP sections.
- The CAD kernel (`cadquery-ocp` / OpenCASCADE) is required only for STP generation;
  BOM, DXF and the browser tool work without it.
