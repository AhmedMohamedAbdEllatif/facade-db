"""
Facade AI - 3D viewer exporter
Tessellate each unique member solid (mid-bar re-lengthed) into a mesh,
canonicalize to a local frame (length along +Z, section centred in XY),
build the elevation assembly (instances + glass panels), and write a
self-contained viewer3d.html (Three.js, embedded geometry).

Usage:  python3 viewer_export.py [project.json | bom.json]
Writes: output/<project>/viewer3d.html
"""
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from engine import generate_bom
import stp_kernel as K

from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopoDS import TopoDS
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location

MODULE = 52
GLASS_JOINT = 22
TEMPLATE_MAP = {"FM158": "FM158-7001_4.stp", "SP077": "SP0077-7002_8.stp"}


def tessellate(shape, deflection=3.0, angular=0.5):
    """Return (verts[list of [x,y,z]], tris[list of [a,b,c]]) in shape coords."""
    BRepMesh_IncrementalMesh(shape, deflection, False, angular, True)
    verts, tris = [], []
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = TopoDS.Face_s(exp.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None:
            trsf = loc.Transformation()
            base = len(verts)
            n = tri.NbNodes()
            for i in range(1, n + 1):
                p = tri.Node(i)
                p2 = p.Transformed(trsf)
                verts.append([p2.X(), p2.Y(), p2.Z()])
            reversed_ = face.Orientation() == TopAbs_REVERSED
            for i in range(1, tri.NbTriangles() + 1):
                t = tri.Triangle(i)
                a, b, c = t.Get()
                a += base - 1; b += base - 1; c += base - 1
                if reversed_:
                    b, c = c, b
                tris.append([a, b, c])
        exp.Next()
    return verts, tris


def canonicalize(verts):
    """Remap so length axis -> local Z (from 0), section centred in XY.
    Returns (verts2, length, secW, secD)."""
    xs = [v[0] for v in verts]; ys = [v[1] for v in verts]; zs = [v[2] for v in verts]
    mins = [min(xs), min(ys), min(zs)]; maxs = [max(xs), max(ys), max(zs)]
    dims = [maxs[i] - mins[i] for i in range(3)]
    a = dims.index(max(dims))               # length axis
    others = [i for i in range(3) if i != a]
    b, c = others
    cb = (mins[b] + maxs[b]) / 2.0
    cc = (mins[c] + maxs[c]) / 2.0
    out = []
    for v in verts:
        out.append([v[b] - cb, v[c] - cc, v[a] - mins[a]])
    return out, dims[a], dims[b], dims[c]


def member_mesh(code, length):
    tpl = os.path.join(BASE, "stp-templates", TEMPLATE_MAP[code])
    shape = K.read_step(tpl)
    shape, _, _, _ = K.relength_midbar(shape, length)
    verts, tris = tessellate(shape)
    verts, L, w, d = canonicalize(verts)
    # flatten
    flat = []
    for v in verts:
        flat += [round(v[0], 1), round(v[1], 1), round(v[2], 1)]
    idx = []
    for t in tris:
        idx += t
    return {"pos": flat, "idx": idx, "length": round(L, 1),
            "secW": round(w, 1), "secD": round(d, 1)}


def build(cfg):
    bom = generate_bom(cfg)
    bays, rows, H = cfg["bays_mm"], cfg["rows_mm"], cfg["mullion_length_mm"]
    half = MODULE / 2.0
    xs = [0.0]
    for b in bays:
        xs.append(xs[-1] + b)
    ys = [0.0]
    for r in rows:
        ys.append(ys[-1] + r)

    mull_marks = bom["_marks"]["mullions"]
    tran_marks = bom["_marks"]["transoms"]

    # unique geometries keyed by (code,length)
    geoms = {}
    def geom_key(code, length):
        k = f"{code}_{int(length)}"
        if k not in geoms:
            geoms[k] = member_mesh(code, length)
        return k

    instances = []
    # mullions (vertical)
    for i, xm in enumerate(xs):
        k = geom_key(cfg["mullion"], H)
        instances.append({"mark": mull_marks[i], "code": cfg["mullion"], "geom": k,
                          "kind": "M", "anchor": [xm, 0, 0], "length": H})
    # transoms (horizontal) at every level incl head & sill
    for li, yb in enumerate(ys):
        if li == 0:            yc = MODULE / 2
        elif li == len(ys) - 1: yc = H - MODULE / 2
        else:                  yc = yb
        for i in range(len(bays)):
            cut = bays[i] - MODULE
            k = geom_key(cfg["transom"], cut)
            instances.append({"mark": tran_marks[i], "code": cfg["transom"], "geom": k,
                              "kind": "T", "anchor": [xs[i] + half, yc, 0], "length": cut})

    # glass panels (boxes)
    inf = next(r for r in bom["glass_list"])  # any, just for code label per size
    gl_by_size = {(g["width_mm"], g["height_mm"]): g for g in bom["glass_list"]}
    glass = []
    for i in range(len(bays)):
        for j in range(len(rows)):
            gw, gh = bays[i] - GLASS_JOINT, rows[j] - GLASS_JOINT
            cx = (xs[i] + xs[i + 1]) / 2
            yb = ys[j] + (MODULE if j == 0 else half)
            yt = ys[j + 1] - (MODULE if j == len(rows) - 1 else half)
            cy = (yb + yt) / 2
            g = gl_by_size[(gw, gh)]
            glass.append({"name": g["name"], "code": g["code"], "cx": cx, "cy": cy,
                          "w": gw, "h": gh})
    return {
        "project": cfg.get("project", ""),
        "meta": {"mullion": cfg["mullion"], "transom": cfg["transom"],
                 "infill": cfg["infill_mm"], "H": H,
                 "width": xs[-1] + MODULE, "wind": cfg["wind_pressure_pa"],
                 "d": bom["derived"]["toggle_spacing_d_governing_mm"]},
        "geoms": geoms, "instances": instances, "glass": glass,
    }


def write_html(data, path):
    html = HTML_TEMPLATE.replace("/*DATA*/", json.dumps(data))
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


HTML_TEMPLATE = r"""<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Facade AI - 3D Viewer</title>
<style>
 html,body{margin:0;height:100%;background:#0f1419;color:#e8eef4;font:14px 'Segoe UI',sans-serif;overflow:hidden}
 #c{position:fixed;inset:0}
 #hud{position:fixed;top:12px;left:12px;background:#1a222ccc;border:1px solid #2c3a48;border-radius:10px;padding:12px 14px;max-width:280px}
 #hud h1{font-size:15px;margin:0 0 4px}
 #hud small{color:#8aa0b4}
 .row{margin-top:8px}
 .row label{cursor:pointer;user-select:none}
 #info{position:fixed;top:12px;right:12px;background:#1a222ccc;border:1px solid #2c3a48;border-radius:10px;padding:12px 14px;min-width:200px;display:none}
 #info h2{font-size:14px;margin:0 0 6px;color:#3da9fc}
 #info div{margin:2px 0}
 #help{position:fixed;bottom:12px;left:12px;color:#8aa0b4;font-size:12px}
 input[type=checkbox]{vertical-align:middle}
</style></head><body>
<canvas id="c"></canvas>
<div id="hud">
 <h1 id="ptitle">Facade 3D</h1>
 <small id="psub"></small>
 <div class="row"><label><input type="checkbox" id="tM" checked> Mullions</label></div>
 <div class="row"><label><input type="checkbox" id="tT" checked> Transoms</label></div>
 <div class="row"><label><input type="checkbox" id="tG" checked> Glass</label></div>
 <div class="row"><button id="reset" style="background:#3da9fc;border:0;border-radius:7px;padding:6px 12px;color:#04111c;font-weight:600;cursor:pointer">Reset view</button></div>
</div>
<div id="info"><h2 id="iname"></h2><div id="ibody"></div></div>
<div id="help">drag = rotate · wheel = zoom · right-drag = pan · click a part to select</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
const DATA = /*DATA*/;
const S = 0.001; // mm -> m for nicer camera numbers
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0f1419);
const cv = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({canvas:cv, antialias:true});
const cam = new THREE.PerspectiveCamera(45, 1, 0.01, 1000);
function resize(){renderer.setSize(innerWidth,innerHeight);cam.aspect=innerWidth/innerHeight;cam.updateProjectionMatrix();}
addEventListener('resize',resize);

scene.add(new THREE.AmbientLight(0xffffff,0.55));
const dl=new THREE.DirectionalLight(0xffffff,0.8); dl.position.set(1,2,3); scene.add(dl);
const dl2=new THREE.DirectionalLight(0xffffff,0.35); dl2.position.set(-2,1,-2); scene.add(dl2);

const W = DATA.meta.width*S, H = DATA.meta.H*S;
const target = new THREE.Vector3(W/2, H/2, 0);

// build geometry cache
const geomCache = {};
function getGeom(key){
 if(geomCache[key]) return geomCache[key];
 const g = DATA.geoms[key];
 const bg = new THREE.BufferGeometry();
 const pos = new Float32Array(g.pos.length);
 for(let i=0;i<g.pos.length;i++) pos[i]=g.pos[i]*S;
 bg.setAttribute('position', new THREE.BufferAttribute(pos,3));
 bg.setIndex(g.idx);
 bg.computeVertexNormals();
 geomCache[key]=bg; return bg;
}

const groups={M:new THREE.Group(),T:new THREE.Group(),G:new THREE.Group()};
Object.values(groups).forEach(g=>scene.add(g));
const pickable=[];

const matMull=new THREE.MeshStandardMaterial({color:0x6f86c6,metalness:.4,roughness:.5,side:THREE.DoubleSide});
const matTran=new THREE.MeshStandardMaterial({color:0x5fae7a,metalness:.4,roughness:.5,side:THREE.DoubleSide});
const matGlass=new THREE.MeshStandardMaterial({color:0x9fd6ef,metalness:.1,roughness:.05,transparent:true,opacity:0.32,side:THREE.DoubleSide});

// members
for(const inst of DATA.instances){
 const bg=getGeom(inst.geom);
 const mat=(inst.kind==='M'?matMull:matTran).clone();
 const m=new THREE.Mesh(bg,mat);
 // canonical: length along +Z, section centred XY
 if(inst.kind==='M'){            // vertical: Z(len)->Y, X->X, Y->Z(depth)
   m.rotation.x=-Math.PI/2;
   m.position.set(inst.anchor[0]*S, 0, 0);
 } else {                        // transom: Z(len)->X, X->Z, Y->Y
   m.rotation.y=Math.PI/2;
   m.position.set(inst.anchor[0]*S, inst.anchor[1]*S, 0);
 }
 m.userData={mark:inst.mark,code:inst.code,length:inst.length,kind:inst.kind};
 groups[inst.kind].add(m); pickable.push(m);
}
// glass
for(const g of DATA.glass){
 const geo=new THREE.BoxGeometry(g.w*S,g.h*S,0.028*1);
 const m=new THREE.Mesh(geo,matGlass.clone());
 m.position.set(g.cx*S,g.cy*S,0.07);
 m.userData={mark:g.name,code:g.code,length:g.w+' x '+g.h,kind:'G'};
 groups.G.add(m); pickable.push(m);
}

document.getElementById('ptitle').textContent=DATA.project||'Facade 3D';
document.getElementById('psub').textContent=`${DATA.meta.mullion}/${DATA.meta.transom} · ${DATA.meta.infill}mm · ${DATA.meta.wind}Pa · d=${DATA.meta.d}mm`;

// ---- simple orbit controls ----
let dist=Math.max(W,H)*1.8, yaw=0.5, pitch=0.25, panX=0, panY=0;
function updateCam(){
 const tx=target.x+panX, ty=target.y+panY, tz=target.z;
 cam.position.set(tx+dist*Math.cos(pitch)*Math.sin(yaw),
                  ty+dist*Math.sin(pitch),
                  tz+dist*Math.cos(pitch)*Math.cos(yaw));
 cam.lookAt(tx,ty,tz);
}
let drag=null,lx=0,ly=0;
cv.addEventListener('mousedown',e=>{drag=e.button===2?'pan':'rot';lx=e.clientX;ly=e.clientY;e.preventDefault();});
addEventListener('mouseup',()=>drag=null);
addEventListener('mousemove',e=>{
 if(!drag)return;const dx=e.clientX-lx,dy=e.clientY-ly;lx=e.clientX;ly=e.clientY;
 if(drag==='rot'){yaw-=dx*0.008;pitch=Math.max(-1.4,Math.min(1.4,pitch+dy*0.008));}
 else{panX-=dx*dist*0.0012;panY+=dy*dist*0.0012;}
 updateCam();
});
cv.addEventListener('wheel',e=>{dist*=(1+Math.sign(e.deltaY)*0.1);dist=Math.max(0.3,dist);updateCam();e.preventDefault();},{passive:false});
cv.addEventListener('contextmenu',e=>e.preventDefault());
document.getElementById('reset').onclick=()=>{dist=Math.max(W,H)*1.8;yaw=0.5;pitch=0.25;panX=panY=0;updateCam();};

// ---- selection ----
const ray=new THREE.Raycaster(), mouse=new THREE.Vector2();
let selected=null, selMat=null;
cv.addEventListener('click',e=>{
 if(Math.abs(e.clientX-lx)>3)return;
 mouse.x=(e.clientX/innerWidth)*2-1; mouse.y=-(e.clientY/innerHeight)*2+1;
 ray.setFromCamera(mouse,cam);
 const hits=ray.intersectObjects(pickable.filter(m=>m.parent.visible),false);
 if(selected){selected.material.emissive.setHex(0x000000);}
 if(hits.length){
   selected=hits[0].object;
   selected.material.emissive=new THREE.Color(0xffaa00);
   selected.material.emissiveIntensity=0.6;
   const u=selected.userData;
   document.getElementById('info').style.display='block';
   document.getElementById('iname').textContent=u.mark;
   document.getElementById('ibody').innerHTML=
     `<div>Type: ${ {M:'Mullion',T:'Transom',G:'Glass'}[u.kind] }</div>`+
     `<div>Code: ${u.code}</div>`+
     `<div>${u.kind==='G'?'Size':'Length'}: ${u.length}${u.kind==='G'?' mm':' mm'}</div>`;
 } else { selected=null; document.getElementById('info').style.display='none'; }
});

document.getElementById('tM').onchange=e=>groups.M.visible=e.target.checked;
document.getElementById('tT').onchange=e=>groups.T.visible=e.target.checked;
document.getElementById('tG').onchange=e=>groups.G.visible=e.target.checked;

resize(); updateCam();
(function loop(){requestAnimationFrame(loop);renderer.render(scene,cam);})();
</script></body></html>"""


def main(cfg_path=None):
    if cfg_path:
        d = json.load(open(cfg_path))
        cfg = d["inputs"] if "inputs" in d else d
    else:
        cfg = {"project": "HARBOUR LIGHTS (demo)", "series": "MX Toggle (Geode)",
               "infill_mm": 30, "glazing": "double", "mullion": "FM158", "transom": "SP077",
               "mullion_length_mm": 3128, "bays_mm": [975, 975, 1200, 1200],
               "rows_mm": [1000, 1128, 1000], "wind_pressure_pa": 1800,
               "steel_reinforcement": "60x40x4"}
    data = build(cfg)
    proj = (cfg.get("project") or "facade").replace(" ", "_").replace("(", "").replace(")", "")
    out = os.path.join(BASE, "output", proj)
    os.makedirs(out, exist_ok=True)
    p = write_html(data, os.path.join(out, "viewer3d.html"))
    ntri = sum(len(g["idx"]) // 3 for g in data["geoms"].values())
    print(f"viewer -> output/{proj}/viewer3d.html")
    print(f"  geoms={len(data['geoms'])} instances={len(data['instances'])} "
          f"glass={len(data['glass'])} unique_tris={ntri}")
    return p


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
