"""Runner for the FWR generator (fresh, correct arg parsing)."""
import json, os, sys
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import engine
import fwr_gen as F

def run(tpl, bom_path, out=None):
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
    tpl = "fwr_template.json"; bom_path = None; out = None
    a = sys.argv[1:]; i = 0
    while i < len(a):
        if a[i] == "--bom":
            bom_path = a[i + 1]; i += 2
        elif a[i] == "-o":
            out = a[i + 1]; i += 2
        else:
            tpl = a[i]; i += 1
    run(tpl, bom_path, out)
