"""Runner for the FWR generator (bypasses any mount-truncated main())."""
import json, os, sys
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import engine
import fwr_gen as F


def main(tpl="fwr_template.json", bom_path=None, out=None):
    D = json.load(open(os.path.join(BASE, tpl)))
    raw = json.load(open(bom_path))
    bom = engine.generate_bom(raw["inputs"])
    D["_bom"] = bom; D["_inp"] = raw["inputs"]
    if D["work_order"]["project_name"] in ("________", ""):
        D["work_order"]["project_name"] = raw["inputs"].get("project", "________")
    rp = os.path.join(BASE, "machining_rules.json")
    if os.path.exists(rp):
        F.RULES = json.load(open(rp))
    if not out:
        out = os.path.join(BASE, "output", "FWR_" + D["work_order"]["project_name"].replace(" ", "_") + ".pdf")
        os.makedirs(os.path.dirname(out), exist_ok=True)
    F.build(D, out)
    sys.stderr.write("FWR PDF -> " + out + "\n")
    return out


if __name__ == "__main__":
    b = None; o = None; t = "fwr_template.json"
    a = sys.argv[1:]
    skip = False
    for i, x in enumerate(a):
        if skip:
            skip = False; continue
        if x == "--bom": b = a[i + 1]; skip = True
        elif x == "-o": o = a[i + 1]; skip = True
        elif not x.startswith("-"):
            t = x
    main(t, b, o)
