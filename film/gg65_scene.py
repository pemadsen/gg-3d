"""
Garden Grid 65 med Grow Core - fotorealistisk gå-film i Blender (Cycles).

Bygger anlægget af de rigtige CAD-dele i ../dele.json med samme placeringslogik som
konfiguratoren (byg() i index.html), indretter Sanctuary, Grow Core og dækket, bygger huset
og haven, og lægger en kamerasti, hvor man går ud af huset, op på anlægget og rundt.

Kør (Blender 4.2+, testet med 5.0):
    blender -b -P film/gg65_scene.py -- --gem film/gg65.blend
eller åbn filen i Blenders Scripting-fane og tryk Run Script.

Enheder: CAD-delene er i mm med Z op og nord = +Y. Scenen er i meter.
"""
import base64
import importlib
import json
import math
import os
import struct
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HER = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if HER not in sys.path:
    sys.path.insert(0, HER)
import gg_geo as G            # noqa: E402
import gg_indretning as IND   # noqa: E402
import gg_kamera as KAM       # noqa: E402
import gg_materialer as MAT   # noqa: E402

for _m in (MAT, G, IND, KAM):   # så ændringer slår igennem ved gentagen kørsel i Blender
    importlib.reload(_m)

DELE_JSON = os.path.normpath(os.path.join(HER, "..", "dele.json"))
SOL_TID = 15.0                 # soltid 21. juni ved 56° nord: sommereftermiddag, sol fra sydvest
DEKL = 23.44
LAT = 56.0
MM = 0.001

# Grid 65 fra konfiguratoren + en Grow Core i den indre vinkel (døren mod øst, ud mod lamelmodulerne)
ANLAEG = [
    ((0, 0), dict(tag="sol", rum="sanctuary", tek=None, rot=0)),
    ((1, 0), dict(tag="sol", rum=None, tek="ut1", rot=0)),
    ((2, 0), dict(tag="sol", rum=None, tek=None, rot=0)),
    ((2, 1), dict(tag="lamel", rum=None, tek=None, rot=0)),
    ((2, 2), dict(tag="lamel", rum=None, tek=None, rot=0)),
    ((1, 1), dict(tag="glas", rum="grow", tek=None, rot=1)),
]
PLADS = {"t": "tek_techcore", "1": "tek_kammer1", "2": "tek_kammer2", "u": "tek_udedel", "o": "tek_opbevaring",
         "p": "tek_plantekasse", "h": "tek_hynder", "r": "tek_redskaber", "U": "tek_utility_a", "V": "tek_utility_b"}
SIDER = [("S", 0, 0, -1), ("Ø", 90, 1, 0), ("N", 180, 0, 1), ("V", 270, -1, 0)]


def argv():
    a = sys.argv
    return a[a.index("--") + 1:] if "--" in a else []


def samling(navn, foraelder=None):
    c = bpy.data.collections.new(navn)
    (foraelder or bpy.context.scene.collection).children.link(c)
    return c


# --- Del-bibliotek fra dele.json (GLB) ------------------------------------------------
def laes_glb(sti):
    d = json.load(open(sti))
    b = base64.b64decode(d["glb"])
    n = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + n])
    return d["maal"], j, b[20 + n + 8:]


def accessor(j, binb, i):
    a = j["accessors"][i]
    bv = j["bufferViews"][a["bufferView"]]
    typ = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
    k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    arr = np.frombuffer(binb, dtype=typ, count=a["count"] * k, offset=start)
    return arr.reshape(-1, k) if k > 1 else arr


def laes_primitiver(j, binb):
    """del -> liste af (materiale, positioner i mm, normaler, trekanter)"""
    nodes = j["nodes"]
    dele = {}
    for top in nodes[0]["children"]:
        prim = []
        for c in nodes[top].get("children", []):
            nd = nodes[c]
            matnavn = nd["name"].split("__")[1]
            for p in j["meshes"][nd["mesh"]]["primitives"]:
                prim.append((matnavn,
                             accessor(j, binb, p["attributes"]["POSITION"]).astype(np.float64),
                             accessor(j, binb, p["attributes"]["NORMAL"]).astype(np.float64),
                             accessor(j, binb, p["indices"]).astype(np.int64).reshape(-1, 3)))
        dele[nodes[top]["name"]] = prim
    return dele


def lav_mesh(navn, prim, M, flyt=(), skjul=()):
    """
    Bygger én Blender-mesh af en dels primitiver.
    flyt: [(materiale, bbox_mm (x0,y0,x1,y1), delta_mm (dx,dy,dz))] - fx en skydedør der er skubbet til side.
    skjul: materialer der udelades (fx CAD-planterne i Grow Core, som erstattes af rigtige planter).
    """
    P, N, F, MI, mats = [], [], [], [], []
    off = 0
    for matnavn, pos, nor, idx in prim:
        if matnavn in skjul:
            continue
        pos = pos.copy()
        for (fm, bb, d) in flyt:
            if fm == matnavn:
                c = pos.mean(0)
                if bb[0] <= c[0] <= bb[2] and bb[1] <= c[1] <= bb[3]:
                    pos += np.asarray(d, float)
        if matnavn not in mats:
            mats.append(matnavn)
        P.append(pos * MM)
        N.append(nor)
        F.append(idx + off)
        MI.append(np.full(len(idx), mats.index(matnavn)))
        off += len(pos)
    P, N, F, MI = np.concatenate(P), np.concatenate(N), np.concatenate(F), np.concatenate(MI)
    me = bpy.data.meshes.new("del_" + navn)
    me.vertices.add(len(P))
    me.vertices.foreach_set("co", P.ravel())
    me.loops.add(F.size)
    me.loops.foreach_set("vertex_index", F.ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3))
    me.polygons.foreach_set("material_index", MI)
    nf = N[F]
    flad = np.all(np.abs(nf - nf[:, :1]).sum(-1) < 1e-3, axis=1)
    me.polygons.foreach_set("use_smooth", ~flad)
    me.update()
    me.validate()
    if (~flad).any():
        me.normals_split_custom_set([tuple(n) for n in N[F].reshape(-1, 3)])
    for mn in mats:
        me.materials.append(M.get(mn, M["corten"]))
    return me


def byg_bibliotek(dele, M):
    lib = {navn: lav_mesh(navn, prim, M) for navn, prim in dele.items()}
    # Sanctuary med skydedøren åben: glasparti 2 og 3 skubbet ind foran 4 og 5 (åbning 0,84-2,18 m)
    lib["sanctuary_aaben"] = lav_mesh("sanctuary_aaben", dele["sanctuary"], M,
                                      flyt=[("glas", (830, 0, 2190, 200), (1360, 45, 0))])
    # Grow Core: skydedøren i glasvæggen skubbet til side, og CAD-planterne erstattes af rigtige planter
    lib["glasvaeg_doer_aaben"] = lav_mesh("glasvaeg_doer_aaben", dele["glasvaeg_doer"], M,
                                          flyt=[("glas", (1290, 0, 2410, 200), (1150, 60, 0))])
    lib["hoejbede_uden_planter"] = lav_mesh("hoejbede_uden_planter", dele["hoejbede"], M, skjul=("plante",))
    return lib


def celle_matrix(i, j, rot, CC):
    """Matrix fra en dels lokale koordinater (m, 0..CC) til verden for et centreret, drejet modul."""
    h = CC / 2
    return (Matrix.Translation((i * CC + h, j * CC + h, 0)) @ Matrix.Rotation(math.radians(rot * 90), 4, "Z")
            @ Matrix.Translation((-h, -h, 0)))


# --- Anlægget (port af byg() i index.html) -------------------------------------------
KATEGORI = {
    "skrue": 0, "bundnode": 1, "bundvange": 2, "gulv": 3, "gulv_tek": 3, "gulv_slot": 3, "node": 4, "rem": 5, "led": 6,
    "sol": 7, "lamel": 7, "glastag": 7,
}


def dele_liste(maal, celler):
    """
    Alle dele i et anlæg som [(mesh-navn, Matrix, kategori)], med samme regler som byg() i index.html.
    celler: {(i, j): dict(tag, rum, tek, rot)}. Kategorien er byggeordenen: skruer først, møbler sidst.
    """
    CC = maal["cc"]
    ud = []

    def inst(navn, x, y, vinkel=0, sy=1, centreret=False, dx=0, mesh=None):
        if centreret:
            h = CC / 2
            gpos, ppos = (x + h, y + h), (-h + dx, -h)
        else:
            gpos, ppos = (x, y), (0, 0)
        mat = (Matrix.Translation((gpos[0] * MM, gpos[1] * MM, 0)) @ Matrix.Rotation(math.radians(vinkel), 4, "Z")
               @ Matrix.Diagonal((1, sy, 1, 1)) @ Matrix.Translation((ppos[0] * MM, ppos[1] * MM, 0)))
        ud.append((mesh or navn, mat, KATEGORI.get(navn, 8)))

    punkter, tagpunkter, kanter, skruer = set(), set(), {}, set()

    def kant(k, udad, tag):
        kanter.setdefault(k, []).append((udad, tag))

    for (i, j), c in celler.items():
        tag = c["tag"] != "daek"
        for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
            punkter.add((i + a, j + b))
            if tag:
                tagpunkter.add((i + a, j + b))
        kant(("x", i, j), -1, tag)
        kant(("x", i, j + 1), 1, tag)
        kant(("y", i, j), -1, tag)
        kant(("y", i + 1, j), 1, tag)
        for a in range(3):
            for b in range(3):
                skruer.add((2 * i + a, 2 * j + b))

    def retning(akse, udad):
        return dict(sy=1 if udad < 0 else -1) if akse == "x" else dict(vinkel=90, sy=1 if udad > 0 else -1)

    for (akse, i, j), u in sorted(kanter.items()):
        ub = u[0][0] if len(u) == 1 else -1
        inst("bundvange", i * CC, j * CC, **retning(akse, ub))
        ut = [e for e in u if e[1]]
        if ut:
            o = retning(akse, ut[0][0] if len(ut) == 1 else -1)
            inst("rem", i * CC, j * CC, **o)
            inst("led", i * CC, j * CC, **o)
            if len(ut) == 2:
                inst("led", i * CC, j * CC, **{**o, "sy": -o.get("sy", 1)})
    for (i, j) in sorted(punkter):
        inst("node" if (i, j) in tagpunkter else "bundnode", i * CC, j * CC)
    for (a, b) in sorted(skruer):
        inst("skrue", a * CC / 2, b * CC / 2)

    for (i, j), c in sorted(celler.items()):
        x0, y0, rot = i * CC, j * CC, c["rot"] * 90
        if c["tek"]:
            inst("gulv_tek", x0, y0, vinkel=rot, centreret=True)
            for n, p in enumerate(c["tek"]):
                dx = -n * maal["tek_plads"]
                inst("gulv_slot" if p == "-" else PLADS[p], x0, y0, vinkel=rot, centreret=True, dx=dx)
        elif c["rum"] == "grow":
            inst("gulv_tek", x0, y0, vinkel=rot, centreret=True)
        else:
            inst("gulv", x0, y0)
        if c["tag"] == "sol":
            inst("sol", x0, y0)
        if c["tag"] == "lamel":
            inst("lamel", x0, y0)
        if c["tag"] == "glas":
            inst("glastag", x0, y0)
        if c["rum"] == "sanctuary":
            inst("sanctuary", x0, y0, vinkel=rot, centreret=True, mesh="sanctuary_aaben")
        elif c["rum"] in ("shelter", "work", "utility"):
            inst(c["rum"], x0, y0, vinkel=rot, centreret=True)
        if c["rum"] == "grow":
            inst("hoejbede", x0, y0, vinkel=rot, centreret=True, mesh="hoejbede_uden_planter")
            for _, v, di, dj in SIDER:
                nb = celler.get((i + di, j + dj))
                if nb and nb["rum"] == "grow":
                    continue
                if v == rot:
                    inst("glasvaeg_doer", x0, y0, vinkel=v, centreret=True, mesh="glasvaeg_doer_aaben")
                else:
                    inst("glasvaeg", x0, y0, vinkel=v, centreret=True)
    return ud


def byg_anlaeg(maal, lib, coll, celler=None):
    celler = celler or {k: v for k, v in ANLAEG}
    for mesh, mat, _ in dele_liste(maal, celler):
        ob = bpy.data.objects.new(mesh, lib[mesh])
        ob.matrix_world = mat
        coll.objects.link(ob)
    return celler


# --- Sol og himmel ----------------------------------------------------------------------
def solretning(tid, dekl=DEKL, lat=LAT):
    """Solhøjde og azimut (fra nord, med uret) for soltid 'tid' (timer)."""
    H = math.radians(15 * (tid - 12))
    d, phi = math.radians(dekl), math.radians(lat)
    alt = math.asin(math.sin(phi) * math.sin(d) + math.cos(phi) * math.cos(d) * math.cos(H))
    az = math.atan2(-math.sin(H) * math.cos(d), math.cos(phi) * math.sin(d) - math.sin(phi) * math.cos(d) * math.cos(H))
    return alt, az % (2 * math.pi)


def skyer(nt, himmel_bg, out):
    """
    Spredte sommerskyer (cumulus) projiceret på et skylag. Kun synlige for kameraet og i spejlinger,
    så de ikke ændrer lyset i scenen fra billede til billede.
    """
    N, L = nt.nodes, nt.links
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Generated"], sep.inputs["Vector"])
    zp = N.new("ShaderNodeMath"); zp.operation = "ADD"; zp.inputs[1].default_value = 0.06
    L.new(sep.outputs["Z"], zp.inputs[0])
    ux = N.new("ShaderNodeMath"); ux.operation = "DIVIDE"
    uy = N.new("ShaderNodeMath"); uy.operation = "DIVIDE"
    L.new(sep.outputs["X"], ux.inputs[0]); L.new(zp.outputs[0], ux.inputs[1])
    L.new(sep.outputs["Y"], uy.inputs[0]); L.new(zp.outputs[0], uy.inputs[1])
    vec = N.new("ShaderNodeCombineXYZ")
    L.new(ux.outputs[0], vec.inputs["X"]); L.new(uy.outputs[0], vec.inputs["Y"])
    vec.inputs["Z"].default_value = 3.7
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.7
    nz.inputs["Detail"].default_value = 10.0
    nz.inputs["Roughness"].default_value = 0.62
    L.new(vec.outputs[0], nz.inputs["Vector"])
    maske = N.new("ShaderNodeMapRange")
    maske.inputs["From Min"].default_value = 0.535
    maske.inputs["From Max"].default_value = 0.63
    L.new(nz.outputs["Fac"], maske.inputs["Value"])
    # ingen skyer helt nede ved horisonten (dis) og ingen under den
    hor = N.new("ShaderNodeMapRange")
    hor.inputs["From Min"].default_value = 0.03
    hor.inputs["From Max"].default_value = 0.22
    L.new(sep.outputs["Z"], hor.inputs["Value"])
    m2 = N.new("ShaderNodeMath"); m2.operation = "MULTIPLY"
    L.new(maske.outputs["Result"], m2.inputs[0]); L.new(hor.outputs["Result"], m2.inputs[1])
    # lys top, grålig bund: en forskudt støj giver skygge i skyerne
    nz2 = N.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 2.5
    nz2.inputs["Detail"].default_value = 5.0
    L.new(vec.outputs[0], nz2.inputs["Vector"])
    skraa = N.new("ShaderNodeValToRGB")
    skraa.color_ramp.elements[0].position = 0.3
    skraa.color_ramp.elements[0].color = (0.62, 0.65, 0.72, 1)
    skraa.color_ramp.elements[1].position = 0.7
    skraa.color_ramp.elements[1].color = (1.0, 0.98, 0.95, 1)
    L.new(nz2.outputs["Fac"], skraa.inputs["Fac"])
    sky_bg = N.new("ShaderNodeBackground")
    sky_bg.inputs["Strength"].default_value = 2.3
    L.new(skraa.outputs["Color"], sky_bg.inputs["Color"])
    lp = N.new("ShaderNodeLightPath")
    synlig = N.new("ShaderNodeMath"); synlig.operation = "MAXIMUM"
    L.new(lp.outputs["Is Camera Ray"], synlig.inputs[0]); L.new(lp.outputs["Is Glossy Ray"], synlig.inputs[1])
    fac = N.new("ShaderNodeMath"); fac.operation = "MULTIPLY"
    L.new(m2.outputs[0], fac.inputs[0]); L.new(synlig.outputs[0], fac.inputs[1])
    mix = N.new("ShaderNodeMixShader")
    L.new(fac.outputs[0], mix.inputs[0])
    L.new(himmel_bg.outputs["Background"], mix.inputs[1])
    L.new(sky_bg.outputs["Background"], mix.inputs[2])
    L.new(mix.outputs["Shader"], out.inputs["Surface"])


def himmel_og_sol(sc):
    alt, az = solretning(SOL_TID)
    w = bpy.data.worlds.new("Sommerhimmel")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    typer = sky.bl_rna.properties["sky_type"].enum_items.keys()
    sky.sky_type = "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in typer else "NISHITA"
    sky.sun_disc = False
    sky.sun_elevation = alt
    sky.sun_rotation = az            # målt: 0 = sol mod nord (+Y), 90° = øst (+X)
    # navnene er ændret mellem versioner (dust_density hedder aerosol_density fra Blender 5.0)
    for navn, v in (("altitude", 30), ("air_density", 1.0), ("aerosol_density", 0.7), ("dust_density", 0.7),
                    ("ozone_density", 1.0)):
        if hasattr(sky, navn):
            setattr(sky, navn, v)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.34
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    skyer(nt, bg, out)
    ld = bpy.data.lights.new("Sol", "SUN")
    ld.energy = 5.0
    ld.angle = math.radians(0.55)
    ld.color = (1.0, 0.93, 0.84)
    so = bpy.data.objects.new("Sol", ld)
    sc.collection.objects.link(so)
    d = Vector((math.sin(az) * math.cos(alt), math.cos(az) * math.cos(alt), math.sin(alt)))
    so.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return alt, az


# --- Render-indstillinger ---------------------------------------------------------------
def render_indstillinger(sc):
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.samples = 128
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    cy.max_bounces = 8
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 3
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 8
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    cy.sample_clamp_indirect = 6.0
    try:
        cy.use_light_tree = True
    except Exception:
        pass
    cy.use_animated_seed = True              # støjmønsteret følger ikke skærmen, når kameraet bevæger sig
    sc.render.use_motion_blur = True         # let bevægelsesuskarphed som et rigtigt filmkamera
    sc.render.motion_blur_shutter = 0.4
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "8"
    for vt, look in (("AgX", "AgX - Medium High Contrast"), ("Filmic", "Medium High Contrast")):
        try:
            sc.view_settings.view_transform = vt
            try:
                sc.view_settings.look = look
            except Exception:
                pass
            break
        except Exception:
            continue
    sc.view_settings.exposure = 0.0


def main():
    a = argv()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    M = MAT.alle_materialer()
    maal, j, binb = laes_glb(DELE_JSON)
    lib = byg_bibliotek(laes_primitiver(j, binb), M)
    celler = byg_anlaeg(maal, lib, samling("GardenGrid65"))
    CC = maal["cc"] * MM
    rng = np.random.default_rng(7)
    himmel_og_sol(sc)
    IND.byg_alt(sc, maal, celler, M, rng, samling, lambda i, j, rot: celle_matrix(i, j, rot, CC))
    KAM.gaa_kamera(sc)
    render_indstillinger(sc)
    if "--gem" in a:
        sti = os.path.abspath(a[a.index("--gem") + 1])
        bpy.ops.wm.save_as_mainfile(filepath=sti, compress=True)
        print("Gemt:", sti)


if __name__ == "__main__":
    main()
