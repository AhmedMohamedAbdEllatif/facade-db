# Facade AI Database — Design v0.1
Demo basis: Technal MX Toggle catalogue + project ACL-00027 (Harbour Lights)

## What I confirmed from your data

**The transom cutting rule works.** Catalogue p.24 says transom cut = L − 52. Every transom in your BOM matches:
923 = 975−52, 1148 = 1200−52, 1068 = 1120−52, 1111 = 1163−52, 565 = 617−52.
So from wireframe input (spacing) alone, the system can compute every transom cut length.

**The mullion kit-of-parts is consistent.** Every mullion assembly in ACL-00027 is:
1× FM158 (cut to floor height) + 1× SG043 isolator (same length) + 1× MX5017 steel reinforcement (same length) + 2× JM010 gasket (same length) + N× FM093 cleat @126mm (N = transom connections) + cleat screws TVE101.
This is exactly the "assembly template" pattern the database will use.

**Cleat selection is a lookup table.** Catalogue p.18: FM158/FM255/FM256 → EM017, FM155 → EM014, etc. This is the compatibility-matrix shape for the whole system.

## Database structure (5 tables/collections)

1. **systems** — brand, series, module width (52), cutting allowance (0.5)
2. **articles** — every code: profiles, gaskets, cleats, screws, seals. With role, dimensions, weight/m, stock length, DXF section reference
3. **compatibility_rules** — (input condition) → (article). E.g. glass 28mm → gasket X; mullion FM158 → cleat EM017
4. **cutting_rules** — formulas per role: mullion = H_floor − gap; transom = spacing − 52; cleat = 126 fixed
5. **assembly_templates** — the kit-of-parts per assembly type with qty formulas

All seeded in `mx-toggle-seed.json` from your real data.

## How the user flow maps to it

| User input | DB action |
|---|---|
| "I want Technal" | list series where brand=TECHNAL |
| "MX Toggle" | load series, ask glass thickness + mullion/transom refs |
| glass = 28mm | compatibility_rules → gaskets, toggle, pressure parts |
| mullion FM158, transom SP077 | compatibility_rules → cleat, screws, isolator, reinforcement |
| wireframe H×W, panels, spacing | cutting_rules + assembly_templates → full BOM with lengths & qty |

Then: JSON export (direct), DXF elevation (wireframe geometry, easy), STP (needs profile sections — see gaps).

## Data gaps — status (updated after user answers)

1. ~~Glass-thickness charts~~ **CLOSED** — infill table from catalogue p.20 now in DB (6/8/28/30/31/32/34.76mm → inner gasket JM132/JM001/JM010 + holder LA025/LA026 + support LA027; LA024 insert channel for double glazing, length d−115).
2. ~~Toggle distribution~~ **CLOSED** — p.9 rules in DB: edge 100–150mm, min 2 points/side, d from wind formula P = F/(d·x/2) with F = 600N max, x = shortest glass dimension, same d both directions.
3. ~~MX5017~~ **CLOSED** — MX5017 = external foam gasket. Steel reinforcement has no part code (specified by tube size, per inertia chart p.13).
4. ~~Screws~~ **CLOSED** — min 2 per cleat, max 70mm gap between screws (126mm cleat → 2). One cleat per transom end = 2 per transom.
5. ~~Profile geometry~~ **CLOSED** — 7 reference STP files received (FM158, SP0077, FM093, SG043 ×2, JM010, MX5017). Valid STEP AP214, mm units. These are the geometry templates for STP generation.
6. ~~Mullion length~~ **CLOSED** — user enters exact mullion length on the wireframe, no formula.

## Remaining open questions (small)

- **TSP0066 vs LA025 / MX2424 vs LA027**: demo project uses TME codes (TSP0066 toggle, MX2424 support), catalogue shows LA025/LA026/LA027. Confirm whether TME codes are regional equivalents and which the tool should output.
- **Wind pressure input**: toggle spacing d depends on wind pressure. Should the user enter wind pressure (Pa) on the wireframe page, or enter d directly?

## Next step (agreed basis)

Build the calculation engine and validate it by regenerating the ACL-00027 BOM from grid dimensions alone — if the generated cutting list matches the real one, the engine is proven. Then the input page + chat flow on top.
