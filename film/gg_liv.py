"""
Liv i haven: vind i græs og planter, sommerfugle og humlebier.

    import gg_liv
    gg_liv.tilfoej_liv(sc)                 # efter at scenen er bygget (eller en .blend er åbnet)

Vinden er en sum af sinusbølger (ingen støj), så Python kan regne præcis det samme ud som Geometry
Nodes. Det bruges til at lade insekter, der sidder på en blomst, følge blomsten, når den svajer.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Vector

FPS = 25
VIND_RETNING = (0.82, 0.48)          # vinden kommer fra sydvest og blæser mod nordøst


# --- Vinden -------------------------------------------------------------------------------------
def vind_xy(px, py, t, skala):
    """Vindens udsving (uden amplitude og højdefaktor) i punktet (px, py) til tiden t (allerede ganget med tempo)."""
    g = 0.5 + 0.5 * math.sin(0.37 * t + 0.21 * px + 0.13 * py)               # vindstød, der ruller hen over haven
    a, b = px * skala, py * skala
    ox = (0.6 * math.sin(1.7 * t + 2.1 * a + 1.3 * b) + 0.35 * math.sin(2.9 * t + 3.7 * b - 1.1 * a + 1.0)
          + 0.15 * math.sin(7.3 * t + 9.0 * a + 5.0 * b))
    oy = (0.6 * math.sin(1.3 * t + 1.7 * b - 2.3 * a + 2.0) + 0.35 * math.sin(3.3 * t + 2.9 * a + 3.1 * b + 0.5)
          + 0.15 * math.sin(6.1 * t + 8.0 * b - 7.0 * a))
    k = 0.45 + 0.55 * g
    return VIND_RETNING[0] * 0.7 * g + k * ox, VIND_RETNING[1] * 0.7 * g + k * oy


def flagren_xy(px, py, sek):
    """Bladenes sitren: hurtig (2-3 gange i sekundet) og kortbølget (ca. 15 cm), uafhængig af vindens skala."""
    fx = math.sin(12.7 * sek + 41.0 * px + 23.0 * py) + 0.6 * math.sin(17.3 * sek + 29.0 * py - 37.0 * px)
    fy = math.sin(14.1 * sek + 31.0 * py - 27.0 * px + 1.3) + 0.6 * math.sin(19.1 * sek + 43.0 * px + 21.0 * py)
    return fx, fy


def vind_forskydning(p, sek, par):
    """Samme forskydning som Vind-noden giver punktet p (lokale koordinater) til sekund 'sek'."""
    amp, hoejde, bund, skala, tempo, flagren = (tuple(par) + (0.0,))[:6]
    sek = sek + 1.0 / FPS                    # Blenders scenetid er billede/fps, filmtiden er (billede - 1)/fps
    h = min(1.0, max(0.0, (p[2] - bund) / hoejde))
    f = amp * h ** 1.7
    wx, wy = vind_xy(p[0], p[1], sek * tempo, skala)
    fx, fy = flagren_xy(p[0], p[1], sek)
    return Vector((wx * f + fx * flagren * h, wy * f + fy * flagren * h, 0.0))


class _Udtryk:
    """Lille hjælper, der bygger regneudtryk som Math-noder."""

    def __init__(self, ng):
        self.N, self.L = ng.nodes, ng.links

    def _op(self, op, *args):
        n = self.N.new("ShaderNodeMath")
        n.operation = op
        for i, x in enumerate(args):
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = float(x)
            else:
                self.L.new(x, n.inputs[i])
        return n.outputs[0]

    def add(self, *xs):
        r = xs[0]
        for x in xs[1:]:
            r = self._op("ADD", r, x)
        return r

    def mul(self, a, b):
        return self._op("MULTIPLY", a, b)

    def sin(self, a):
        return self._op("SINE", a)

    def lin(self, *led):
        """sum af k*x (+ konstant): lin((k1, x1), (k2, x2), c)"""
        r = None
        for item in led:
            v = item if isinstance(item, (int, float)) else self.mul(item[1], item[0])
            r = v if r is None else self.add(r, v)
        return r

    def vind(self, px, py, t, skala):
        """Samme formel som vind_xy, som noder. Returnerer (wx, wy)."""
        g = self.add(self.mul(self.sin(self.lin((0.37, t), (0.21, px), (0.13, py))), 0.5), 0.5)
        a, b = self.mul(px, skala), self.mul(py, skala)
        ox = self.add(self.mul(self.sin(self.lin((1.7, t), (2.1, a), (1.3, b))), 0.6),
                      self.mul(self.sin(self.lin((2.9, t), (3.7, b), (-1.1, a), 1.0)), 0.35),
                      self.mul(self.sin(self.lin((7.3, t), (9.0, a), (5.0, b))), 0.15))
        oy = self.add(self.mul(self.sin(self.lin((1.3, t), (1.7, b), (-2.3, a), 2.0)), 0.6),
                      self.mul(self.sin(self.lin((3.3, t), (2.9, a), (3.1, b), 0.5)), 0.35),
                      self.mul(self.sin(self.lin((6.1, t), (8.0, b), (-7.0, a))), 0.15))
        k = self.add(self.mul(g, 0.55), 0.45)
        wx = self.add(self.mul(g, VIND_RETNING[0] * 0.7), self.mul(k, ox))
        wy = self.add(self.mul(g, VIND_RETNING[1] * 0.7), self.mul(k, oy))
        return wx, wy


def vind_gruppe():
    """Geometry Nodes-gruppe 'Vind': forskyder punkter vandret, mere jo højere de sidder over Bund."""
    if "Vind" in bpy.data.node_groups:
        return bpy.data.node_groups["Vind"]
    ng = bpy.data.node_groups.new("Vind", "GeometryNodeTree")
    I = ng.interface
    I.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for navn, v in (("Amplitude", 0.05), ("Hoejde", 1.0), ("Bund", 0.0), ("Skala", 1.0), ("Tempo", 1.0), ("Flagren", 0.0)):
        s = I.new_socket(navn, in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value = v
    I.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    U = _Udtryk(ng)
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(N.new("GeometryNodeInputPosition").outputs["Position"], sep.inputs["Vector"])
    tid = N.new("GeometryNodeInputSceneTime")
    t = U.mul(tid.outputs["Seconds"], gi.outputs["Tempo"])
    h = U._op("DIVIDE", U._op("SUBTRACT", sep.outputs["Z"], gi.outputs["Bund"]), gi.outputs["Hoejde"])
    h = U._op("MAXIMUM", U._op("MINIMUM", h, 1.0), 0.0)
    f = U.mul(U._op("POWER", h, 1.7), gi.outputs["Amplitude"])
    wx, wy = U.vind(sep.outputs["X"], sep.outputs["Y"], t, gi.outputs["Skala"])
    # bladenes sitren (samme formel som flagren_xy)
    sek, px, py = tid.outputs["Seconds"], sep.outputs["X"], sep.outputs["Y"]
    fx = U.add(U.sin(U.lin((12.7, sek), (41.0, px), (23.0, py))), U.mul(U.sin(U.lin((17.3, sek), (29.0, py), (-37.0, px))), 0.6))
    fy = U.add(U.sin(U.lin((14.1, sek), (31.0, py), (-27.0, px), 1.3)), U.mul(U.sin(U.lin((19.1, sek), (43.0, px), (21.0, py))), 0.6))
    fl = U.mul(h, gi.outputs["Flagren"])
    kom = N.new("ShaderNodeCombineXYZ")
    L.new(U.add(U.mul(wx, f), U.mul(fx, fl)), kom.inputs["X"])
    L.new(U.add(U.mul(wy, f), U.mul(fy, fl)), kom.inputs["Y"])
    sp = N.new("GeometryNodeSetPosition")
    L.new(gi.outputs["Geometry"], sp.inputs["Geometry"])
    L.new(kom.outputs["Vector"], sp.inputs["Offset"])
    L.new(sp.outputs["Geometry"], go.inputs["Geometry"])
    return ng


def saet_vind(ob, par):
    mod = ob.modifiers.new("Vind", "NODES")
    mod.node_group = vind_gruppe()
    navne = [s for s in mod.node_group.interface.items_tree if s.item_type == "SOCKET" and s.in_out == "INPUT"
             and s.socket_type == "NodeSocketFloat"]
    for s, v in zip(navne, par):
        mod[s.identifier] = float(v)
    return mod


def graes_vind(styrke=0.13, tempo=2.0):
    """Græsplænen: hvert græsfelt vipper lidt med vinden (bølger, der løber hen over plænen)."""
    ng = bpy.data.node_groups.get("Graesplaene")
    if not ng or any(n.bl_idname == "GeometryNodeRotateInstances" for n in ng.nodes):
        return
    N, L = ng.nodes, ng.links
    iop = next(n for n in N if n.bl_idname == "GeometryNodeInstanceOnPoints")
    link = next(lk for lk in ng.links if lk.from_node == iop)
    maal = link.to_socket
    U = _Udtryk(ng)
    pos = N.new("GeometryNodeInputPosition")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(pos.outputs["Position"], sep.inputs["Vector"])
    t = N.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    wx, wy = U.vind(sep.outputs["X"], sep.outputs["Y"], U.mul(t, tempo), 0.9)
    rot = N.new("ShaderNodeCombineXYZ")
    L.new(U.mul(wy, -styrke), rot.inputs["X"])         # vip om x: toppen går mod -y
    L.new(U.mul(wx, styrke), rot.inputs["Y"])          # vip om y: toppen går mod +x
    ri = N.new("GeometryNodeRotateInstances")
    ri.inputs["Local Space"].default_value = False
    L.new(iop.outputs["Instances"], ri.inputs["Instances"])
    L.new(rot.outputs["Vector"], ri.inputs["Rotation"])
    L.new(pos.outputs["Position"], ri.inputs["Pivot Point"])   # drej om græsfeltets fod
    L.new(ri.outputs["Instances"], maal)


# hvilke planter der svajer, og hvor meget: (amplitude i toppen, tempo, rumlig skala)
INDE = {"Grow_Core_planter", "Sanctuary_indretning"}
UDE_I_HUS = ("facadebed", "terrasse_")
IKKE = ("bordbuket", "vase_buket", "stue_")


def plante_par(ob, gruppe_bb):
    """(amplitude, højde, bund, skala, tempo, flagren) for en plante ud fra materiale og navn, eller None."""
    m = ob.material_slots[0].material.name if ob.material_slots and ob.material_slots[0].material else ""
    navn = ob.name
    z0, z1 = gruppe_bb
    # (amplitude i toppen, højde, bund, skala, tempo, flagren)
    if m == "Birkeblad":
        return (0.04 * z1, z1, 0.0, 0.35, 0.9, 0.025)
    if m == "Loev":
        return (0.03 * z1, z1, 0.0, 0.4, 0.9, 0.02)
    if m == "Busk":
        if navn.startswith("haek"):
            return (0.03, max(0.5, z1), min(z0, 0.0), 1.0, 1.4, 0.01)
        return (0.07, max(0.5, z1), min(z0, 0.0), 1.3, 1.6, 0.015)
    if navn.startswith(("bed_", "facadebed_")) and not navn.startswith("bed_urter"):
        return (0.12, 1.0, 0.0, 1.6, 2.4, 0.0)
    if m == "Prydgraes":
        return (0.30, z1 - z0, z0, 2.0, 2.2, 0.0)
    if m in ("Lavendel", "Lavendel_blad"):
        return (0.07, z1 - z0, z0, 3.0, 2.8, 0.0)
    if m in ("Blad_frodig", "Blad_moerk", "Blomster", "Roser"):
        return (0.05, max(0.2, z1 - z0), z0, 2.0, 2.0, 0.008)
    return None


def plante_vind():
    grupper = {}
    for ob in bpy.data.objects:
        if ob.type != "MESH" or not ob.material_slots or not ob.material_slots[0].material:
            continue
        if any(c.name in INDE for c in ob.users_collection) or ob.name.startswith(IKKE):
            continue
        if any(c.name == "Hus" for c in ob.users_collection) and not ob.name.startswith(UDE_I_HUS):
            continue
        if ob.material_slots[0].material.name not in ("Birkeblad", "Loev", "Busk", "Prydgraes", "Lavendel", "Lavendel_blad",
                                                       "Blad_frodig", "Blad_moerk", "Blomster", "Roser"):
            continue
        noegle = ob.name.rsplit("_", 1)[0] if ob.name.endswith(("_blade", "_staengler", "_blomster", "_st", "_tue", "_aks")) else ob.name
        grupper.setdefault(noegle, []).append(ob)
    par_ud = {}
    for noegle, obs in grupper.items():
        zs = [Vector(c).z for ob in obs for c in ob.bound_box]
        bb = (min(zs), max(zs))
        for ob in obs:
            par = plante_par(ob, bb)
            if par:
                saet_vind(ob, par)
                par_ud[ob.name] = par
    return par_ud


# --- Hjælpere til animation ----------------------------------------------------------------------
def kurver(ob, sti, n):
    if not ob.animation_data:
        ob.animation_data_create()
    if not ob.animation_data.action:
        ob.animation_data.action = bpy.data.actions.new(ob.name + "_liv")
    return [ob.animation_data.action.fcurve_ensure_for_datablock(ob, sti, index=i) for i in range(n)]


def skriv(ob, sti, frames, vaerdier):
    """Nøglebilleder i ét hug (lineære), vaerdier: (antal, n)."""
    vaerdier = np.asarray(vaerdier, dtype=float)
    if vaerdier.ndim == 1:
        vaerdier = vaerdier[:, None]
    for i, fc in enumerate(kurver(ob, sti, vaerdier.shape[1])):
        fc.keyframe_points.add(len(frames))
        co = np.empty(2 * len(frames))
        co[0::2], co[1::2] = frames, vaerdier[:, i]
        fc.keyframe_points.foreach_set("co", co)
        fc.keyframe_points.foreach_set("interpolation", [1] * len(frames))    # LINEAR
        fc.update()


def mesh_fra_bm(navn, bm, mat):
    me = bpy.data.meshes.new(navn)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    return me


def ellipsoide(bm, c, r, seg=10, ringe=7):
    ud = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ringe, radius=1.0)
    for v in ud["verts"]:
        v.co = Vector((c[0] + v.co.x * r[0], c[1] + v.co.y * r[1], c[2] + v.co.z * r[2]))


# --- Materialer --------------------------------------------------------------------------------
def mat_vinge():
    m = bpy.data.materials.get("Sommerfuglevinge")
    if m:
        return m
    m = bpy.data.materials.new("Sommerfuglevinge")
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = N["Principled BSDF"]
    at = N.new("ShaderNodeAttribute")
    at.attribute_name = "farve"
    L.new(at.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    tl = N.new("ShaderNodeBsdfTranslucent")
    L.new(at.outputs["Color"], tl.inputs["Color"])
    mix = N.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = 0.3
    L.new(bsdf.outputs["BSDF"], mix.inputs[1])
    L.new(tl.outputs["BSDF"], mix.inputs[2])
    L.new(mix.outputs["Shader"], N["Material Output"].inputs["Surface"])
    return m


def mat_simpel(navn, farve, ruhed=0.6, sheen=0.0, alpha=1.0):
    m = bpy.data.materials.get(navn)
    if m:
        return m
    m = bpy.data.materials.new(navn)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*farve, 1)
    b.inputs["Roughness"].default_value = ruhed
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Roughness"].default_value = 0.5
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    return m


def mat_humle():
    """Humlebi: striber langs kroppen (lokal x): hvid hale, sort, gul, sort, gul krave, sort hoved. Lodden glans."""
    m = bpy.data.materials.get("Humlebi")
    if m:
        return m
    m = bpy.data.materials.new("Humlebi")
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]
    tk = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tk.outputs["Object"], sep.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.0095
    mr.inputs["From Max"].default_value = 0.0095
    L.new(sep.outputs["X"], mr.inputs["Value"])
    cr = N.new("ShaderNodeValToRGB")
    e = cr.color_ramp
    e.interpolation = "EASE"
    sort, gul, hvid = (0.012, 0.010, 0.009, 1), (0.85, 0.62, 0.08, 1), (0.85, 0.83, 0.78, 1)
    stop = [(0.0, hvid), (0.17, hvid), (0.21, sort), (0.40, sort), (0.44, gul), (0.53, gul), (0.57, sort),
            (0.66, sort), (0.70, gul), (0.79, gul), (0.83, sort), (1.0, sort)]
    e.elements[0].position, e.elements[0].color = stop[0]
    e.elements[1].position, e.elements[1].color = stop[-1]
    for p, c in stop[1:-1]:
        el = e.elements.new(p)
        el.color = c
    L.new(mr.outputs["Result"], cr.inputs["Fac"])
    L.new(cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.85
    b.inputs["Sheen Weight"].default_value = 1.0
    b.inputs["Sheen Roughness"].default_value = 0.45
    return m


# --- Sommerfugle -----------------------------------------------------------------------------------
# vingeform (venstre vinge, krop langs x, vingen ud ad +y), i halve vingefang
FORVINGE = [(0.06, 0.02), (0.22, 0.30), (0.34, 0.62), (0.36, 0.86), (0.26, 1.0), (0.10, 0.97), (-0.02, 0.78),
            (-0.08, 0.50), (-0.06, 0.20)]
BAGVINGE = [(-0.04, 0.05), (-0.06, 0.40), (-0.16, 0.66), (-0.34, 0.70), (-0.52, 0.56), (-0.58, 0.34),
            (-0.48, 0.12), (-0.24, 0.02)]
ARTER = {
    # navn: (vingefang m, inderst, midt, kant, spidsfarve på forvingen, vingeslag/s, sidder med åbne vinger)
    "kaalsommerfugl": (0.058, (0.45, 0.45, 0.42), (0.92, 0.92, 0.86), (0.90, 0.90, 0.84), (0.05, 0.05, 0.05), 7.0, False),
    "takvinge": (0.050, (0.10, 0.05, 0.02), (0.88, 0.36, 0.05), (0.04, 0.03, 0.03), (0.92, 0.88, 0.70), 6.0, True),
    "citronsommerfugl": (0.055, (0.80, 0.78, 0.25), (0.95, 0.90, 0.30), (0.92, 0.86, 0.28), (0.92, 0.86, 0.28), 6.5, False),
}


def vinge_mesh(navn, art, side):
    span, inderst, midt, kant, spids, _, _ = ARTER[art]
    r = span / 2
    bm = bmesh.new()
    farve = bm.loops.layers.color.new("farve")
    for form, er_for in ((FORVINGE, True), (BAGVINGE, False)):
        cx = sum(p[0] for p in form) / len(form) * 0.5
        cy = sum(p[1] for p in form) / len(form) * 0.5
        c = bm.verts.new((cx * r, side * cy * r, 0))
        ring1, ring2 = [], []
        for (x, y) in form:
            ring1.append(bm.verts.new(((cx + (x - cx) * 0.62) * r, side * (cy + (y - cy) * 0.62) * r, 0)))
            ring2.append(bm.verts.new((x * r, side * y * r, 0)))
        n = len(form)
        for k in range(n):
            k2 = (k + 1) % n
            for vs, farver in (((c, ring1[k], ring1[k2]), (inderst, midt, midt)),
                               ((ring1[k], ring2[k], ring2[k2], ring1[k2]), None)):
                vv = vs if side > 0 else tuple(reversed(vs))
                try:
                    f = bm.faces.new(vv)
                except ValueError:
                    continue
                for lp in f.loops:
                    v = lp.vert
                    if v is c:
                        col = inderst
                    elif v in ring1:
                        col = midt
                    else:
                        x, y = form[ring2.index(v)]
                        col = spids if (er_for and y > 0.8) else kant
                    lp[farve] = (*col, 1.0)
    return mesh_fra_bm(navn, bm, mat_vinge())


def ny_sommerfugl(navn, art, coll):
    rod = bpy.data.objects.new(navn, None)
    rod.empty_display_size = 0.03
    coll.objects.link(rod)
    span = ARTER[art][0]
    bm = bmesh.new()
    ellipsoide(bm, (0, 0, 0), (span * 0.22, span * 0.035, span * 0.035))
    ellipsoide(bm, (span * 0.2, 0, 0.001), (span * 0.045, span * 0.04, span * 0.04))
    krop = bpy.data.objects.new(navn + "_krop", mesh_fra_bm(navn + "_krop", bm, mat_simpel("Insektkrop", (0.03, 0.025, 0.02), 0.7, 0.6)))
    krop.parent = rod
    coll.objects.link(krop)
    vinger = []
    for side in (1, -1):
        v = bpy.data.objects.new(f"{navn}_vinge{'V' if side > 0 else 'H'}",
                                 vinge_mesh(f"{art}_vinge_{'v' if side > 0 else 'h'}", art, side))
        v.parent = rod
        v.rotation_mode = "XYZ"
        coll.objects.link(v)
        vinger.append(v)
    return rod, vinger


# --- Humlebier -----------------------------------------------------------------------------------
def ny_humlebi(navn, coll):
    rod = bpy.data.objects.new(navn, None)
    rod.empty_display_size = 0.02
    coll.objects.link(rod)
    me = bpy.data.meshes.get("humlebi_krop")
    if not me:
        bm = bmesh.new()
        ellipsoide(bm, (-0.0040, 0, 0), (0.0062, 0.0047, 0.0044))     # bagkrop
        ellipsoide(bm, (0.0022, 0, 0.0004), (0.0040, 0.0042, 0.0040))   # bryst
        ellipsoide(bm, (0.0068, 0, -0.0004), (0.0024, 0.0027, 0.0025))  # hoved
        me = mesh_fra_bm("humlebi_krop", bm, mat_humle())
    krop = bpy.data.objects.new(navn + "_krop", me)
    krop.parent = rod
    coll.objects.link(krop)
    vm = bpy.data.meshes.get("humlebi_vinger")
    if not vm:
        # vingerne slår ca. 200 gange i sekundet: kun et svagt, gennemsigtigt slør på hver side
        bm = bmesh.new()
        for side in (1, -1):
            c = bm.verts.new((0.0005, side * 0.0035, 0.0045))
            ring = []
            for k in range(14):
                a = 2 * math.pi * k / 14
                ring.append(bm.verts.new((0.0005 + 0.0045 * math.cos(a) - 0.002, side * (0.0035 + 0.0075 * (0.5 + 0.5 * math.sin(a))),
                                          0.0045 + 0.0012 * math.sin(a))))
            for k in range(14):
                bm.faces.new((c, ring[k], ring[(k + 1) % 14]) if side > 0 else (c, ring[(k + 1) % 14], ring[k]))
        vm = mesh_fra_bm("humlebi_vinger", bm, mat_simpel("Insektvinge", (0.85, 0.86, 0.88), 0.25, 0, 0.18))
    vinger = bpy.data.objects.new(navn + "_vinger", vm)
    vinger.parent = rod
    coll.objects.link(vinger)
    return rod


# --- Blomster at lande på ---------------------------------------------------------------------------
def blomsterhoveder(obnavn, kronblade=22):
    """Midtpunkter (verden) af blomsterhovederne i et staudebed fra blomsterbed() (kronblade x 3 hjørner pr. hoved)."""
    ob = bpy.data.objects.get(obnavn)
    if not ob:
        return np.zeros((0, 3))
    n = len(ob.data.vertices)
    co = np.empty(n * 3)
    ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    pr = kronblade * 3
    k = n // pr
    hoved = co[: k * pr].reshape(k, pr, 3)
    c = hoved.mean(axis=1)
    c[:, 2] = hoved[:, :, 2].max(axis=1) + 0.004
    M = np.array(ob.matrix_world)
    return (np.c_[c, np.ones(len(c))] @ M.T)[:, :3]


# --- Flyvning ------------------------------------------------------------------------------------------
def _glat_vinkel(gl, ny, k):
    d = (ny - gl + math.pi) % (2 * math.pi) - math.pi
    return gl + d * k


def simuler_sommerfugl(rng, hoveder, omr, t0, t1, art, vind_par, dt=1 / 50):
    """Returnerer tider, positioner, (pitch, yaw) og vingevinkel for én sommerfugl."""
    _, _, _, _, _, slag, aabne = ARTER[art]
    fase = rng.random() * 6.28
    x0, y0, x1, y1 = omr
    i = rng.integers(len(hoveder))
    p = hoveder[i].copy()
    v = np.zeros(3)
    tilstand, timer, maal, maal_blomst = "sid", rng.uniform(0.3, 3.0), None, i
    yaw, sid_yaw = rng.uniform(0, 6.28), rng.uniform(0, 6.28)
    vinge = 0.2
    T, P, R, V = [], [], [], []
    w = rng.uniform(0.6, 1.6, 6)
    wf = rng.uniform(0, 6.28, 6)
    t = t0
    flyvetid = 0.0

    def nyt_maal():
        if rng.random() < 0.72:
            d = np.linalg.norm(hoveder[:, :2] - p[:2], axis=1)
            kand = np.where((d > 0.35) & (d < 2.8))[0]
            if len(kand):
                j = kand[rng.integers(len(kand))]
                return hoveder[j].copy(), j
        return np.array([rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(0.6, 1.9)]), None

    while t <= t1 + 1e-9:
        if tilstand == "sid":
            timer -= dt
            vp = hoveder[maal_blomst] + np.array(vind_forskydning(hoveder[maal_blomst], t, vind_par))
            p = vp
            yaw = _glat_vinkel(yaw, sid_yaw, 0.1)
            pitch = 0.0
            if aabne:
                maal_v = math.radians(8 + 10 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.25 * t + fase)))
            else:
                maal_v = math.radians(80 + 8 * math.sin(2 * math.pi * 0.3 * t + fase))
            vinge += (maal_v - vinge) * 0.12
            if timer <= 0:
                tilstand, flyvetid = "flyv", 0.0
                maal, maal_blomst = nyt_maal()
                v = np.array([0.0, 0.0, 0.55])
        else:
            flyvetid += dt
            d = maal - p
            afst = np.linalg.norm(d)
            fart = 0.95 * min(1.0, afst / 0.4) + 0.12
            vandre = np.array([math.sin(w[0] * 3 * t + wf[0]) + 0.6 * math.sin(w[1] * 5 * t + wf[1]),
                               math.sin(w[2] * 3 * t + wf[2]) + 0.6 * math.sin(w[3] * 5 * t + wf[3]),
                               0.7 * math.sin(w[4] * 4 * t + wf[4]) + 0.4 * math.sin(w[5] * 7 * t + wf[5])]) * 0.75
            v_oensket = d / max(afst, 1e-6) * fart + vandre * min(1.0, afst / 0.5)
            v += (v_oensket - v) * min(1.0, dt * 5.0)
            p = p + v * dt
            p[2] = max(p[2], 0.18)
            if np.linalg.norm(v[:2]) > 0.05:
                yaw = _glat_vinkel(yaw, math.atan2(v[1], v[0]), 0.15)
            pitch = math.radians(12) + 0.5 * math.atan2(v[2], np.linalg.norm(v[:2]) + 0.2)
            vinge = math.radians(25) + math.radians(55) * math.sin(2 * math.pi * slag * t + fase)
            if afst < 0.035 or flyvetid > 7.0:
                if maal_blomst is not None and afst < 0.035:
                    tilstand, timer = "sid", rng.uniform(1.2, 4.5)
                    sid_yaw = rng.uniform(0, 6.28)
                else:
                    maal, maal_blomst = nyt_maal()
                    flyvetid = 0.0
        bob = 0.012 * math.sin(2 * math.pi * slag * t + fase - 1.2) if tilstand == "flyv" else 0.0
        T.append(t)
        P.append((p[0], p[1], p[2] + bob))
        R.append((0.0, -pitch, yaw))
        V.append(vinge)
        t += dt
    return np.array(T), np.array(P), np.array(R), np.array(V)


def simuler_humlebi(rng, hoveder, t0, t1, vind_par, dt=1 / 50):
    i = rng.integers(len(hoveder))
    T, P, R = [], [], []
    t = t0
    tilstand, timer = "saml", rng.uniform(0.2, 2.0)
    blomst = i
    yaw = rng.uniform(0, 6.28)
    fase = rng.uniform(0, 6.28, 4)
    rute = None
    while t <= t1 + 1e-9:
        if tilstand == "saml":
            timer -= dt
            h = hoveder[blomst]
            p = h + np.array(vind_forskydning(h, t, vind_par)) + np.array(
                [0.003 * math.sin(9 * t + fase[0]), 0.003 * math.sin(11 * t + fase[1]), 0.010 + 0.002 * math.sin(13 * t + fase[2])])
            pitch = math.radians(-28) + 0.08 * math.sin(5 * t + fase[3])
            rul = 0.0
            if timer <= 0:
                d = np.linalg.norm(hoveder[:, :2] - h[:2], axis=1)
                naer = np.where((d > 0.12) & (d < (0.9 if rng.random() < 0.85 else 2.5)))[0]
                ny = naer[rng.integers(len(naer))] if len(naer) else rng.integers(len(hoveder))
                q0, q1 = p.copy(), hoveder[ny] + np.array(vind_forskydning(hoveder[ny], t, vind_par)) + np.array([0, 0, 0.010])
                afst = np.linalg.norm(q1 - q0)
                side = np.cross(q1 - q0, [0, 0, 1])
                side = side / (np.linalg.norm(side) + 1e-9)
                ktrl = (q0 + q1) / 2 + np.array([0, 0, rng.uniform(0.06, 0.18) + 0.1 * afst]) + side * rng.normal() * 0.12
                rute = (q0, ktrl, q1, t, afst / rng.uniform(0.7, 1.3) + 0.15)
                blomst = ny
                tilstand = "flyv"
        else:
            q0, k, q1, ts, varighed = rute
            u = min(1.0, (t - ts) / varighed)
            s = u * u * (3 - 2 * u)
            p = (1 - s) ** 2 * q0 + 2 * (1 - s) * s * k + s * s * q1
            ds = 2 * (1 - s) * (k - q0) + 2 * s * (q1 - k)
            p = p + np.array([0.004 * math.sin(23 * t + fase[0]), 0.004 * math.sin(19 * t + fase[1]), 0.003 * math.sin(29 * t + fase[2])])
            yaw = _glat_vinkel(yaw, math.atan2(ds[1], ds[0]), 0.25)
            pitch = math.radians(8)
            rul = 0.18 * math.sin(7 * t + fase[3])
            if u >= 1.0:
                tilstand, timer = "saml", rng.uniform(0.7, 2.4)
        T.append(t)
        P.append(p)
        R.append((rul, -pitch, yaw))
        t += dt
    return np.array(T), np.array(P), np.array(R)


# --- Samlet ---------------------------------------------------------------------------------------
def tilfoej_insekter(sc, bede, omr, t0, t1, n_sommerfugle=5, n_bier=8, frø=7, vind_par=(0.12, 1.0, 0.0, 1.6, 2.4, 0.0),
                     bi_omraade=None):
    """Sommerfugle over bedene i 'bede' (navne på *_blomster-objekter), humlebier på blomsterne."""
    rng = np.random.default_rng(frø)
    hoveder = np.concatenate([blomsterhoveder(b) for b in bede])
    if not len(hoveder):
        print("Ingen blomster fundet til insekterne")
        return
    coll = bpy.data.collections.get("Liv") or bpy.data.collections.new("Liv")
    if coll.name not in sc.collection.children:
        sc.collection.children.link(coll)
    arter = ["kaalsommerfugl", "takvinge", "kaalsommerfugl", "citronsommerfugl", "takvinge", "kaalsommerfugl"]
    for k in range(n_sommerfugle):
        art = arter[k % len(arter)]
        rod, vinger = ny_sommerfugl(f"sommerfugl{k}", art, coll)
        T, P, R, V = simuler_sommerfugl(rng, hoveder, omr, t0, t1, art, vind_par)
        f = 1 + T * FPS
        skriv(rod, "location", f, P)
        skriv(rod, "rotation_euler", f, np.unwrap(R, axis=0))
        skriv(vinger[0], "rotation_euler", f, np.c_[V, np.zeros_like(V), np.zeros_like(V)])
        skriv(vinger[1], "rotation_euler", f, np.c_[-V, np.zeros_like(V), np.zeros_like(V)])
    bi_hoveder = hoveder
    if bi_omraade:
        x0, y0, x1, y1 = bi_omraade
        bi_hoveder = hoveder[(hoveder[:, 0] > x0) & (hoveder[:, 0] < x1) & (hoveder[:, 1] > y0) & (hoveder[:, 1] < y1)]
    for k in range(n_bier):
        rod = ny_humlebi(f"humlebi{k}", coll)
        T, P, R = simuler_humlebi(rng, bi_hoveder, t0, t1, vind_par)
        f = 1 + T * FPS
        skriv(rod, "location", f, P)
        skriv(rod, "rotation_euler", f, np.unwrap(R, axis=0))
    print(f"Liv: {n_sommerfugle} sommerfugle og {n_bier} humlebier over {len(hoveder)} blomster, {t0:.0f}-{t1:.0f} s")


def tilfoej_liv(sc, t0=None, t1=None):
    """Vind på hele haven og insekter ved staudebedet mod øst (Grid 65-filmen)."""
    par = plante_vind()
    graes_vind()
    print(f"Vind på {len(par)} planteobjekter og græsplænen")
    fps = sc.render.fps / sc.render.fps_base
    t0 = (sc.frame_start - 1) / fps if t0 is None else t0
    t1 = (sc.frame_end - 1) / fps if t1 is None else t1
    vind_bed = par.get("bed_oest_blomster", (0.12, 1.0, 0.0, 1.6, 2.4, 0.0))
    tilfoej_insekter(sc, ["bed_oest_blomster"], (11.0, 1.5, 15.0, 10.0), t0, t1, n_sommerfugle=5, n_bier=9,
                     vind_par=vind_bed, bi_omraade=(11.0, 3.0, 13.0, 8.5))
