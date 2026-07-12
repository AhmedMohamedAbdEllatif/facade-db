"""
Facade AI - full deliverable in one command.
Runs the BOM + DXF + STP pipeline, then builds the 3D viewer.

Usage:  python3 make_all.py [project.json | bom.json]
Output: output/<project>/  ->  bom.json, <project>-drawing.dxf,
        stp_job_list.json, stp/*.stp, viewer3d.html
"""
import sys, os
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import run_pipeline
import viewer_export

def main(cfg_path=None):
    run_pipeline.main(cfg_path)
    viewer_export.main(cfg_path)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
