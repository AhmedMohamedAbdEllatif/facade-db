# Facade AI — Curtain Wall BOM & Drawing Generator

Turns a simple wireframe + a few choices into a full curtain-wall package:
bill of materials, named parts, glass schedule, a dimensioned DXF (elevation +
plan section + vertical section), and machined STEP (.stp) solids — one per
unique member. Demo system: **Technal MX Toggle (Geode)**, validated against
real project **ACL-00027 (Harbour Lights)**.

## How it works

The AI is only the conversation layer. **Rules choose the parts**, not a guess:
every gasket / cleat / screw / toggle comes from the catalogue tables stored in
`mx-toggle-seed.json`. The user supplies just: system, glass thickness,
mullion, transom, steel reinforcement, wind load, and the wireframe
(mullion length + bay spacings + row heights). Everything else is derived.

### Key rules (from catalogue + verified on ACL-00027)
- **Transom cut** = bay spacing − 52 mm  (verified on all 5 real spacings)
- **Glass size** = axis spacing − 22 mm, both directions
- **Transoms** at every row boundary **including head and sill**
- **Infill → parts**: 6/8/28/30/31/32/34.76 mm → inner gasket (JM132/JM001/JM010)
  + glass holder + support; LA024 insert (= d−115) for double glazing
- **Toggle spacing** d from wind: P = F /(d·x/2), F = 600 N, x = shortest glass side
- **Cleats**: 1 per transom end; min 2 screws, max 70 mm gap
- **Part name ≠ part code**: marks (M-01, TR-01, GL-01) group parts identical in
  profile + length + machining

## Files

| File | Purpose |
|------|---------|
| `mx-toggle-seed.json` | The database: system, articles, compatibility, cutting & fastener rules |
| `engine.py` | Calc engine: wireframe → BOM, members (marks), glass list, part list |
| `dxfgen.py` | Production DXF: elevation + plan + vertical section, dimensioned, layered |
| `stp_kernel.py` | STEP kernel: mid-bar re-length (keeps end machining) + boolean machining |
| `run_pipeline.py` | One command: cfg/bom.json → bom.json + DXF + STP set |
| `facade-tool.html` | Browser tool: chatbot + wireframe input + live drawing + downloads |
| `stp-templates/` | The 7 supplied reference .stp profiles (geometry source) |
| `output/<project>/` | Generated deliverables per project |

## Run it

```bash
# one-time: install the CAD kernel (only needed for .stp)
pip install cadquery-ocp ezdxf

# generate everything for the demo
python3 run_pipeline.py

# or for your own design (use the BOM .json downloaded from facade-tool.html)
python3 run_pipeline.py myproject-bom.json
```

`facade-tool.html` opens in any browser — no install — and produces the BOM
JSON + a labeled DXF client-side. Feed that JSON to `run_pipeline.py` for the
dimensioned production DXF and the machined STP solids.

## Status

Working and validated end-to-end on two different projects:
- BOM, marks, glass schedule — matches ACL-00027 logic
- DXF — 0 audit errors, renders in AutoCAD
- STP — valid B-rep solids at exact cut lengths; mid-bar method preserves both
  machined ends; cleat-screw holes drilled on mullions

## Phase 2 (next)

1. **Transverse hole coordinates** — axial positions are exact; the across-section
   offsets for cleat/toggle holes need the supplier fab-drawing dimensions
   (the mullion is hollow, so holes sit on the side walls, not the centreline).
2. **Transom toggle holes & end-prep notches** — framework is in `stp_kernel.drill`
   (hole + notch ops); needs the per-bar hole pattern.
3. **More systems** — add other series/brands by extending `mx-toggle-seed.json`;
   the schema and engine already generalize.
