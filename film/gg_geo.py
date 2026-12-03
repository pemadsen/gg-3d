"""Procedural geometri: kasser, cylindre, blade, buske, træer og græs."""
import math

import bpy
import numpy as np

# --- Procedural geometri: kasser, cylindre, blade -------------------------------------
def mesh_obj(navn, P, F, coll, mat=None, glat=False, attrs=None):
    me = bpy.data.meshes.new(navn)
    me.from_pydata([tuple(p) for p in P], [], [tuple(f) for f in F])
    if glat:
        me.shade_smooth()
    if mat:
        me.materials.append(mat)
    if attrs:
        for an, vals in attrs.items():
            a = me.attributes.new(an, "FLOAT", "POINT")
            a.data.foreach_set("value", np.asarray(vals, dtype=np.float32))
    ob = bpy.data.objects.new(navn, me)
    coll.objects.link(ob)
    return ob


def _link(ob, coll, parent=None):
    coll.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


_KASSE = {}


def _kasse_mesh(w, d, h, rad):
    """Kassegeometri med afrundede kanter (bevel bagt ind), z = 0 i bunden. Genbruges ved ens mål."""
    k = (round(w, 4), round(d, 4), round(h, 4), round(rad, 4))
    if k in _KASSE:
        return _KASSE[k]
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= w
        v.co.y *= d
        v.co.z = (v.co.z + 0.5) * h
    r = min(rad, w / 2.05, d / 2.05, h / 2.05)
    if r > 0.0005:
        bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=r, segments=3, profile=0.5, affect="EDGES",
                        harden_normals=False)
    me = bpy.data.meshes.new("kasse")
    bm.to_mesh(me)
    bm.free()
    if r > 0.0005:
        # glat skygge på afrundinger, skarpe store flader
        for p in me.polygons:
            p.use_smooth = p.area < (min(w * d, w * h, d * h) * 0.5)
    _KASSE[k] = me
    return me


def kasse(navn, w, d, h, mat, x, y, z, coll, rad=0.02, parent=None, rotz=0.0, rot=None):
    """Afrundet kasse (mål i meter, z = underkant), materialet sættes på objektet."""
    me = _kasse_mesh(w, d, h, rad)
    ob = bpy.data.objects.new(navn, me)
    if not me.materials:
        me.materials.append(None)
    ob.material_slots[0].link = "OBJECT"
    ob.material_slots[0].material = mat
    ob.location = (x, y, z)
    ob.rotation_euler.z = rotz
    if rot is not None:
        ob.rotation_euler = rot
    return _link(ob, coll, parent)


def cylinder(navn, rt, rb, h, mat, x, y, z, coll, seg=32, parent=None, rot=None, lukket=True):
    """Kegle/cylinder, z = bund."""
    P, F = [], []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        P.append((rb * math.cos(a), rb * math.sin(a), 0.0))
        P.append((rt * math.cos(a), rt * math.sin(a), h))
    for k in range(seg):
        k2 = (k + 1) % seg
        F.append((2 * k, 2 * k2, 2 * k2 + 1, 2 * k + 1))
    if lukket:
        F.append(tuple(2 * k for k in reversed(range(seg))))
        F.append(tuple(2 * k + 1 for k in range(seg)))
    me = bpy.data.meshes.new(navn)
    me.from_pydata(P, [], F)
    for p in me.polygons:
        p.use_smooth = len(p.vertices) == 4
    me.materials.append(mat)
    ob = bpy.data.objects.new(navn, me)
    ob.location = (x, y, z)
    if rot is not None:
        ob.rotation_euler = rot
    return _link(ob, coll, parent)


def kugle(navn, r, mat, x, y, z, coll, sz=1.0, parent=None, sub=2):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    me = bpy.data.meshes.new(navn)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(navn, me)
    ob.location = (x, y, z)
    ob.scale.z = sz
    return _link(ob, coll, parent)


def punktlys(navn, x, y, z, coll, energi=25.0, farve=(1.0, 0.72, 0.42), radius=0.05, parent=None):
    ld = bpy.data.lights.new(navn, "POINT")
    ld.energy = energi
    ld.color = farve
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(navn, ld)
    ob.location = (x, y, z)
    return _link(ob, coll, parent)


def blad_geo(n, centre, radier, laengde, rng, ellipsoide=True, op_bias=0.0, retning_ud=0.6):
    """
    Spreder n blade i ellipsoider (centre/radier) og returnerer vertices og faces for et samlet mesh.
    Hvert blad er en lille spids ellipse (6 hjørner), let bøjet.
    """
    nc = len(centre)
    vaelg = rng.integers(0, nc, n)
    c = np.asarray(centre)[vaelg]
    r = np.asarray(radier)[vaelg]
    u = rng.normal(size=(n, 3))
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    s = rng.random(n) ** (1 / 3) if not ellipsoide else 0.55 + 0.45 * rng.random(n) ** 0.5
    pos = c + u * r * s[:, None]
    # bladets plan: normal peger delvis ud fra kronen og op mod lyset
    nrm = u * retning_ud + rng.normal(size=(n, 3)) * 0.6 + np.array([0, 0, op_bias])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    tilf = rng.normal(size=(n, 3))
    t1 = np.cross(nrm, tilf)
    t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
    t2 = np.cross(nrm, t1)
    L = laengde * (0.7 + 0.6 * rng.random(n))
    W = L * 0.42
    # 6 hjørner: stilk, to sider, spids (med lidt bøjning ud af planet)
    form = np.array([[0.0, 0.0, 0.0], [0.3, 0.5, 0.05], [0.7, 0.45, 0.12], [1.0, 0.0, 0.2], [0.7, -0.45, 0.12], [0.3, -0.5, 0.05]])
    V = (pos[:, None, :] + t1[:, None, :] * (form[None, :, 0:1] * L[:, None, None])
         + t2[:, None, :] * (form[None, :, 1:2] * W[:, None, None])
         + nrm[:, None, :] * (form[None, :, 2:3] * L[:, None, None] * 0.3))
    base = np.arange(n)[:, None] * 6
    tri = np.array([[0, 1, 5], [1, 2, 4], [1, 4, 5], [2, 3, 4]])
    Fc = (base[:, None, :] + tri[None, :, :]).reshape(-1, 3)
    var = np.repeat(rng.random(n), 6)
    return V.reshape(-1, 3), Fc, var


def busk(navn, x, y, z, s, coll, mat, rng, blade=2500, laengde=0.045):
    centre, radier = [], []
    for _ in range(7):
        centre.append((x + (rng.random() - 0.5) * s * 1.2, y + (rng.random() - 0.5) * s * 1.2, z + s * 0.45 + rng.random() * s * 0.6))
        rr = s * (0.35 + 0.3 * rng.random())
        radier.append((rr, rr, rr * 0.85))
    V, Fc, var = blad_geo(blade, centre, radier, laengde, rng, op_bias=0.4)
    return mesh_obj(navn, V, Fc, coll, mat, attrs={"bladvar": var})


def gren_mesh(punkter, radier, seg=7):
    """Rør langs en polylinje med varierende radius."""
    P, F = [], []
    pts = np.asarray(punkter)
    for k, (p, r) in enumerate(zip(pts, radier)):
        t = pts[min(k + 1, len(pts) - 1)] - pts[max(k - 1, 0)]
        t /= np.linalg.norm(t) + 1e-9
        a = np.cross(t, [0.3, 0.1, 0.95])
        a /= np.linalg.norm(a)
        b = np.cross(t, a)
        for s in range(seg):
            ang = 2 * math.pi * s / seg
            P.append(p + r * (math.cos(ang) * a + math.sin(ang) * b))
    for k in range(len(pts) - 1):
        for s in range(seg):
            a0, a1 = k * seg + s, k * seg + (s + 1) % seg
            F.append((a0, a1, a1 + seg, a0 + seg))
    return P, F


def birk(navn, x, y, h, coll, M, rng, blade=70000, laengde=0.09):
    """Birk: hvid stamme med grene der hænger let, og et let, åbent løv af små blade."""
    P, F = [], []
    off = 0
    # stamme med let svaj
    n = 14
    stamme = [(x + 0.15 * math.sin(k * 0.6) * k / n, y + 0.1 * math.cos(k * 0.4) * k / n, h * 0.92 * k / (n - 1)) for k in range(n)]
    rad = [0.16 * (1 - 0.85 * k / (n - 1)) + 0.02 for k in range(n)]
    p, f = gren_mesh(stamme, rad, 10)
    P += p
    F += [tuple(i + off for i in q) for q in f]
    off = len(P)
    centre, radier = [], []
    for g in range(16):
        zf = 0.32 + 0.6 * g / 16
        bas = np.array(stamme[int(zf * (n - 1))])
        a = rng.random() * 2 * math.pi
        glaengde = (2.6 - 1.8 * (zf - 0.32)) * (0.8 + 0.4 * rng.random())
        pts = [bas]
        for k in range(1, 6):
            t = k / 5
            pts.append(bas + np.array([math.cos(a) * glaengde * t, math.sin(a) * glaengde * t, glaengde * (0.55 * t - 0.45 * t * t)]))
        r0 = 0.05 * (1.1 - zf)
        p, f = gren_mesh(pts, [r0 * (1 - 0.8 * k / 5) + 0.006 for k in range(6)], 6)
        P += p
        F += [tuple(i + off for i in q) for q in f]
        off = len(P)
        for k in (2, 3, 4, 5):
            centre.append(tuple(pts[k] + np.array([0, 0, -0.15])))
            rr = 0.5 + 0.35 * rng.random()
            radier.append((rr, rr, rr * 0.75))
    # top
    for k in range(5):
        centre.append((stamme[-1][0] + (rng.random() - 0.5) * 1.2, stamme[-1][1] + (rng.random() - 0.5) * 1.2, h * (0.85 + 0.12 * rng.random())))
        radier.append((0.8, 0.8, 0.7))
    st = mesh_obj(navn + "_stamme", P, F, coll, M["bark"], glat=True)
    V, Fc, var = blad_geo(blade, centre, radier, laengde, rng, op_bias=0.2)
    lv = mesh_obj(navn + "_loev", V, Fc, coll, M["birkeblad"], attrs={"bladvar": var})
    return st, lv


def loevtrae(navn, x, y, h, coll, M, rng, blade=9000, laengde=0.16):
    """Fjernt løvtræ (ahorn/eg-agtigt): stamme og en rund krone af større blade, så det tegner godt på afstand."""
    stamme = [(x, y, 0), (x, y, h * 0.45)]
    p, f = gren_mesh(stamme, [0.3, 0.2], 8)
    st = mesh_obj(navn + "_stamme", p, f, coll, M["bark_moerk"], glat=True)
    centre, radier = [], []
    kr = h * 0.33
    for _ in range(9):
        centre.append((x + (rng.random() - 0.5) * kr * 1.2, y + (rng.random() - 0.5) * kr * 1.2, h * 0.62 + (rng.random() - 0.3) * kr * 0.8))
        rr = kr * (0.45 + 0.3 * rng.random())
        radier.append((rr, rr, rr * 0.85))
    V, Fc, var = blad_geo(blade, centre, radier, laengde, rng, op_bias=0.3, retning_ud=0.9)
    lv = mesh_obj(navn + "_krone", V, Fc, coll, M["loev"], attrs={"bladvar": var})
    return st, lv


# --- Græs: et kvadratmeter-felt med strå, instanseret over plænen med Geometry Nodes -----
def graesfelt(coll, mat, rng, straa=1500, felt=0.5):
    P, F, hv, var = [], [], [], []
    for k in range(straa):
        x, y = (rng.random() - 0.5) * felt, (rng.random() - 0.5) * felt
        h = 0.045 + 0.06 * rng.random() ** 1.3
        w = 0.0035 + 0.0025 * rng.random()
        a = rng.random() * 2 * math.pi
        bx, by = math.cos(a), math.sin(a)          # bredderetning
        hx, hy = -by, bx                           # bøjeretning
        boej = 0.25 + 0.6 * rng.random()
        v0 = len(P)
        seg = 3
        for s in range(seg + 1):
            t = s / seg
            ww = w * (1 - t) ** 0.8
            o = boej * h * t * t
            zz = h * t * (1 - 0.25 * boej * t)
            P.append((x - bx * ww + hx * o, y - by * ww + hy * o, zz))
            P.append((x + bx * ww + hx * o, y + by * ww + hy * o, zz))
            hv += [t, t]
        vv = rng.random()
        var += [vv] * ((seg + 1) * 2)
        for s in range(seg):
            a0 = v0 + 2 * s
            F.append((a0, a0 + 1, a0 + 3, a0 + 2))
    ob = mesh_obj("graesfelt", P, F, coll, mat, attrs={"hoejde": hv, "bladvar": var})
    return ob


def _ind(node, navn, typ):
    """Socket ud fra navn og type (Random Value har flere sockets med samme navn)."""
    for s in node.inputs:
        if s.name == navn and s.type == typ:
            return s
    raise KeyError(f"{node.name}: {navn} ({typ})")


def graes_gn(jord_ob, felt_coll, radius_x, radius_y, centrum, undtag):
    """Geometry Nodes: punkter i et gitter (1 m) på et rektangel omkring anlægget, felt-instanser med tilfældig drejning."""
    ng = bpy.data.node_groups.new("Graesplaene", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    L = ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    grid = N.new("GeometryNodeMeshGrid")
    grid.inputs["Size X"].default_value = radius_x * 2
    grid.inputs["Size Y"].default_value = radius_y * 2
    grid.inputs["Vertices X"].default_value = int(radius_x * 2 / 0.42) + 1
    grid.inputs["Vertices Y"].default_value = int(radius_y * 2 / 0.42) + 1
    tr = N.new("GeometryNodeTransform")
    tr.inputs["Translation"].default_value = (centrum[0], centrum[1], 0.0)
    L.new(grid.outputs["Mesh"], tr.inputs["Geometry"])
    pts = N.new("GeometryNodeMeshToPoints")
    L.new(tr.outputs["Geometry"], pts.inputs["Mesh"])
    # fjern punkter under anlæggets gulv (der er skygge og terrasse)
    pos = N.new("GeometryNodeInputPosition")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(pos.outputs["Position"], sep.inputs["Vector"])
    slet_alle = None
    for (x0, y0, x1, y1) in undtag:
        tests = []
        for akse, v, op in (("X", x0, "GREATER_THAN"), ("X", x1, "LESS_THAN"), ("Y", y0, "GREATER_THAN"), ("Y", y1, "LESS_THAN")):
            cmp = N.new("FunctionNodeCompare")
            cmp.data_type = "FLOAT"
            cmp.operation = op
            L.new(sep.outputs[akse], cmp.inputs[0])
            cmp.inputs[1].default_value = v
            tests.append(cmp.outputs["Result"])
        a = tests[0]
        for b in tests[1:]:
            og = N.new("FunctionNodeBooleanMath")
            og.operation = "AND"
            L.new(a, og.inputs[0])
            L.new(b, og.inputs[1])
            a = og.outputs[0]
        if slet_alle is None:
            slet_alle = a
        else:
            el = N.new("FunctionNodeBooleanMath")
            el.operation = "OR"
            L.new(slet_alle, el.inputs[0])
            L.new(a, el.inputs[1])
            slet_alle = el.outputs[0]
    dele = N.new("GeometryNodeDeleteGeometry")
    L.new(pts.outputs["Points"], dele.inputs["Geometry"])
    L.new(slet_alle, dele.inputs["Selection"])
    # jitter
    rv = N.new("FunctionNodeRandomValue")
    rv.data_type = "FLOAT_VECTOR"
    _ind(rv, "Min", "VECTOR").default_value = (-0.08, -0.08, 0)
    _ind(rv, "Max", "VECTOR").default_value = (0.08, 0.08, 0)
    sp = N.new("GeometryNodeSetPosition")
    L.new(dele.outputs["Geometry"], sp.inputs["Geometry"])
    L.new([o for o in rv.outputs if o.type == "VECTOR"][0], sp.inputs["Offset"])
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = felt_coll
    ci.inputs["Separate Children"].default_value = False
    ci.transform_space = "RELATIVE"
    rot = N.new("FunctionNodeRandomValue")
    rot.data_type = "FLOAT_VECTOR"
    _ind(rot, "Min", "VECTOR").default_value = (0, 0, 0)
    _ind(rot, "Max", "VECTOR").default_value = (0, 0, 6.283)
    _ind(rot, "Seed", "INT").default_value = 3
    sk = N.new("FunctionNodeRandomValue")
    sk.data_type = "FLOAT"
    _ind(sk, "Min", "VALUE").default_value = 0.9
    _ind(sk, "Max", "VALUE").default_value = 1.2
    _ind(sk, "Seed", "INT").default_value = 5
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(sp.outputs["Geometry"], iop.inputs["Points"])
    L.new(ci.outputs["Instances"], iop.inputs["Instance"])
    L.new([o for o in rot.outputs if o.type == "VECTOR"][0], iop.inputs["Rotation"])
    L.new([o for o in sk.outputs if o.type == "VALUE"][0], iop.inputs["Scale"])
    join = N.new("GeometryNodeJoinGeometry")
    L.new(gi.outputs["Geometry"], join.inputs["Geometry"])
    L.new(iop.outputs["Instances"], join.inputs["Geometry"])
    L.new(join.outputs["Geometry"], go.inputs["Geometry"])
    mod = jord_ob.modifiers.new("Graes", "NODES")
    mod.node_group = ng
    return mod




# --- Planter til have, krukker og Grow Core ------------------------------------------------
def staengler(punkter_par, radius, seg=5):
    """Mange tynde stængler (start, slut) samlet i ét mesh."""
    P, F = [], []
    for (a, b) in punkter_par:
        a, b = np.asarray(a, float), np.asarray(b, float)
        mid = (a + b) / 2 + np.array([0, 0, 0.0])
        p, f = gren_mesh([a, mid, b], [radius, radius * 0.8, radius * 0.5], seg)
        o = len(P)
        P += p
        F += [tuple(i + o for i in q) for q in f]
    return P, F


def blomsterbed(navn, x0, y0, x1, y1, coll, M, rng, taethed=55, hoejde=(0.35, 0.8), blomst_mat="blomst"):
    """Staudebed: bladmasse forneden, stængler med farvede blomsterhoveder ovenpå."""
    areal = abs((x1 - x0) * (y1 - y0))
    n = int(areal * taethed)
    xs = x0 + (x1 - x0) * rng.random(n)
    ys = y0 + (y1 - y0) * rng.random(n)
    hs = hoejde[0] + (hoejde[1] - hoejde[0]) * rng.random(n)
    # bladmasse
    centre = [(xs[k], ys[k], hs[k] * 0.3) for k in range(n)] + [(xs[k], ys[k], hs[k] * 0.62) for k in range(n)]
    radier = [(0.18, 0.18, hs[k] * 0.3) for k in range(n)] + [(0.07, 0.07, hs[k] * 0.22) for k in range(n)]
    V, Fc, var = blad_geo(n * 90, centre, radier, 0.05, rng, op_bias=0.5)
    mesh_obj(navn + "_blade", V, Fc, coll, M["bladfrodig"], attrs={"bladvar": var})
    # stængler og blomsterhoveder
    par = [((xs[k], ys[k], 0.05), (xs[k] + rng.normal() * 0.05, ys[k] + rng.normal() * 0.05, hs[k])) for k in range(n)]
    P, F = staengler(par, 0.0065)
    mesh_obj(navn + "_staengler", P, F, coll, M["bladfrodig"], glat=True)
    hoveder_c = [p[1] for p in par]
    # hvert hoved: en lille klynge af kronblade i en flad skive
    nb = 22
    alle_V, alle_F, alle_var = [], [], []
    off = 0
    for k, c in enumerate(hoveder_c):
        r = 0.025 + 0.03 * rng.random()
        farvevar = rng.random()
        for b in range(nb):
            a = 2 * math.pi * b / nb + rng.random() * 0.2
            cx, cy = c[0] + math.cos(a) * r * 0.2, c[1] + math.sin(a) * r * 0.2
            ex, ey = c[0] + math.cos(a) * r, c[1] + math.sin(a) * r
            px, py = -math.sin(a) * r * 0.22, math.cos(a) * r * 0.22
            z = c[2] + 0.004 * rng.random()
            alle_V += [(cx, cy, z), (ex + px, ey + py, z + r * 0.15), (ex - px, ey - py, z + r * 0.15)]
            alle_F.append((off, off + 1, off + 2))
            alle_var += [farvevar] * 3
            off += 3
    mesh_obj(navn + "_blomster", alle_V, alle_F, coll, M[blomst_mat], attrs={"bladvar": alle_var})


def lavendel(navn, cx, cy, z, s, coll, M, rng):
    """Lavendeltue: grågrøn pude og lilla aks."""
    busk(navn + "_tue", cx, cy, z - s * 0.3, s * 0.7, coll, M["lavendel_blad"], rng, 1400, 0.025)
    par, aks = [], []
    for _ in range(60):
        a = rng.random() * 2 * math.pi
        rr = s * 0.5 * rng.random() ** 0.5
        b = (cx + math.cos(a) * rr, cy + math.sin(a) * rr, z + s * 0.2)
        t = (b[0] + math.cos(a) * s * 0.3, b[1] + math.sin(a) * s * 0.3, z + s * (0.75 + 0.35 * rng.random()))
        par.append((b, t))
        aks.append(t)
    P, F = staengler(par, 0.0025, 4)
    mesh_obj(navn + "_st", P, F, coll, M["lavendel_blad"], glat=True)
    centre = [(a[0], a[1], a[2] - 0.03) for a in aks]
    V, Fc, var = blad_geo(len(aks) * 30, centre, [(0.012, 0.012, 0.045)] * len(aks), 0.012, rng)
    mesh_obj(navn + "_aks", V, Fc, coll, M["lavendel"], attrs={"bladvar": var})


def prydgraes(navn, cx, cy, z, h, coll, M, rng, n=140):
    """Tue af lange, buede strå (fx Pennisetum/Miscanthus)."""
    P, F, var = [], [], []
    for _ in range(n):
        a = rng.random() * 2 * math.pi
        hh = h * (0.6 + 0.4 * rng.random())
        boej = 0.3 + 0.6 * rng.random()
        w = 0.006
        bx, by = -math.sin(a), math.cos(a)
        v0 = len(P)
        seg = 5
        for s_ in range(seg + 1):
            t = s_ / seg
            o = boej * hh * 0.6 * t * t
            ox, oy = cx + math.cos(a) * (0.03 + o), cy + math.sin(a) * (0.03 + o)
            zz = z + hh * t * (1 - 0.35 * boej * t)
            ww = w * (1 - t * 0.9)
            P += [(ox - bx * ww, oy - by * ww, zz), (ox + bx * ww, oy + by * ww, zz)]
        vv = rng.random()
        var += [vv] * ((seg + 1) * 2)
        for s_ in range(seg):
            q = v0 + 2 * s_
            F.append((q, q + 1, q + 3, q + 2))
    mesh_obj(navn, P, F, coll, M["graes_pryd"], attrs={"bladvar": var})


def tomatplante(navn, cx, cy, z, h, coll, M, rng):
    """Tomatplante op ad en snor: stængel, store blade og klaser med røde og grønne tomater."""
    pts = [(cx + 0.03 * math.sin(k), cy + 0.03 * math.cos(k * 1.3), z + h * k / 8) for k in range(9)]
    P, F = gren_mesh(pts, [0.012 - 0.008 * k / 8 for k in range(9)], 6)
    mesh_obj(navn + "_st", P, F, coll, M["bladfrodig"], glat=True)
    centre, radier = [], []
    for k in range(10):
        zz = z + h * (0.15 + 0.85 * k / 10)
        a = rng.random() * 2 * math.pi
        centre.append((cx + math.cos(a) * 0.15, cy + math.sin(a) * 0.15, zz))
        radier.append((0.2, 0.2, 0.12))
    V, Fc, var = blad_geo(1800, centre, radier, 0.07, rng, op_bias=0.6)
    mesh_obj(navn + "_blade", V, Fc, coll, M["bladfrodig"], attrs={"bladvar": var})
    for k in range(5):
        zz = z + h * (0.25 + 0.14 * k)
        a = rng.random() * 2 * math.pi
        kx, ky = cx + math.cos(a) * 0.13, cy + math.sin(a) * 0.13
        for t in range(4 + int(rng.random() * 3)):
            r = 0.022 + 0.012 * rng.random()
            mat = M["tomat"] if (k < 3 or rng.random() < 0.4) else M["tomat_groen"]
            kugle(f"{navn}_tomat", r, mat, kx + rng.normal() * 0.03, ky + rng.normal() * 0.03, zz - t * 0.035, coll, 0.85, sub=2)


def stueplante(navn, cx, cy, z, h, coll, M, rng, store_blade=True):
    """Stor stueplante (monstera/figen-agtig) med store blade på stilke."""
    par = []
    centre, radier = [], []
    for _ in range(14):
        a = rng.random() * 2 * math.pi
        hh = h * (0.4 + 0.6 * rng.random())
        top = (cx + math.cos(a) * h * 0.3, cy + math.sin(a) * h * 0.3, z + hh)
        par.append(((cx, cy, z), top))
        centre.append(top)
        radier.append((0.1, 0.1, 0.06))
    P, F = staengler(par, 0.006, 5)
    mesh_obj(navn + "_st", P, F, coll, M["monstera"], glat=True)
    V, Fc, var = blad_geo(len(centre) * 6, centre, radier, 0.18 if store_blade else 0.08, rng, op_bias=1.0)
    mesh_obj(navn + "_blade", V, Fc, coll, M["monstera"], attrs={"bladvar": var})


def haengeplante(navn, cx, cy, z, laengde, coll, M, rng, n=26):
    """Hængende ranker (fx efeu/pothos) fra en krukke eller kant."""
    centre, radier = [], []
    par = []
    for _ in range(n):
        a = rng.random() * 2 * math.pi
        l = laengde * (0.4 + 0.6 * rng.random())
        b = (cx + math.cos(a) * 0.08, cy + math.sin(a) * 0.08, z)
        t = (b[0] + math.cos(a) * 0.12, b[1] + math.sin(a) * 0.12, z - l)
        par.append((b, t))
        for k in range(5):
            f = k / 4
            centre.append((b[0] + (t[0] - b[0]) * f, b[1] + (t[1] - b[1]) * f, b[2] + (t[2] - b[2]) * f))
            radier.append((0.04, 0.04, 0.05))
    P, F = staengler(par, 0.002, 4)
    mesh_obj(navn + "_st", P, F, coll, M["bladfrodig"], glat=True)
    V, Fc, var = blad_geo(len(centre) * 8, centre, radier, 0.035, rng, op_bias=0.2)
    mesh_obj(navn + "_blade", V, Fc, coll, M["bladfrodig"], attrs={"bladvar": var})


def urter(navn, x0, y0, x1, y1, z, coll, M, rng, h=0.25):
    """Tæt urtebed (basilikum, persille, salat) i en kasse."""
    centre, radier = [], []
    nx = max(1, int((x1 - x0) / 0.18))
    ny = max(1, int((y1 - y0) / 0.18))
    for i in range(nx):
        for j in range(ny):
            cx = x0 + (i + 0.5) * (x1 - x0) / nx + rng.normal() * 0.02
            cy = y0 + (j + 0.5) * (y1 - y0) / ny + rng.normal() * 0.02
            centre.append((cx, cy, z + h * 0.45))
            radier.append((0.1, 0.1, h * 0.5))
    V, Fc, var = blad_geo(len(centre) * 220, centre, radier, 0.04, rng, op_bias=0.8)
    mesh_obj(navn, V, Fc, coll, M["bladfrodig"], attrs={"bladvar": var})


# --- Instanser: én geometri, mange placeringer ------------------------------------------------
def variant_samling(navn, foraelder):
    c = bpy.data.collections.new(navn)
    foraelder.children.link(c)
    c.hide_render = False
    return c


def instans(navn, kilde, coll, x, y, z=0.0, rotz=0.0, skala=1.0):
    """Collection-instans (deler geometri), som i Blender: Add > Collection Instance."""
    e = bpy.data.objects.new(navn, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = kilde
    e.location = (x, y, z)
    e.rotation_euler.z = rotz
    e.scale = (skala, skala, skala)
    coll.objects.link(e)
    return e


def loevmasse_krone(navn, centre, radier, coll, mat, sub=4):
    """Fjern trækrone: klynge af kugler med forskudt overflade (Displace) og tæt løv-materiale."""
    import bmesh
    tex = bpy.data.textures.get("krone_stoej") or bpy.data.textures.new("krone_stoej", "CLOUDS")
    tex.noise_scale = 0.45
    tex.noise_depth = 4
    obs = []
    for k, (c, r) in enumerate(zip(centre, radier)):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
        me = bpy.data.meshes.new(navn)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(mat)
        ob = bpy.data.objects.new(f"{navn}_{k}", me)
        ob.location = c
        ob.scale = r
        d = ob.modifiers.new("form", "DISPLACE")
        d.texture = tex
        d.strength = 0.8
        d.mid_level = 0.5
        d.texture_coords = "GLOBAL"
        coll.objects.link(ob)
        obs.append(ob)
    return obs
