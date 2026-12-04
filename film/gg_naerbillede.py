"""
Nærbillede: sommerfugle og humlebier i staudebedet foran loungen (ca. 6 sekunder).

    blender -b -P film/render_film.py -- --naerbillede --kvalitet fuld --ud film/render_naerbillede_fuld --mp4 film/naerbillede_fuld.mp4

Bedet er bygget til at blive set på afstand (flade blomsterskiver på tykke stængler). Til
nærbilledet erstattes stykket foran kameraet af et detaljeret staudebed med solhat, rudbeckia og
margueritter, og der sættes detaljerede insekter ind: sommerfugle med malede vinger (over- og
underside), følehorn og ben, og humlebier med pels, foldede vinger og pollen på bagbenene.
Kameraet har et 85 mm objektiv med lav dybdeskarphed og motion blur og glider langsomt ind; fokus
følger blomsten, som sommerfuglen sidder på, og trækkes over på humlebien, når sommerfuglen letter.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import gg_liv
from gg_liv import FPS, vind_forskydning

# Bedet foran loungen ligger i fuld sol om eftermiddagen (bedet mod øst ligger i skygge af taget).
# Billederne svarer til filmens 32-38 s, hvor man går langs loungen.
FRA, TIL = 801, 950
BED = "bed_lounge"
OMRAADE = (4.2, -1.20, 7.7, 0.10)                   # stykket af bedet, der bygges om (x0, y0, x1, y1)
FORAN = np.array([0.0, -1.0])                       # bedets forkant vender mod syd (mod kameraet)
# Et roligt øjeblik: vinden er dæmpet i nærbilledet (i forhold til filmen), ellers svajer blomsterne
# en tredjedel af billedet frem og tilbage.
VIND_AMP, VIND_TEMPO = 0.3, 0.85
BED_VIND = (0.12 * VIND_AMP, 1.0, 0.0, 1.6, 2.4 * VIND_TEMPO, 0.0)   # bed_* i gg_liv.plante_par, dæmpet
SOL_VANDRET = np.array([-0.90, -0.44])              # mod solen (vest-sydvest), vandret
HELT_OMRAADE = (5.9, -0.78)                        # her står solhatten, som sommerfuglen sidder på


def _srgb(h):
    c = [(h >> 16 & 255) / 255, (h >> 8 & 255) / 255, (h & 255) / 255]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


# --- Fælles mesh-hjælpere -------------------------------------------------------------------------
class Byg:
    """Samler punkter, flader og attributter til ét mesh."""

    def __init__(self):
        self.P, self.F, self.A, self.UV = [], [], {}, []
        self.n = 0

    def tilfoej(self, P, F, uv=None, **attrs):
        P = np.asarray(P, dtype=float).reshape(-1, 3)
        F = np.asarray(F, dtype=np.int64)
        self.P.append(P)
        self.F.append(F + self.n)
        if uv is not None:
            self.UV.append(np.asarray(uv, dtype=float).reshape(-1, 2))
        for k, v in attrs.items():
            v = np.asarray(v, dtype=float)
            if v.ndim == 0 or (v.ndim == 1 and len(v) != len(P)):     # én værdi/farve til alle punkter
                v = np.broadcast_to(v, (len(P),) + v.shape).copy()
            self.A.setdefault(k, []).append(v)
        self.n += len(P)

    def objekt(self, navn, coll, mat, glat=True):
        P = np.concatenate(self.P)
        F = np.concatenate(self.F)
        me = bpy.data.meshes.new(navn)
        me.vertices.add(len(P))
        me.vertices.foreach_set("co", P.ravel())
        nf = F.shape[1]
        me.loops.add(F.size)
        me.loops.foreach_set("vertex_index", F.ravel())
        me.polygons.add(len(F))
        me.polygons.foreach_set("loop_start", np.arange(0, F.size, nf))
        me.update(calc_edges=True)
        me.validate(clean_customdata=False)
        if glat:
            me.shade_smooth()
        for k, lst in self.A.items():
            v = np.concatenate(lst)
            if v.ndim == 2:
                at = me.color_attributes.new(k, "FLOAT_COLOR", "POINT")
                v4 = np.ones((len(v), 4))
                v4[:, : v.shape[1]] = v
                at.data.foreach_set("color", v4.ravel())
            else:
                at = me.attributes.new(k, "FLOAT", "POINT")
                at.data.foreach_set("value", v)
        if self.UV and sum(len(u) for u in self.UV) == len(P):
            uv = np.concatenate(self.UV)
            lag = me.uv_layers.new(name="UVMap")
            vi = np.empty(len(me.loops), dtype=np.int64)
            me.loops.foreach_get("vertex_index", vi)
            lag.data.foreach_set("uv", uv[vi].ravel())
        me.materials.append(mat)
        ob = bpy.data.objects.new(navn, me)
        coll.objects.link(ob)
        return ob


def baand_flader(n_langs, n_tvaers):
    """Quads for et gitter af n_langs x n_tvaers punkter (rækkefølge: langs først i ydre løkke)."""
    F = []
    for i in range(n_langs - 1):
        for j in range(n_tvaers - 1):
            a = i * n_tvaers + j
            F.append((a, a + 1, a + n_tvaers + 1, a + n_tvaers))
    return np.array(F)


def ramme(akse):
    """Ortonormal ramme (x, y, z) med z = akse."""
    z = np.asarray(akse, float)
    z = z / np.linalg.norm(z)
    h = np.array([0.0, 0.0, 1.0]) if abs(z[2]) < 0.95 else np.array([1.0, 0.0, 0.0])
    x = np.cross(h, z)
    x /= np.linalg.norm(x)
    return np.array([x, np.cross(z, x), z])


# --- Blade ------------------------------------------------------------------------------------------
def blad(basis, azimut, hældning, krum, L, W, rul=0.0, fold=0.25, seg=7, form="lancet"):
    """Ét blad: midtribbe fra basis, der starter med 'hældning' (rad over vandret) og bøjer 'krum' rad
    nedad langs længden. Returnerer (P, F, uv). 5 punkter på tværs (kant, halv, ribbe, halv, kant)."""
    t = np.linspace(0, 1, seg + 1)
    theta = hældning - krum * t
    h = np.array([math.cos(azimut), math.sin(azimut), 0.0])
    s0 = np.array([-math.sin(azimut), math.cos(azimut), 0.0])
    z = np.array([0.0, 0.0, 1.0])
    T = np.cos(theta)[:, None] * h + np.sin(theta)[:, None] * z
    mid = np.asarray(basis, float) + np.vstack([[0, 0, 0], np.cumsum((T[1:] + T[:-1]) / 2 * (L / seg), axis=0)])
    s = s0 * math.cos(rul) + z * math.sin(rul)
    N = np.cross(T, s)
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    s = np.cross(N, T)
    if form == "lancet":
        w = W * np.sin(np.pi * np.clip(t, 0, 1) ** 0.75) ** 0.8
    else:                                        # kronblad: smal fod, bred og afrundet spids
        w = W * (0.30 + 0.70 * np.sin(0.5 * np.pi * np.clip(t / 0.35, 0, 1)))
        w = w * np.sqrt(np.clip(1 - (np.clip(t - 0.72, 0, None) / 0.28) ** 2, 0, 1))
        w[-1] = W * 0.08
    tv = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
    P = (mid[:, None, :] + s[:, None, :] * (w[:, None, None] * tv[None, :, None] / 2)
         + N[:, None, :] * (fold * w[:, None, None] * (np.abs(tv[None, :, None]) ** 1.5) / 2))
    uv = np.stack(np.broadcast_arrays(tv[None, :] * 0.5 + 0.5, t[:, None]), axis=-1)
    return P.reshape(-1, 3), baand_flader(seg + 1, 5), uv.reshape(-1, 2)


def stilk(punkter, r0, r1, seg=7):
    """Rør langs punkterne, radius fra r0 til r1."""
    pts = np.asarray(punkter, float)
    n = len(pts)
    P = []
    for k in range(n):
        tg = pts[min(k + 1, n - 1)] - pts[max(k - 1, 0)]
        R = ramme(tg)
        r = r0 + (r1 - r0) * k / (n - 1)
        for j in range(seg):
            a = 2 * math.pi * j / seg
            P.append(pts[k] + r * (math.cos(a) * R[0] + math.sin(a) * R[1]))
    F = []
    for k in range(n - 1):
        for j in range(seg):
            a0, a1 = k * seg + j, k * seg + (j + 1) % seg
            F.append((a0, a1, a1 + seg, a0 + seg))
    return np.array(P), np.array(F)


# --- Blomsterhoveder ----------------------------------------------------------------------------------
# type: (kronblade, længde, bredde, start-vinkel, nedbøjning, skive-radius, skive-højde,
#        kronblad fod, midt, spids, skive fod, skive top)
TYPER = {
    "solhat": (15, 0.042, 0.0105, -0.12, 0.55, 0.0145, 0.016, 0x8e2d55, 0xd4628e, 0xe395b4, 0x5e3a12, 0xc2541a),
    "rudbeckia": (13, 0.033, 0.0095, -0.05, 0.30, 0.0095, 0.009, 0xc85a10, 0xf0a818, 0xf5bd2a, 0x1c1008, 0x2e1a0c),
    "marguerit": (24, 0.029, 0.0062, 0.06, 0.12, 0.0105, 0.004, 0xe9e5d2, 0xf6f4ec, 0xf8f7f2, 0xc79a12, 0xf0c020),
}


def blomsterhoved(byg, c, akse, typ, rng):
    """Bygger et hoved med fod i c og forside mod akse. Returnerer landingspunktet (top af skiven)."""
    nb, L, W, a0, boej, rs, hs, k_fod, k_midt, k_spids, s_fod, s_top = TYPER[typ]
    R = ramme(akse).T                              # lokale (x, y, z) -> verden
    c = np.asarray(c, float)
    skala = rng.uniform(0.85, 1.12)
    L, W, rs, hs = L * skala, W * skala, rs * skala, hs * skala
    farve = np.array([_srgb(k_fod), _srgb(k_midt), _srgb(k_spids)])
    lys = rng.uniform(0.9, 1.08)
    # kronblade (to kranse, forskudt)
    for i in range(nb):
        az = 2 * math.pi * (i + 0.5 * (i % 2)) / nb + rng.normal() * 0.06
        kr = 1.0 if i % 2 == 0 else 0.93
        P, F, uv = blad((0, 0, 0), 0.0, a0 + rng.normal() * 0.06, boej * kr + rng.normal() * 0.12, L * kr * rng.uniform(0.9, 1.06),
                        W * rng.uniform(0.85, 1.1), rul=rng.normal() * 0.12, fold=-0.35, seg=8, form="kron")
        Rz = np.array([[math.cos(az), -math.sin(az), 0], [math.sin(az), math.cos(az), 0], [0, 0, 1]])
        P = P + np.array([rs * 0.85, 0, hs * 0.15])
        P = (Rz @ P.T).T
        t = uv[:, 1]
        col = np.where(t[:, None] < 0.4, farve[0] + (farve[1] - farve[0]) * (t[:, None] / 0.4),
                       farve[1] + (farve[2] - farve[1]) * ((t[:, None] - 0.4) / 0.6)) * lys
        byg.tilfoej((R @ P.T).T + c, F, uv, farve=col, tvaers=uv[:, 0] * 2 - 1, skive=0.0)
    # skiven: en kuppel (ellipsoide-top) med spidsere top for solhat
    ring, seg = 7, 18
    P, col = [], []
    for k in range(ring + 1):
        v = k / ring                                # 0 = top, 1 = kant
        r = rs * math.sin(v * math.pi / 2)
        z = hs * math.cos(v * math.pi / 2) ** (1.6 if typ == "solhat" else 1.0)
        for j in range(seg):
            a = 2 * math.pi * j / seg
            P.append((r * math.cos(a), r * math.sin(a), z))
            col.append(_srgb(s_top) + (_srgb(s_fod) - _srgb(s_top)) * v)
    F = []
    for k in range(ring):
        for j in range(seg):
            a0_, a1_ = k * seg + j, k * seg + (j + 1) % seg
            F.append((a0_, a1_, a1_ + seg, a0_ + seg))
    P = np.array(P)                                 # ring 0 ligger samlet i toppen og lukker kuplen
    byg.tilfoej((R @ P.T).T + c, F, None, farve=np.array(col), tvaers=0.0, skive=1.0)
    return c + R @ np.array([0, 0, hs]), rs, hs


def mat_naerblomst():
    m = bpy.data.materials.get("Naer_blomst")
    if m:
        return m
    m = bpy.data.materials.new("Naer_blomst")
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]
    farve = N.new("ShaderNodeAttribute")
    farve.attribute_name = "farve"
    tv = N.new("ShaderNodeAttribute")
    tv.attribute_name = "tvaers"
    sk = N.new("ShaderNodeAttribute")
    sk.attribute_name = "skive"
    # svage riller langs kronbladet
    ril = N.new("ShaderNodeMath")
    ril.operation = "MULTIPLY"
    ril.inputs[1].default_value = 14.0
    L.new(tv.outputs["Fac"], ril.inputs[0])
    cos = N.new("ShaderNodeMath")
    cos.operation = "COSINE"
    L.new(ril.outputs[0], cos.inputs[0])
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.86
    mr.inputs["To Max"].default_value = 1.0
    mr.inputs["From Min"].default_value = -1.0
    L.new(cos.outputs[0], mr.inputs["Value"])
    mul = N.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1.0
    L.new(farve.outputs["Color"], mul.inputs[6])
    L.new(mr.outputs["Result"], mul.inputs[7])
    # skiven: små kugleformede småblomster (voronoi) som bump og lidt mørkere fuger
    tk = N.new("ShaderNodeTexCoord")
    vor = N.new("ShaderNodeTexVoronoi")
    vor.feature = "F1"
    vor.inputs["Scale"].default_value = 700.0
    L.new(tk.outputs["Object"], vor.inputs["Vector"])
    bump = N.new("ShaderNodeBump")
    bump.invert = True
    bump.inputs["Distance"].default_value = 0.0008
    L.new(vor.outputs["Distance"], bump.inputs["Height"])
    L.new(sk.outputs["Fac"], bump.inputs["Strength"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    L.new(mul.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.55
    b.inputs["Sheen Weight"].default_value = 0.35
    b.inputs["Sheen Roughness"].default_value = 0.35
    tl = N.new("ShaderNodeBsdfTranslucent")
    L.new(mul.outputs[2], tl.inputs["Color"])
    fac = N.new("ShaderNodeMath")
    fac.operation = "MULTIPLY_ADD"
    fac.inputs[1].default_value = -0.4
    fac.inputs[2].default_value = 0.4
    L.new(sk.outputs["Fac"], fac.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(fac.outputs[0], mix.inputs[0])
    L.new(b.outputs["BSDF"], mix.inputs[1])
    L.new(tl.outputs["BSDF"], mix.inputs[2])
    L.new(mix.outputs["Shader"], N["Material Output"].inputs["Surface"])
    return m


def mat_naerblad():
    """Blade med lys midtribbe, sideribber og gennemskin."""
    m = bpy.data.materials.get("Naer_blad")
    if m:
        return m
    m = bpy.data.materials.new("Naer_blad")
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]
    var = N.new("ShaderNodeAttribute")
    var.attribute_name = "bladvar"
    ramp = N.new("ShaderNodeValToRGB")
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (*_srgb(0x29501b), 1)
    e[1].position, e[1].color = 1.0, (*_srgb(0x5d8f33), 1)
    mid = e.new(0.5)
    mid.color = (*_srgb(0x3c6d24), 1)
    L.new(var.outputs["Fac"], ramp.inputs["Fac"])
    uv = N.new("ShaderNodeUVMap")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(uv.outputs["UV"], sep.inputs["Vector"])
    # midtribbe: |u - 0.5| lille
    d = N.new("ShaderNodeMath")
    d.operation = "SUBTRACT"
    d.inputs[1].default_value = 0.5
    L.new(sep.outputs["X"], d.inputs[0])
    ab = N.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    L.new(d.outputs[0], ab.inputs[0])
    ribbe = N.new("ShaderNodeMapRange")
    ribbe.inputs["From Min"].default_value = 0.0
    ribbe.inputs["From Max"].default_value = 0.035
    ribbe.inputs["To Min"].default_value = 1.0
    ribbe.inputs["To Max"].default_value = 0.0
    L.new(ab.outputs[0], ribbe.inputs["Value"])
    # sideribber: skrå linjer (v - 0.9*|u-0.5|) gentaget
    sk = N.new("ShaderNodeMath")
    sk.operation = "MULTIPLY_ADD"
    sk.inputs[1].default_value = -0.9
    L.new(ab.outputs[0], sk.inputs[0])
    L.new(sep.outputs["Y"], sk.inputs[2])
    sk2 = N.new("ShaderNodeMath")
    sk2.operation = "MULTIPLY"
    sk2.inputs[1].default_value = 2 * math.pi * 9
    L.new(sk.outputs[0], sk2.inputs[0])
    sn = N.new("ShaderNodeMath")
    sn.operation = "SINE"
    L.new(sk2.outputs[0], sn.inputs[0])
    side = N.new("ShaderNodeMapRange")
    side.inputs["From Min"].default_value = 0.85
    side.inputs["From Max"].default_value = 1.0
    side.inputs["To Min"].default_value = 0.0
    side.inputs["To Max"].default_value = 0.35
    L.new(sn.outputs[0], side.inputs["Value"])
    ar = N.new("ShaderNodeMath")
    ar.operation = "MAXIMUM"
    L.new(ribbe.outputs["Result"], ar.inputs[0])
    L.new(side.outputs["Result"], ar.inputs[1])
    lysere = N.new("ShaderNodeMix")
    lysere.data_type = "RGBA"
    L.new(ar.outputs[0], lysere.inputs[0])
    L.new(ramp.outputs["Color"], lysere.inputs[6])
    lysere.inputs[7].default_value = (*_srgb(0x8fb35a), 1)
    L.new(lysere.outputs[2], b.inputs["Base Color"])
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.0006
    bump.invert = True
    L.new(ar.outputs[0], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.42
    b.inputs["Specular IOR Level"].default_value = 0.4
    tl = N.new("ShaderNodeBsdfTranslucent")
    L.new(lysere.outputs[2], tl.inputs["Color"])
    mix = N.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.3
    L.new(b.outputs["BSDF"], mix.inputs[1])
    L.new(tl.outputs["BSDF"], mix.inputs[2])
    L.new(mix.outputs["Shader"], N["Material Output"].inputs["Surface"])
    return m


def mat_stilk():
    m = bpy.data.materials.get("Naer_stilk")
    if m:
        return m
    m = bpy.data.materials.new("Naer_stilk")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*_srgb(0x3f6a26), 1)
    b.inputs["Roughness"].default_value = 0.5
    b.inputs["Sheen Weight"].default_value = 0.3       # fine hår på stænglen
    return m


# --- Fjern det grove bed i området ------------------------------------------------------------------
def _slet_grupper(obnavn, pr, behold):
    """Slet grupper af 'pr' punkter i et mesh, hvor behold(midtpunkter) er False."""
    ob = bpy.data.objects.get(obnavn)
    if not ob:
        return 0
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    k = n // pr
    c = co[: k * pr].reshape(k, pr, 3).mean(axis=1)
    slet = ~behold(c)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    idx = np.where(np.repeat(slet, pr))[0]
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in idx], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    return int(slet.sum())


def i_omraade(c, margin=0.0):
    x0, y0, x1, y1 = OMRAADE
    return (c[:, 0] > x0 - margin) & (c[:, 0] < x1 + margin) & (c[:, 1] > y0 - margin) & (c[:, 1] < y1 + margin)


def ryd_bed():
    h = _slet_grupper(BED + "_blomster", 66, lambda c: ~i_omraade(c))
    s = _slet_grupper(BED + "_staengler", 15, lambda c: ~i_omraade(c))
    b = _slet_grupper(BED + "_blade", 6, lambda c: ~(i_omraade(c) & (c[:, 2] > 0.40)))
    print(f"Nærbillede: fjernede {h} grove blomsterhoveder, {s} stængler og {b} høje blade fra {BED}")


# --- Det nye staudebed ----------------------------------------------------------------------------------
def staudebed(coll, rng):
    """Klumper af solhat, rudbeckia og marguerit i drifter. Returnerer liste af blomster:
    dict(type, land=landingspunkt, akse, c=hovedets fod)."""
    x0, y0, x1, y1 = OMRAADE
    # drifter: hver klump får typen fra nærmeste driftcentrum
    dc = np.c_[rng.uniform(x0, x1, 9), rng.uniform(y0, y1, 9)]
    dc[0] = HELT_OMRAADE                         # solhat, hvor sommerfuglen skal sidde
    dtyp = np.array(["solhat", "solhat", "rudbeckia", "marguerit", "solhat", "rudbeckia", "marguerit", "solhat", "rudbeckia"])
    afst = 0.40
    nx, ny = int((x1 - x0) / afst), int((y1 - y0) / afst)
    klumper = []
    for i in range(nx):
        for j in range(ny):
            p = np.array([x0 + (i + 0.5) * (x1 - x0) / nx, y0 + (j + 0.5) * (y1 - y0) / ny]) + rng.normal(0, 0.07, 2)
            typ = dtyp[np.argmin(np.linalg.norm(dc - p, axis=1))]
            klumper.append((p, typ))
    blade, stilke, hoveder = Byg(), Byg(), Byg()
    blomster = []
    for p, typ in klumper:
        # bagerst lidt højere end forrest
        hjoerner = np.array([[x0, y0], [x0, y1], [x1, y0], [x1, y1]]) @ -FORAN
        hf = 0.88 + 0.2 * (p @ -FORAN - hjoerner.min()) / (hjoerner.max() - hjoerner.min())
        hmin, hmax, nmin, nmax = {"solhat": (0.72, 0.98, 4, 8), "rudbeckia": (0.58, 0.80, 6, 10),
                                  "marguerit": (0.60, 0.86, 6, 10)}[typ]
        # grundblade
        for _ in range(rng.integers(18, 30)):
            az = rng.uniform(0, 2 * math.pi)
            base = (p[0] + rng.normal(0, 0.03), p[1] + rng.normal(0, 0.03), rng.uniform(0.01, 0.06))
            L = rng.uniform(0.12, 0.22) * (0.8 if typ == "marguerit" else 1.0)
            P, F, uv = blad(base, az, rng.uniform(0.6, 1.15), rng.uniform(0.9, 1.6), L, L * rng.uniform(0.22, 0.32),
                            rul=rng.normal() * 0.25, fold=0.3)
            blade.tilfoej(P, F, uv, bladvar=rng.random())
        # blomsterstængler
        for _ in range(rng.integers(nmin, nmax + 1)):
            h = rng.uniform(hmin, hmax) * hf
            fod = np.array([p[0] + rng.normal(0, 0.035), p[1] + rng.normal(0, 0.035), 0.02])
            lean = rng.normal(0, 0.06, 2) + (fod[:2] - p) * 1.2
            top = fod + np.array([lean[0], lean[1], h])
            midt = (fod + top) / 2 + np.r_[rng.normal(0, 0.02, 2), 0]
            u = np.linspace(0, 1, 9)[:, None]
            pts = (1 - u) ** 2 * fod + 2 * (1 - u) * u * midt + u ** 2 * top
            P, F = stilk(pts, 0.0032, 0.0021)
            stilke.tilfoej(P, F)
            # stængelblade
            for k, f in enumerate((0.22, 0.40, 0.58)):
                q = pts[int(round(f * 8))]
                az = rng.uniform(0, 2 * math.pi) + k * 2.4
                L = rng.uniform(0.06, 0.11) * (1.0 - 0.3 * f)
                P, F, uv = blad(q, az, rng.uniform(0.35, 0.8), rng.uniform(0.5, 1.0), L, L * rng.uniform(0.2, 0.28),
                                rul=rng.normal() * 0.2, fold=0.35, seg=5)
                blade.tilfoej(P, F, uv, bladvar=rng.random())
            # hovedet vender op og lidt mod solen og ud fra klumpen
            ud = np.r_[top[:2] - p, 0.0]
            akse = np.array([0, 0, 1.0]) + 0.25 * np.r_[SOL_VANDRET, 0] + 1.2 * ud + np.r_[rng.normal(0, 0.18, 2), 0]
            if typ == "solhat":
                akse = akse + np.r_[rng.normal(0, 0.15, 2), -0.25]
            land, rs, hs = blomsterhoved(hoveder, top, akse, typ, rng)
            blomster.append({"type": typ, "land": land, "akse": akse / np.linalg.norm(akse), "c": top, "rs": rs, "hs": hs})
    ob_b = blade.objekt("naer_blade", coll, mat_naerblad())
    ob_s = stilke.objekt("naer_stilke", coll, mat_stilk())
    ob_h = hoveder.objekt("naer_blomster", coll, mat_naerblomst())
    for ob in (ob_b, ob_s, ob_h):
        gg_liv.saet_vind(ob, BED_VIND)
    print(f"Nærbillede: {len(klumper)} klumper, {len(blomster)} blomster, "
          f"{len(ob_b.data.vertices) + len(ob_s.data.vertices) + len(ob_h.data.vertices)} punkter")
    return blomster


# --- Sommerfuglevinger: malede teksturer ---------------------------------------------------------------
# vingekoordinater (u, v) i halve vingefang: u langs kroppen (+ mod hovedet), v ud ad vingen.
# Hver omrids starter ved vingeroden, går ud langs forkanten og rundt. (punkter, index for spids, index for bagerste hjørne)
VINGEFORM = {
    "kaalsommerfugl": (
        ([(0.07, 0.03), (0.20, 0.25), (0.31, 0.55), (0.37, 0.80), (0.33, 0.97), (0.20, 1.0), (0.05, 0.93), (-0.07, 0.74),
          (-0.12, 0.52), (-0.09, 0.25), (-0.03, 0.06)], 4, 8),
        ([(-0.02, 0.05), (-0.03, 0.35), (-0.10, 0.58), (-0.26, 0.66), (-0.44, 0.60), (-0.56, 0.44), (-0.58, 0.24),
          (-0.48, 0.08), (-0.25, 0.02)], 2, 7)),
    "takvinge": (
        ([(0.07, 0.03), (0.22, 0.28), (0.34, 0.58), (0.40, 0.84), (0.37, 0.98), (0.25, 0.97), (0.16, 0.87), (0.06, 0.82),
          (-0.04, 0.70), (-0.12, 0.52), (-0.11, 0.26), (-0.04, 0.06)], 4, 9),
        ([(-0.02, 0.05), (-0.04, 0.36), (-0.12, 0.60), (-0.28, 0.68), (-0.42, 0.63), (-0.50, 0.57), (-0.58, 0.42),
          (-0.63, 0.24), (-0.50, 0.08), (-0.26, 0.02)], 2, 8)),
    "citronsommerfugl": (
        ([(0.07, 0.03), (0.22, 0.28), (0.36, 0.60), (0.45, 0.88), (0.44, 0.99), (0.32, 0.93), (0.13, 0.85), (-0.04, 0.71),
          (-0.12, 0.50), (-0.10, 0.24), (-0.03, 0.06)], 4, 8),
        ([(-0.02, 0.05), (-0.03, 0.38), (-0.12, 0.60), (-0.29, 0.66), (-0.41, 0.69), (-0.51, 0.53), (-0.60, 0.30),
          (-0.50, 0.08), (-0.25, 0.02)], 2, 7)),
}
UDSNIT = (-0.72, -0.10, 1.22)            # u0, v0, sidelængde: teksturen dækker [u0, u0+s] x [v0, v0+s]
TEKSTUR = 768


def chaikin(pts, n=3):
    P = np.asarray(pts, float)
    for _ in range(n):
        Q = 0.75 * P + 0.25 * np.roll(P, -1, 0)
        R = 0.25 * P + 0.75 * np.roll(P, -1, 0)
        P = np.empty((2 * len(Q), 2))
        P[0::2], P[1::2] = Q, R
    return P


def _felt(poly, U, V):
    """Inde i omridset, afstand til kanten og hvor langt rundt i omridset (0-1) det nærmeste stykke ligger."""
    n = len(poly)
    inde = np.zeros(U.shape, bool)
    d = np.full(U.shape, 1e9)
    idx = np.zeros(U.shape)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        krydser = ((ay > V) != (by > V)) & (U < (bx - ax) * (V - ay) / (by - ay + 1e-12) + ax)
        inde ^= krydser
        ex, ey = bx - ax, by - ay
        t = np.clip(((U - ax) * ex + (V - ay) * ey) / (ex * ex + ey * ey + 1e-12), 0, 1)
        dd = np.hypot(U - ax - t * ex, V - ay - t * ey)
        m = dd < d
        d[m] = dd[m]
        idx[m] = (i + t[m]) / n
    return inde, d, idx


def _ribber(poly, rod, fra, til, n, U, V, bue=0.05):
    """Afstand til n buede ribber fra roden ud til omridset mellem brøkdelene fra og til."""
    d = np.full(U.shape, 1e9)
    for k in range(n):
        f = fra + (til - fra) * (k + 0.5) / n
        T = poly[int(f * len(poly)) % len(poly)]
        R = np.asarray(rod)
        vek = T - R
        perp = np.array([-vek[1], vek[0]]) / (np.linalg.norm(vek) + 1e-9)
        K = R + vek * 0.5 + perp * bue * np.linalg.norm(vek)
        s = np.linspace(0, 1, 10)[:, None]
        pts = (1 - s) ** 2 * R + 2 * (1 - s) * s * K + s ** 2 * T
        for a, b in zip(pts[:-1], pts[1:]):
            e = b - a
            t = np.clip(((U - a[0]) * e[0] + (V - a[1]) * e[1]) / (e @ e + 1e-12), 0, 1)
            d = np.minimum(d, np.hypot(U - a[0] - t * e[0], V - a[1] - t * e[1]))
    return d


def _sat(x):
    return np.clip(x, 0.0, 1.0)


def _hex(h):
    return np.array([(h >> 16 & 255) / 255, (h >> 8 & 255) / 255, (h & 255) / 255])


def _lag(img, farve, m):
    m = m[..., None]
    img *= 1 - m
    img += _hex(farve) * m if isinstance(farve, int) else np.asarray(farve) * m


def _plet(U, V, c, r, blod=0.25):
    d = np.hypot(U - c[0], V - c[1])
    return _sat((r - d) / (r * blod))


def _staenk(rng, shape, skala=4, styrke=0.05):
    """Fine skæl: let lysvariation."""
    h, w = shape
    nz = rng.normal(size=(h // skala + 2, w // skala + 2))
    nz = np.kron(nz, np.ones((skala, skala)))[:h, :w]
    nz = (nz + np.roll(nz, 1, 0) + np.roll(nz, 1, 1) + np.roll(nz, -1, 0) + np.roll(nz, -1, 1)) / 5
    return 1.0 + styrke * nz


def _blod_stoej(rng, shape, skala):
    """Glat, lavfrekvent støj omkring 1 (bilineært interpoleret gitter), standardafvigelse ca. 0,5."""
    h, w = shape
    gy, gx = h // skala + 2, w // skala + 2
    nz = rng.normal(size=(gy, gx)) * 0.6
    y = np.arange(h) / skala
    x = np.arange(w) / skala
    y0, x0 = y.astype(int), x.astype(int)
    fy, fx = (y - y0)[:, None], (x - x0)[None, :]
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a = nz[y0][:, x0] * (1 - fx) + nz[y0][:, x0 + 1] * fx
    b = nz[y0 + 1][:, x0] * (1 - fx) + nz[y0 + 1][:, x0 + 1] * fx
    return 1.0 + a * (1 - fy) + b * fy


def vinge_teksturer(art, rng):
    """(overside, underside) som RGBA-arrays (sRGB), samt de udglattede omrids."""
    (fpts, f_spids, f_hjoerne), (hpts, h_fra, h_til) = VINGEFORM[art]
    F, H = chaikin(fpts), chaikin(hpts)
    if art == "takvinge":                                       # bølget yderkant mellem ribberne
        for poly, a, b in ((F, f_spids / len(fpts), f_hjoerne / len(fpts)), (H, h_fra / len(hpts), h_til / len(hpts))):
            n = len(poly)
            c = poly.mean(axis=0)
            for i in range(n):
                f = i / n
                if a <= f <= b:
                    ret = poly[i] - c
                    poly[i] -= ret / np.linalg.norm(ret) * 0.018 * (0.5 + 0.5 * math.cos(2 * math.pi * (f - a) / 0.045))
    u0, v0, s = UDSNIT
    g = (np.arange(TEKSTUR) + 0.5) / TEKSTUR * s
    U, V = np.meshgrid(u0 + g, v0 + g)
    px = s / TEKSTUR
    iF, dF, fF = _felt(F, U, V)
    iH, dH, fH = _felt(H, U, V)
    aF = _sat(0.5 + np.where(iF, dF, -dF) / (1.2 * px))
    aH = _sat(0.5 + np.where(iH, dH, -dH) / (1.2 * px))
    rodF, rodH = np.array(fpts[0]) * 0.6, np.array(hpts[0]) * 0.6
    rF = np.hypot(U - rodF[0], V - rodF[1])
    rH = np.hypot(U - rodH[0], V - rodH[1])
    ribF = _sat((0.0045 - _ribber(F, rodF, 0.10, f_hjoerne / len(fpts) + 0.05, 9, U, V)) / 0.003)
    ribH = _sat((0.0045 - _ribber(H, rodH, 0.12, h_til / len(hpts), 8, U, V, -0.04)) / 0.003)
    fs, fh = f_spids / len(fpts), f_hjoerne / len(fpts)
    hs_, ht = h_fra / len(hpts), h_til / len(hpts)
    yderF = (fF > fs) & (fF < fh)
    yderH = (fH > hs_) & (fH < ht)
    forkantF = fF < fs
    skael = _staenk(rng, U.shape)
    lav = _blod_stoej(rng, U.shape, 64)         # lavfrekvent støj: bløde, uregelmæssige kanter
    sider = []
    for over in (True, False):
        imgF = np.zeros(U.shape + (3,))
        imgH = np.zeros(U.shape + (3,))
        if art == "kaalsommerfugl":
            spids = _sat((0.17 - dF) / 0.03) * _sat((fF - 0.20) / 0.04) * _sat((0.64 - fF) / 0.05) * _sat((U * 0.4 + V - 0.86) / 0.06)
            if over:
                _lag(imgF, 0xf3f0e4, np.ones(U.shape))
                _lag(imgF, 0x77756e, 0.75 * np.exp(-rF / 0.09))
                _lag(imgF, 0xb9b6aa, 0.5 * ribF)
                _lag(imgF, 0x2b2a28, spids)
                _lag(imgF, 0x2b2a28, _plet(U, V, (0.10, 0.62), 0.042) + _plet(U, V, (-0.02, 0.45), 0.038))
                _lag(imgH, 0xf1eee2, np.ones(U.shape))
                _lag(imgH, 0x77756e, 0.6 * np.exp(-rH / 0.08))
                _lag(imgH, 0xbdbaae, 0.4 * ribH)
                _lag(imgH, 0x2b2a28, _plet(U, V, (-0.10, 0.50), 0.03))
            else:
                _lag(imgF, 0xf4f2ea, np.ones(U.shape))
                _lag(imgF, 0xe6dc9a, spids)
                _lag(imgF, 0x2b2a28, 0.9 * (_plet(U, V, (0.10, 0.62), 0.036) + _plet(U, V, (-0.02, 0.45), 0.032)))
                _lag(imgF, 0xc9c6b6, 0.4 * ribF)
                _lag(imgH, 0xebe0a0, np.ones(U.shape))
                stoev = _sat((_staenk(rng, U.shape, 3, 1.0) - 1.15) * 2.0)
                _lag(imgH, 0x8a8a70, 0.35 * stoev)
                _lag(imgH, 0xc8bd80, 0.5 * ribH)
        elif art == "takvinge":
            if over:
                _lag(imgF, 0xe2641c, np.ones(U.shape))
                _lag(imgF, 0xc94e12, 0.45 * _sat((0.55 - rF) / 0.35))      # dybere orange ind mod roden
                _lag(imgF, 0xee7a2a, 0.35 * _sat((lav - 1.0) * 1.5))
                _lag(imgF, 0x3a2416, 0.9 * _sat((0.20 + 0.02 * lav - rF) / 0.10))
                sF = fF / fs
                def trin(x, a, b, bl=0.035):
                    return _sat((x - a) / bl + 0.5) * _sat((b - x) / bl + 0.5)
                for a, b, dyb, farve in ((0.10, 0.30, 0.16, 0x1a1410), (0.43, 0.62, 0.15, 0x1a1410),
                                         (0.75, 0.97, 0.13, 0x1a1410), (0.31, 0.42, 0.10, 0xf2c84a), (0.63, 0.74, 0.09, 0xf2c84a)):
                    midt = 1.0 - ((sF - (a + b) / 2) / ((b - a) / 2 + 1e-9)) ** 2     # dybest midt i blokken: kileform
                    d_graense = dyb * (0.55 + 0.45 * _sat(midt)) * (0.92 + 0.08 * lav)
                    _lag(imgF, farve, forkantF * trin(sF, a, b) * _sat((d_graense - dF) / 0.022))
                spids_p = F[int(fs * len(F))]
                _lag(imgF, 0xf4efe2, _plet(U, V, spids_p + np.array([-0.08, -0.07]), 0.03, 0.5))
                _lag(imgF, 0x1a1410, _plet(U, V, (0.02, 0.48), 0.036, 0.45) + _plet(U, V, (-0.05, 0.61), 0.03, 0.45)
                     + _plet(U, V, (-0.09, 0.40), 0.05, 0.4))
                _lag(imgH, 0xe2641c, np.ones(U.shape))
                _lag(imgH, 0xf08a36, 0.3 * _sat((lav - 1.0) * 1.5))
                graense = 0.42 + 0.035 * (lav - 1.0) + 0.012 * np.sin(np.arctan2(V - rodH[1], U - rodH[0]) * 9)
                _lag(imgH, 0x1f1510, _sat((graense - rH) / 0.09))      # mørk, lodden rod med blød kant
                for img, d, frac, yd, a, b, nl in ((imgF, dF, fF, yderF, fs, fh, 7), (imgH, dH, fH, yderH, hs_, ht, 6)):
                    _lag(img, 0x2a1a10, yd * _sat((0.058 - d) / 0.016))
                    lune = yd * _sat((np.sin(2 * math.pi * (frac - a) / (b - a) * nl) - 0.45) / 0.3)
                    _lag(img, 0x3456a8, 0.8 * lune * _sat((d - 0.020) / 0.007) * _sat((0.034 - d) / 0.007))
                    kant = _sat((0.006 - d) / 0.003)
                    tern = np.sin(2 * math.pi * frac * 60) > 0.3
                    _lag(img, 0x8f8270, 0.6 * kant * tern * yd)
                _lag(imgF, 0x2a1a10, 0.28 * ribF)
                _lag(imgH, 0x2a1a10, 0.22 * ribH)
            else:
                _lag(imgF, 0x6d5a44, np.ones(U.shape))
                rFs, rHs = rF + 0.03 * (lav - 1.0), rH + 0.03 * (lav - 1.0)
                _lag(imgF, 0x2e241b, _sat((0.30 - rFs) / 0.08))
                _lag(imgF, 0xb8a37a, 0.85 * _sat((rFs - 0.36) / 0.05) * _sat((0.62 - rFs) / 0.08))
                _lag(imgH, 0x3a2c20, np.ones(U.shape))
                _lag(imgH, 0x8a7558, 0.8 * _sat((rHs - 0.44) / 0.04) * _sat((0.53 - rHs) / 0.04))
                _lag(imgF, 0x241a12, 0.5 * ribF)
                _lag(imgH, 0x241a12, 0.5 * ribH)
        else:  # citronsommerfugl
            if over:
                _lag(imgF, 0xf4e43a, np.ones(U.shape))
                _lag(imgH, 0xf2e23c, np.ones(U.shape))
                _lag(imgF, 0xcfd060, 0.5 * np.exp(-rF / 0.1))
                _lag(imgH, 0xcfd060, 0.5 * np.exp(-rH / 0.1))
                _lag(imgF, 0xd9c628, 0.6 * ribF)
                _lag(imgH, 0xd9c628, 0.6 * ribH)
                _lag(imgF, 0xe8862a, _plet(U, V, (0.08, 0.52), 0.022))
                _lag(imgH, 0xe8862a, _plet(U, V, (-0.30, 0.38), 0.026))
            else:
                _lag(imgF, 0xe3e590, np.ones(U.shape))
                _lag(imgH, 0xdfe388, np.ones(U.shape))
                _lag(imgF, 0xb6bb58, 0.9 * ribF)
                _lag(imgH, 0xb6bb58, 0.9 * ribH)
                _lag(imgF, 0x9a6a3a, _plet(U, V, (0.08, 0.52), 0.016))
                _lag(imgH, 0x9a6a3a, _plet(U, V, (-0.30, 0.38), 0.018))
        if over:            # forvingen ligger øverst set ovenfra
            col = imgF * aF[..., None] + imgH * (1 - aF[..., None])
        else:               # bagvingen ligger yderst set nedefra
            col = imgH * aH[..., None] + imgF * (1 - aH[..., None])
        col = np.clip(col * skael[..., None], 0, 1)
        sider.append(np.dstack([col, np.maximum(aF, aH)]))
    return sider[0], sider[1]


def _billede(navn, rgba):
    img = bpy.data.images.get(navn)
    if img:
        bpy.data.images.remove(img)
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(navn, w, h, alpha=True)
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    img.pack()
    return img


def mat_vinge_naer(art, rng):
    navn = f"Vinge_{art}"
    m = bpy.data.materials.get(navn)
    if m:
        return m
    over, under = vinge_teksturer(art, rng)
    m = bpy.data.materials.new(navn)
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]
    t_o, t_u = N.new("ShaderNodeTexImage"), N.new("ShaderNodeTexImage")
    t_o.image, t_u.image = _billede(navn + "_over", over), _billede(navn + "_under", under)
    for t in (t_o, t_u):
        t.interpolation = "Cubic"
        t.extension = "CLIP"
    geo = N.new("ShaderNodeNewGeometry")
    mixc = N.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    L.new(geo.outputs["Backfacing"], mixc.inputs[0])
    L.new(t_o.outputs["Color"], mixc.inputs[6])
    L.new(t_u.outputs["Color"], mixc.inputs[7])
    mixa = N.new("ShaderNodeMath")
    mixa.operation = "MAXIMUM"
    L.new(t_o.outputs["Alpha"], mixa.inputs[0])
    L.new(t_u.outputs["Alpha"], mixa.inputs[1])
    L.new(mixc.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.62
    b.inputs["Sheen Weight"].default_value = 0.12
    b.inputs["Sheen Roughness"].default_value = 0.3
    tl = N.new("ShaderNodeBsdfTranslucent")
    L.new(mixc.outputs[2], tl.inputs["Color"])
    mix = N.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.22
    L.new(b.outputs["BSDF"], mix.inputs[1])
    L.new(tl.outputs["BSDF"], mix.inputs[2])
    gen = N.new("ShaderNodeBsdfTransparent")
    alfa = N.new("ShaderNodeMixShader")
    L.new(mixa.outputs[0], alfa.inputs[0])
    L.new(gen.outputs["BSDF"], alfa.inputs[1])
    L.new(mix.outputs["Shader"], alfa.inputs[2])
    L.new(alfa.outputs["Shader"], N["Material Output"].inputs["Surface"])
    return m


def vinge_mesh_naer(navn, art, span, side, mat):
    """Et let krummet gitter, der dækker teksturudsnittet; omridset kommer fra teksturens alfa."""
    r = span / 2
    u0, v0, s = UDSNIT
    n = 9
    g = np.linspace(0, 1, n)
    P, UV = [], []
    for j in range(n):            # v
        for i in range(n):        # u
            u, v = u0 + g[i] * s, v0 + g[j] * s
            z = -0.05 * r * max(v, 0) ** 2 + 0.02 * r * max(v, 0) * (u + 0.1)
            P.append((u * r, side * v * r, z))
            UV.append((g[i], g[j]))
    F = baand_flader(n, n)
    if side < 0:
        F = F[:, ::-1]
    me = bpy.data.meshes.new(navn)
    me.from_pydata(P, [], [tuple(f) for f in F])
    lag = me.uv_layers.new(name="UVMap")
    for lp in me.loops:
        lag.data[lp.index].uv = UV[lp.vertex_index]
    me.shade_smooth()
    me.materials.append(mat)
    return me


# --- Pels (Geometry Nodes: korte hår som kurver) --------------------------------------------------------
def pels_gruppe():
    if "Pels" in bpy.data.node_groups:
        return bpy.data.node_groups["Pels"]
    ng = bpy.data.node_groups.new("Pels", "GeometryNodeTree")
    I = ng.interface
    I.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    for navn, v in (("Taethed", 2.0e7), ("Laengde", 0.0015), ("Radius", 0.00002)):
        sk = I.new_socket(navn, in_out="INPUT", socket_type="NodeSocketFloat")
        sk.default_value = v
    sk = I.new_socket("Hæld", in_out="INPUT", socket_type="NodeSocketVector")
    sk.default_value = (-0.6, 0.0, 0.0)
    I.new_socket("Materiale", in_out="INPUT", socket_type="NodeSocketMaterial")
    I.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    L.new(gi.outputs["Geometry"], dist.inputs["Mesh"])
    L.new(gi.outputs["Taethed"], dist.inputs["Density"])
    linje = N.new("GeometryNodeCurvePrimitiveLine")
    linje.inputs["End"].default_value = (0, 0, 1)
    vm = N.new("ShaderNodeVectorMath")
    vm.operation = "ADD"
    L.new(dist.outputs["Normal"], vm.inputs[0])
    L.new(gi.outputs["Hæld"], vm.inputs[1])
    rv = N.new("FunctionNodeRandomValue")            # hårene stritter lidt i hver sin retning
    rv.data_type = "FLOAT_VECTOR"
    next(s for s in rv.inputs if s.name == "Min" and s.type == "VECTOR").default_value = (-0.45, -0.45, -0.45)
    next(s for s in rv.inputs if s.name == "Max" and s.type == "VECTOR").default_value = (0.45, 0.45, 0.45)
    next(s for s in rv.inputs if s.name == "Seed").default_value = 7
    vm2 = N.new("ShaderNodeVectorMath")
    vm2.operation = "ADD"
    L.new(vm.outputs["Vector"], vm2.inputs[0])
    L.new(next(s for s in rv.outputs if s.type == "VECTOR"), vm2.inputs[1])
    al = N.new("FunctionNodeAlignRotationToVector")
    al.axis = "Z"
    L.new(vm2.outputs["Vector"], al.inputs["Vector"])
    rnd = N.new("FunctionNodeRandomValue")
    rnd.data_type = "FLOAT"
    mn = next(s for s in rnd.inputs if s.name == "Min" and s.type == "VALUE")
    mx = next(s for s in rnd.inputs if s.name == "Max" and s.type == "VALUE")
    mn.default_value, mx.default_value = 0.55, 1.15
    sk = N.new("ShaderNodeMath")
    sk.operation = "MULTIPLY"
    L.new(next(s for s in rnd.outputs if s.type == "VALUE"), sk.inputs[0])
    L.new(gi.outputs["Laengde"], sk.inputs[1])
    iop = N.new("GeometryNodeInstanceOnPoints")
    L.new(dist.outputs["Points"], iop.inputs["Points"])
    L.new(linje.outputs["Curve"], iop.inputs["Instance"])
    L.new(al.outputs["Rotation"], iop.inputs["Rotation"])
    L.new(sk.outputs[0], iop.inputs["Scale"])
    real = N.new("GeometryNodeRealizeInstances")
    L.new(iop.outputs["Instances"], real.inputs[0])
    # kurver renderes ikke fra et mesh-objekt: gør hvert hår til et tyndt, spidst rør (3 kanter)
    res = N.new("GeometryNodeResampleCurve")
    res.inputs["Count"].default_value = 3
    L.new(real.outputs[0], res.inputs["Curve"])
    sp = N.new("GeometryNodeSplineParameter")
    gem = N.new("GeometryNodeStoreNamedAttribute")
    gem.data_type = "FLOAT"
    gem.domain = "POINT"
    gem.inputs["Name"].default_value = "haar_t"
    L.new(res.outputs["Curve"], gem.inputs["Geometry"])
    L.new(sp.outputs["Factor"], gem.inputs["Value"])
    spids = N.new("ShaderNodeMath")
    spids.operation = "MULTIPLY_ADD"
    spids.inputs[1].default_value = -0.75
    spids.inputs[2].default_value = 1.0
    L.new(sp.outputs["Factor"], spids.inputs[0])
    tyk = N.new("ShaderNodeMath")
    tyk.operation = "MULTIPLY"
    L.new(spids.outputs[0], tyk.inputs[0])
    L.new(gi.outputs["Radius"], tyk.inputs[1])
    prof = N.new("GeometryNodeCurvePrimitiveCircle")
    prof.inputs["Resolution"].default_value = 3
    prof.inputs["Radius"].default_value = 1.0
    c2m = N.new("GeometryNodeCurveToMesh")
    L.new(gem.outputs["Geometry"], c2m.inputs["Curve"])
    L.new(prof.outputs["Curve"], c2m.inputs["Profile Curve"])
    L.new(tyk.outputs[0], c2m.inputs["Scale"])
    sm = N.new("GeometryNodeSetMaterial")
    L.new(c2m.outputs["Mesh"], sm.inputs["Geometry"])
    L.new(gi.outputs["Materiale"], sm.inputs["Material"])
    join = N.new("GeometryNodeJoinGeometry")
    L.new(sm.outputs["Geometry"], join.inputs[0])
    L.new(gi.outputs["Geometry"], join.inputs[0])
    L.new(join.outputs[0], go.inputs["Geometry"])
    return ng


def saet_pels(ob, taethed, laengde, mat, haeld=(-0.6, 0, 0), radius=0.00002):
    mod = ob.modifiers.new("Pels", "NODES")
    mod.node_group = pels_gruppe()
    for s in mod.node_group.interface.items_tree:
        if s.item_type != "SOCKET" or s.in_out != "INPUT" or s.socket_type == "NodeSocketGeometry":
            continue
        v = {"Taethed": taethed, "Laengde": laengde, "Radius": radius, "Hæld": haeld, "Materiale": mat}[s.name]
        mod[s.identifier] = v
    return mod


def pels_mat(kilde, navn, moerk=0.45, krop=False):
    """Kopi af et materiale til pels (mørkere ved roden, mat) eller til kroppen under pelsen (mørkere)."""
    m = bpy.data.materials.get(navn)
    if m:
        return m
    m = kilde.copy()
    m.name = navn
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    b.inputs["Sheen Weight"].default_value = 0.0
    b.inputs["Roughness"].default_value = 0.65
    b.inputs["Specular IOR Level"].default_value = 0.3
    kilde_farve = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].is_linked else None
    mix = N.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    if kilde_farve is not None:
        L.new(kilde_farve, mix.inputs[6])
    else:
        mix.inputs[6].default_value = b.inputs["Base Color"].default_value
    if krop:
        mix.inputs[7].default_value = (moerk, moerk, moerk, 1)
    else:
        hi = N.new("ShaderNodeAttribute")               # 0 ved roden, 1 i spidsen (gemt af Pels-noderne)
        hi.attribute_name = "haar_t"
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = moerk
        mr.inputs["To Max"].default_value = 1.0
        L.new(hi.outputs["Fac"], mr.inputs["Value"])
        L.new(mr.outputs["Result"], mix.inputs[7])
    L.new(mix.outputs[2], b.inputs["Base Color"])
    return m


# --- Detaljerede insekter ---------------------------------------------------------------------------------
def _ellipsoide(bm, c, r, seg=16, ringe=10):
    ud = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ringe, radius=1.0)
    for v in ud["verts"]:
        v.co = Vector((c[0] + v.co.x * r[0], c[1] + v.co.y * r[1], c[2] + v.co.z * r[2]))


def _roer(bm, punkter, r0, r1, seg=6):
    P, F = stilk(punkter, r0, r1, seg)
    vs = [bm.verts.new(p) for p in P]
    for f in F:
        bm.faces.new([vs[i] for i in f])


def _mesh(navn, bm, mat):
    me = bpy.data.meshes.new(navn)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    me.materials.append(mat)
    return me


def _barn(navn, me, rod, coll):
    ob = bpy.data.objects.new(navn, me)
    ob.parent = rod
    coll.objects.link(ob)
    return ob


def mat_oeje():
    m = bpy.data.materials.get("Insektoeje")
    if m:
        return m
    m = bpy.data.materials.new("Insektoeje")
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.015, 0.012, 0.01, 1)
    b.inputs["Roughness"].default_value = 0.18
    vor = N.new("ShaderNodeTexVoronoi")
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 9000.0
    L.new(N.new("ShaderNodeTexCoord").outputs["Object"], vor.inputs["Vector"])
    bu = N.new("ShaderNodeBump")
    bu.inputs["Strength"].default_value = 0.4
    bu.inputs["Distance"].default_value = 0.00005
    L.new(vor.outputs["Distance"], bu.inputs["Height"])
    L.new(bu.outputs["Normal"], b.inputs["Normal"])
    return m


KROPSFARVE = {"kaalsommerfugl": (0.05, 0.05, 0.05), "takvinge": (0.05, 0.035, 0.025), "citronsommerfugl": (0.30, 0.32, 0.10)}
HAARFARVE = {"kaalsommerfugl": (0.55, 0.55, 0.52), "takvinge": (0.20, 0.13, 0.08), "citronsommerfugl": (0.75, 0.75, 0.40)}


def ny_sommerfugl_naer(navn, art, coll, rng):
    """Rod (tom) med krop, øjne, følehorn, ben, pels og to vinger (drejer om lokal x)."""
    span = gg_liv.ARTER[art][0]
    k = span / 0.05                                  # mål nedenfor er for 5 cm vingefang, i mm
    mm = 0.001 * k
    rod = bpy.data.objects.new(navn, None)
    rod.empty_display_size = 0.02
    rod.rotation_mode = "QUATERNION"
    coll.objects.link(rod)
    kmat = gg_liv.mat_simpel(f"Krop_{art}", KROPSFARVE[art], 0.55, 0.15)
    hmat = pels_mat(gg_liv.mat_simpel(f"Haarfarve_{art}", HAARFARVE[art], 0.6), f"Haar_{art}", 0.5)
    bm = bmesh.new()
    _ellipsoide(bm, (1.5 * mm, 0, 0), (3.2 * mm, 2.2 * mm, 2.3 * mm))           # bryst
    _ellipsoide(bm, (-6.5 * mm, 0, -0.4 * mm), (7.5 * mm, 1.6 * mm, 1.7 * mm))  # bagkrop
    _ellipsoide(bm, (5.9 * mm, 0, 0.2 * mm), (1.5 * mm, 1.6 * mm, 1.5 * mm))   # hoved
    krop = _barn(navn + "_krop", _mesh(navn + "_krop", bm, kmat), rod, coll)
    saet_pels(krop, 2.2e7 / k ** 2, 1.4 * mm, hmat, (-0.8, 0, 0.1), 0.000025)
    bm = bmesh.new()
    for s in (1, -1):
        _ellipsoide(bm, (6.4 * mm, s * 1.15 * mm, 0.3 * mm), (1.0 * mm, 0.8 * mm, 1.1 * mm), 12, 8)
    _barn(navn + "_oejne", _mesh(navn + "_oejne", bm, mat_oeje()), rod, coll)
    bm = bmesh.new()
    for s in (1, -1):                                 # følehorn med kølle
        b0 = np.array([6.6, s * 0.6, 1.2]) * mm
        tip = b0 + np.array([10.5, s * 4.0, 8.0]) * mm
        mid = (b0 + tip) / 2 + np.array([0, 0, 0.8]) * mm
        u = np.linspace(0, 1, 8)[:, None]
        _roer(bm, (1 - u) ** 2 * b0 + 2 * (1 - u) * u * mid + u ** 2 * tip, 0.16 * mm, 0.14 * mm, 5)
        _ellipsoide(bm, tip + (tip - b0) / np.linalg.norm(tip - b0) * 0.6 * mm, (0.9 * mm, 0.45 * mm, 0.45 * mm), 8, 6)
    benpar = [(3.2, -1.0, 0.9), (1.5, -1.4, 1.0), (-0.3, -1.5, 1.1)]
    if art == "takvinge":                             # takvinger går på fire ben (forbenene er små)
        benpar = benpar[1:]
    for bx, bz, l in benpar:
        for s in (1, -1):
            a = np.array([bx, s * 1.0, bz]) * mm
            knae = a + np.array([0.8 * (bx - 1), s * 3.0, 0.8]) * mm * l
            fod = a + np.array([1.6 * (bx - 1), s * 4.0, -4.2]) * mm * l
            _roer(bm, np.array([a, knae, fod]), 0.22 * mm, 0.14 * mm, 5)
    _barn(navn + "_horn_ben", _mesh(navn + "_horn_ben", bm, kmat), rod, coll)
    vmat = mat_vinge_naer(art, rng)
    vinger = []
    for s in (1, -1):
        me = bpy.data.meshes.get(f"vinge_naer_{art}_{s}") or vinge_mesh_naer(f"vinge_naer_{art}_{s}", art, span, s, vmat)
        v = _barn(f"{navn}_vinge{'V' if s > 0 else 'H'}", me, rod, coll)
        v.location = (0, s * 0.5 * mm, 1.3 * mm)
        v.rotation_mode = "XYZ"
        v.cycles.motion_steps = 3
        vinger.append(v)
    return rod, vinger


def ny_humlebi_naer(navn, coll):
    """Rod (tom) med pelset krop, øjne, følehorn, ben med pollen, foldede vinger og vingeslør."""
    mm = 0.001
    rod = bpy.data.objects.new(navn, None)
    rod.empty_display_size = 0.015
    rod.rotation_mode = "QUATERNION"
    rod.scale = (0.85, 0.85, 0.85)                  # arbejder, ca. 1,7 cm
    coll.objects.link(rod)
    hm = pels_mat(gg_liv.mat_humle(), "Humlebi_krop_naer", 0.4, krop=True)
    pm = pels_mat(gg_liv.mat_humle(), "Humlepels", 0.35)
    me = bpy.data.meshes.get("humlebi_krop_naer")
    if not me:
        bm = bmesh.new()
        _ellipsoide(bm, (-4.0 * mm, 0, 0), (6.2 * mm, 4.7 * mm, 4.4 * mm))
        _ellipsoide(bm, (2.2 * mm, 0, 0.4 * mm), (4.0 * mm, 4.2 * mm, 4.0 * mm))
        _ellipsoide(bm, (6.8 * mm, 0, -0.4 * mm), (2.4 * mm, 2.7 * mm, 2.5 * mm))
        me = _mesh("humlebi_krop_naer", bm, hm)
    krop = _barn(navn + "_krop", me, rod, coll)
    saet_pels(krop, 3.0e7, 2.1 * mm, pm, (-0.5, 0, 0.15), 0.000032)
    sort = gg_liv.mat_simpel("Insektben", (0.02, 0.018, 0.016), 0.55, 0.5)
    me = bpy.data.meshes.get("humlebi_dele_naer")
    if not me:
        bm = bmesh.new()
        for s in (1, -1):
            b0 = np.array([8.6, s * 0.9, 0.9]) * mm
            led = np.array([9.8, s * 1.7, 3.3]) * mm
            tip = np.array([13.2, s * 3.1, 1.6]) * mm
            _roer(bm, np.array([b0, led]), 0.28 * mm, 0.24 * mm, 5)
            u = np.linspace(0, 1, 6)[:, None]
            k = (led + tip) / 2 + np.array([0, 0, 0.6]) * mm
            _roer(bm, (1 - u) ** 2 * led + 2 * (1 - u) * u * k + u ** 2 * tip, 0.24 * mm, 0.2 * mm, 5)
            for bx, kx, fx, l in ((3.4, 4.6, 5.5, 1.0), (1.6, 1.0, 0.8, 1.05), (-0.2, -3.0, -6.0, 1.25)):
                a = np.array([bx, s * 1.6, -2.6]) * mm
                knae = np.array([kx, s * 4.6 * l, -1.6]) * mm
                fod = np.array([fx, s * 4.4 * l, -6.6]) * mm
                _roer(bm, np.array([a, knae, (knae + fod) / 2, fod]), 0.42 * mm, 0.22 * mm, 6)
        me = _mesh("humlebi_dele_naer", bm, sort)
    dele = _barn(navn + "_dele", me, rod, coll)
    saet_pels(dele, 1.0e7, 0.6 * mm, sort, (0, 0, -0.3), 0.00002)
    pol = gg_liv.mat_simpel("Pollen", (0.85, 0.52, 0.07), 0.9)
    me = bpy.data.meshes.get("humlebi_pollen")
    if not me:
        bm = bmesh.new()
        for s in (1, -1):
            _ellipsoide(bm, (-4.4 * mm, s * 5.2 * mm, -4.0 * mm), (1.5 * mm, 1.0 * mm, 1.1 * mm), 10, 7)
        me = _mesh("humlebi_pollen", bm, pol)
    _barn(navn + "_pollen", me, rod, coll)
    me = bpy.data.meshes.get("humlebi_oejne")
    if not me:
        bm = bmesh.new()
        for s in (1, -1):
            _ellipsoide(bm, (7.3 * mm, s * 2.0 * mm, 0.0), (1.5 * mm, 0.9 * mm, 2.0 * mm), 12, 8)
        me = _mesh("humlebi_oejne", bm, mat_oeje())
    _barn(navn + "_oejne", me, rod, coll)
    # foldede vinger: to på hver side, lagt bagud over bagkroppen
    vm = bpy.data.materials.get("Biervinge")
    if not vm:
        vm = gg_liv.mat_simpel("Biervinge", (0.30, 0.27, 0.22), 0.12, 0, 0.42)
        b = vm.node_tree.nodes["Principled BSDF"]
        b.inputs["Thin Film Thickness"].default_value = 420.0
        b.inputs["Specular IOR Level"].default_value = 0.8
    me = bpy.data.meshes.get("humlebi_vinger_foldet")
    if not me:
        bm = bmesh.new()
        for s in (1, -1):
            for (lx, ly, vink, dz) in ((9.6, 3.0, 0.22, 4.6), (6.6, 2.2, 0.32, 4.3)):
                c = bm.verts.new((1.0 * mm, s * 1.0 * mm, dz * mm))
                ring = []
                for j in range(16):
                    a = 2 * math.pi * j / 16
                    x = -0.5 * lx * (1 - math.cos(a)) * mm
                    y = 0.5 * ly * math.sin(a) * mm * (1.0 if math.sin(a) > 0 else 0.7)
                    px = 1.0 * mm + x * math.cos(vink) - y * math.sin(vink)
                    py = s * (1.0 * mm + (-x) * math.sin(vink) + y * math.cos(vink))
                    ring.append(bm.verts.new((px, py, dz * mm - x * 0.12)))
                for j in range(16):
                    tri = (c, ring[j], ring[(j + 1) % 16])
                    bm.faces.new(tri if s > 0 else tri[::-1])
        me = _mesh("humlebi_vinger_foldet", bm, vm)
    foldet = _barn(navn + "_vinger_foldet", me, rod, coll)
    me = bpy.data.meshes.get("humlebi_vinger_sloer")
    if not me:
        bm = bmesh.new()
        for s in (1, -1):
            c = bm.verts.new((0.5 * mm, s * 2.5 * mm, 4.5 * mm))
            ring = []
            for j in range(20):
                a = 2 * math.pi * j / 20
                ring.append(bm.verts.new(((0.5 + 5.0 * math.cos(a) - 1.5) * mm, s * (2.5 + 8.5 * (0.5 + 0.5 * math.sin(a))) * mm,
                                          (4.5 + 2.5 * math.sin(a)) * mm)))
            for j in range(20):
                tri = (c, ring[j], ring[(j + 1) % 20])
                bm.faces.new(tri if s > 0 else tri[::-1])
        me = _mesh("humlebi_vinger_sloer", bm, gg_liv.mat_simpel("Vingesloer", (0.8, 0.8, 0.82), 0.3, 0, 0.12))
    sloer = _barn(navn + "_vinger_sloer", me, rod, coll)
    return rod, foldet, sloer


# --- Bevægelse ----------------------------------------------------------------------------------------------
from mathutils import Euler  # noqa: E402

H_SOMMERFUGL = 0.0042            # kroppens midte over blomstens overflade
H_HUMLEBI = 0.0055


def _vind(b, t):
    return b["land"] + np.array(vind_forskydning(b["land"], t, BED_VIND))


def _quat(akse, yaw, naese_ned=0.0, rul=0.0):
    qa = Vector((0, 0, 1)).rotation_difference(Vector(tuple(akse)))
    return qa @ Euler((rul, naese_ned, yaw)).to_quaternion()


def _kontinuerlig(Q):
    Q = np.array(Q)
    for i in range(1, len(Q)):
        if Q[i] @ Q[i - 1] < 0:
            Q[i] = -Q[i]
    return Q


def sim_sommerfugl(rng, art, trin, t0, t1, dt=0.01):
    """trin: ("sid", blomst, til_t) | ("start", punkt) | ("flyv", punkt[, topfart]) | ("land", blomst, sid_til_t).
    Returnerer tider, positioner, kvaternioner og vingevinkel."""
    slag, aabne = gg_liv.ARTER[art][5], gg_liv.ARTER[art][6]
    fase = rng.uniform(0, 6.28)
    w, wf = rng.uniform(0.6, 1.6, 6), rng.uniform(0, 6.28, 6)
    trin = list(trin)
    T, P, Q, V = [], [], [], []
    yaw = rng.uniform(0, 6.28)
    v = np.zeros(3)
    if trin[0][0] == "sid":
        tilst, blomst, sid_til = "sid", trin[0][1], trin[0][2]
        sid_yaw = rng.uniform(0, 6.28)
        p = _vind(blomst, t0) + blomst["akse"] * H_SOMMERFUGL
    else:
        tilst, p = "flyv", np.array(trin[0][1], float)
        if len(trin[0]) > 2:
            v = np.array(trin[0][2], float)
    i = 1
    vinge = math.radians(10)
    flyvetid = 0.0
    t = t0
    while t <= t1 + 1e-9:
        if tilst == "sid":
            p = _vind(blomst, t) + blomst["akse"] * H_SOMMERFUGL
            yaw = gg_liv._glat_vinkel(yaw, sid_yaw + 0.12 * math.sin(0.6 * t + fase), 0.05)
            if aabne:
                maal_v = math.radians(6 + 48 * max(0.0, math.sin(2 * math.pi * 0.32 * t + fase)) ** 3)
            else:
                maal_v = math.radians(84 - 32 * max(0.0, math.sin(2 * math.pi * 0.27 * t + fase)) ** 6)
            vinge += (maal_v - vinge) * 0.2
            q = _quat(blomst["akse"], yaw, 0.04)
            if t >= sid_til:
                tilst, flyvetid = "flyv", 0.0
                v = blomst["akse"] * 0.40 + np.r_[rng.normal(0, 0.05, 2), 0]
        else:
            flyvetid += dt
            if i < len(trin):
                st = trin[i]
                maal = _vind(st[1], t) + st[1]["akse"] * H_SOMMERFUGL if st[0] == "land" else np.asarray(st[1], float)
            d = maal - p
            afst = np.linalg.norm(d)
            fast_fart = i < len(trin) and trin[i][0] == "flyv" and len(trin[i]) > 2
            top = trin[i][2] if fast_fart else 0.95
            fart = top * (max(0.7, min(1.0, afst / 0.4)) if fast_fart else min(1.0, afst / 0.4)) + 0.10 * top / 0.95
            vandre = np.array([math.sin(w[0] * 3 * t + wf[0]) + 0.6 * math.sin(w[1] * 5 * t + wf[1]),
                               math.sin(w[2] * 3 * t + wf[2]) + 0.6 * math.sin(w[3] * 5 * t + wf[3]),
                               0.7 * math.sin(w[4] * 4 * t + wf[4]) + 0.4 * math.sin(w[5] * 7 * t + wf[5])]) * 0.75 * top / 0.95
            v_oensket = d / max(afst, 1e-6) * fart + vandre * min(1.0, afst / 0.5)
            v += (v_oensket - v) * min(1.0, dt * 5.0)
            p = p + v * dt
            if i < len(trin) and trin[i][0] == "land" and afst < 0.06:
                p = p + (maal - p) * min(1.0, dt * 10)          # sidste stykke: glid ind på blomsten
            if np.linalg.norm(v[:2]) > 0.05:
                yaw = gg_liv._glat_vinkel(yaw, math.atan2(v[1], v[0]), 0.15)
            op = math.radians(12) + 0.5 * math.atan2(v[2], np.linalg.norm(v[:2]) + 0.2)
            vinge = math.radians(25) + math.radians(55) * math.sin(2 * math.pi * slag * t + fase)
            q = _quat((0, 0, 1), yaw, -op)
            if i < len(trin):
                st = trin[i]
                if st[0] == "land" and (afst < 0.004 or flyvetid > 6.0):
                    tilst, blomst, sid_til = "sid", st[1], st[2]
                    sid_yaw = yaw + rng.normal(0, 0.5)
                    i += 1
                elif st[0] == "flyv" and afst < (0.10 if top > 0.6 else 0.035):
                    i += 1
        bob = 0.008 * math.sin(2 * math.pi * slag * t + fase - 1.2) if tilst == "flyv" else 0.0
        T.append(t)
        P.append((p[0], p[1], p[2] + bob))
        Q.append(tuple(q))
        V.append(vinge)
        t += dt
    return np.array(T), np.array(P), _kontinuerlig(Q), np.array(V)


def _paa_kegle(b, phi, t, rho=None):
    rs = b["rs"]
    rho = 0.35 * rs if rho is None else rho
    R = ramme(b["akse"]).T
    lok = np.array([rho * math.cos(phi), rho * math.sin(phi), -0.8 * b["hs"] * (rho / rs) ** 2])
    return _vind(b, t) + R @ lok + b["akse"] * H_HUMLEBI


def sim_humlebi(rng, trin, t0, t1, dt=0.01, se_fra=None):
    """trin: ("saml", blomst, til_t) | ("start", punkt) | ("hop", blomst, varighed, saml_til) | ("flyv", punkt, varighed).
    se_fra: kameraets kigge-retning; så sidder bien på forsiden af blomsten og vender siden mod kameraet
    (ellers kravler den rundt om keglen). Returnerer tider, positioner, kvaternioner og 1/0 for foldede vinger."""
    T, P, Q, S = [], [], [], []
    fase = rng.uniform(0, 6.28, 5)
    if se_fra is not None:
        kig = np.array([se_fra[0], se_fra[1], 0.0])
        kig /= np.linalg.norm(kig)
        tvaers = np.cross(kig, [0, 0, 1]) * rng.choice([-1, 1])
        hd = tvaers * math.cos(0.35) + kig * math.sin(0.35)        # sidelæns, hovedet lidt ind mod midten
        yaw_side = math.atan2(hd[1], hd[0])

    def forside(b):                                              # vinklen i blomstens ramme, der vender mod kameraet
        lok = ramme(b["akse"]) @ -kig
        return math.atan2(lok[1], lok[0])
    trin = list(trin)
    t = t0
    if trin[0][0] == "saml":
        tilst, blomst, til = "saml", trin[0][1], trin[0][2]
        phi, omega = rng.uniform(0, 6.28), rng.choice([-1, 1]) * rng.uniform(0.7, 1.1)
        if se_fra is not None:
            phi = forside(blomst)
        p = _paa_kegle(blomst, phi, t)
    else:
        tilst, p, til = "svaev", np.array(trin[0][1], float), t0
    i = 1
    yaw = rng.uniform(0, 6.28) if se_fra is None else yaw_side
    rute = None
    while t <= t1 + 1e-9:
        if tilst in ("saml", "svaev") and t >= til and i < len(trin):
            st = trin[i]
            i += 1
            q0 = p.copy()
            if st[0] == "hop":
                nphi = rng.uniform(0, 6.28) if se_fra is None else forside(st[1])
                q1 = _paa_kegle(st[1], nphi, t + st[2])
                naeste = ("saml", st[1], st[3], nphi)
            else:
                q1 = np.asarray(st[1], float)
                naeste = ("svaev", None, t + st[2] + 99, 0)
            afst = np.linalg.norm(q1 - q0)
            side = np.cross(q1 - q0, [0, 0, 1])
            side /= np.linalg.norm(side) + 1e-9
            k = (q0 + q1) / 2 + np.array([0, 0, rng.uniform(0.04, 0.09) + 0.12 * afst]) + side * rng.normal() * 0.06
            rute = (q0, k, q1, t, st[2], naeste)
            tilst = "flyv"
        if tilst == "saml":
            if se_fra is None:
                phi += omega * dt
                p_phi, yaw = phi, phi + math.copysign(math.pi / 2 + 0.35, omega)
            else:                                                # tripper lidt frem og tilbage på forsiden
                p_phi = phi + 0.32 * math.sin(0.9 * t + fase[0])
                yaw = gg_liv._glat_vinkel(yaw, yaw_side + 0.22 * math.sin(0.7 * t + fase[1]), 0.06)
            p = _paa_kegle(blomst, p_phi, t) + np.array([0.0006 * math.sin(9 * t + fase[0]), 0.0006 * math.sin(11 * t + fase[1]),
                                                          0.0004 * math.sin(13 * t + fase[2])])
            q = _quat(blomst["akse"], yaw, 0.32 + 0.08 * math.sin(5 * t + fase[3]), 0.06 * math.sin(3.1 * t + fase[4]))
            fold = 1.0
        elif tilst == "svaev":
            p = p + np.array([0.004 * math.sin(2.3 * t + fase[0]), 0.004 * math.sin(1.9 * t + fase[1]), 0.003 * math.sin(2.9 * t + fase[2])]) * dt * 10
            q = _quat((0, 0, 1), yaw, -0.15, 0.12 * math.sin(7 * t + fase[4]))
            fold = 0.0
        else:
            q0, k, q1, ts, varighed, naeste = rute
            u = min(1.0, (t - ts) / varighed)
            s = u * u * (3 - 2 * u)
            p = (1 - s) ** 2 * q0 + 2 * (1 - s) * s * k + s * s * q1
            ds = 2 * (1 - s) * (k - q0) + 2 * s * (q1 - k)
            p = p + np.array([0.0025 * math.sin(23 * t + fase[0]), 0.0025 * math.sin(19 * t + fase[1]), 0.002 * math.sin(29 * t + fase[2])]) * min(1, 4 * u * (1 - u) + 0.2)
            if np.linalg.norm(ds[:2]) > 1e-4:
                yaw = gg_liv._glat_vinkel(yaw, math.atan2(ds[1], ds[0]), 0.12)
            q = _quat((0, 0, 1), yaw, -0.14, 0.15 * math.sin(7 * t + fase[3]))
            fold = 0.0
            if u >= 1.0:
                if naeste[0] == "saml":
                    tilst, blomst, til, phi = "saml", naeste[1], naeste[2], naeste[3]
                    omega = rng.choice([-1, 1]) * rng.uniform(0.7, 1.1)
                else:
                    tilst, til = "svaev", naeste[2]
        T.append(t)
        P.append(np.array(p))
        Q.append(tuple(q))
        S.append(fold)
        t += dt
    return np.array(T), np.array(P), _kontinuerlig(Q), np.array(S)


def bi_manus(rng, blomster, start, t0, t1):
    trin = [("saml", start, t0 + rng.uniform(0.6, 2.4))]
    t, b = trin[0][2], start
    while t < t1:
        afst = np.array([np.linalg.norm(c["land"] - b["land"]) for c in blomster])
        naer = np.where((afst > 0.08) & (afst < 0.5))[0]
        nb = blomster[naer[rng.integers(len(naer))]] if len(naer) else blomster[rng.integers(len(blomster))]
        var = 0.35 + 0.8 * np.linalg.norm(nb["land"] - b["land"])
        til = t + var + rng.uniform(0.8, 2.4)
        trin.append(("hop", nb, var, til))
        t, b = til, nb
    return trin


def sommerfugl_manus(rng, blomster, start, t0, t1, omr):
    trin = [("sid", start, t0 + rng.uniform(0.3, 2.0))]
    t = trin[0][2]
    while t < t1:
        x0, y0, x1, y1 = omr
        trin.append(("flyv", np.array([rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(0.9, 1.5)])))
        nb = blomster[rng.integers(len(blomster))]
        t += rng.uniform(2.5, 4.0)
        trin.append(("land", nb, t + rng.uniform(1.0, 3.0)))
        t += 3.0
    return trin


def skriv_sommerfugl(rod, vinger, T, P, Q, V):
    f = 1 + T * FPS
    gg_liv.skriv(rod, "location", f, P)
    gg_liv.skriv(rod, "rotation_quaternion", f, Q)
    nul = np.zeros_like(V)
    gg_liv.skriv(vinger[0], "rotation_euler", f, np.c_[V, nul, nul])
    gg_liv.skriv(vinger[1], "rotation_euler", f, np.c_[-V, nul, nul])


def skriv_humlebi(rod, foldet, sloer, T, P, Q, S):
    f = 1 + T * FPS
    gg_liv.skriv(rod, "location", f, P)
    gg_liv.skriv(rod, "rotation_quaternion", f, Q)
    gg_liv.skriv(foldet, "scale", f, np.c_[S, S, S])
    gg_liv.skriv(sloer, "scale", f, np.c_[1 - S, 1 - S, 1 - S])


# --- Kamera og opsætning ------------------------------------------------------------------------------------
KAMERA_RETNING = np.array([-0.28, -0.80, 0.60])     # fra blomsten mod kameraet: ud på plænen mod syd, lidt oppe
KAMERA_AFSTAND = 0.55
BRAENDVIDDE = 85.0
BLAENDE = 8.0
LETTER = 3.2           # sekunder inde i klippet, hvor takvingen letter
FOKUS_SKIFT = (3.35, 4.15)


def _skjult(c, maal, blomster, undtag, r=0.045):
    """Står der et andet blomsterhoved mellem kameraet og maal?"""
    d = maal - c
    L = np.linalg.norm(d)
    for b in blomster:
        if b is undtag:
            continue
        w = b["land"] - c
        s = (w @ d) / L
        if 0.05 < s < L - 0.03 and np.linalg.norm(w - d * s / L) < r:
            return True
    return False


def _i_billedet(c, retning, p, halv_b=0.20, halv_h=0.12):
    d = p - c
    z = d @ retning
    if z <= 0:
        return False
    R = ramme(retning)
    return abs(d @ R[0]) / z < halv_b and abs(d @ R[1]) / z < halv_h


def vaelg_helte(blomster):
    """H1: solhatten, takvingen sidder på. H2 og H3: blomsterne, humlebien samler på (tæt ved samme fokusafstand)."""
    kr = KAMERA_RETNING / np.linalg.norm(KAMERA_RETNING)
    kand = sorted((b for b in blomster if b["type"] == "solhat" and 0.78 < b["land"][2] < 0.97),
                  key=lambda b: np.linalg.norm(b["land"][:2] - np.array(HELT_OMRAADE)))
    for h1 in kand[:25]:
        c = h1["land"] + kr * KAMERA_AFSTAND
        if h1["akse"] @ kr < 0.35 or _skjult(c, h1["land"], blomster, h1):
            continue
        retn = (h1["land"] - c) / KAMERA_AFSTAND

        def god(b, ref, a0, a1, foran=0.15):
            dist_c = np.linalg.norm(b["land"] - c)
            return (b is not h1 and b is not ref and a0 < np.linalg.norm(b["land"] - ref["land"]) < a1
                    and abs(dist_c - KAMERA_AFSTAND - 0.04) < foran and b["akse"] @ (c - b["land"]) / dist_c > 0.1
                    and _i_billedet(c, retn, b["land"], 0.19, 0.105) and not _skjult(c, b["land"], blomster, b))
        for h2 in sorted(blomster, key=lambda b: abs(np.linalg.norm(b["land"] - h1["land"]) - 0.14)):
            if h2["type"] == "marguerit" or not god(h2, h1, 0.08, 0.25):
                continue
            h3s = [b for b in blomster if god(b, h2, 0.07, 0.22) and np.linalg.norm(b["land"] - h1["land"]) > 0.07]
            if h3s:
                h3 = min(h3s, key=lambda b: abs(np.linalg.norm(b["land"] - h2["land"]) - 0.12))
                return h1, h2, h3, c
    raise SystemExit("Nærbillede: fandt ingen solhat med frit udsyn til kameraet")


def _blid(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _glat(P, n):
    """Glidende gennemsnit over n punkter (til fokus, så det ikke ryster)."""
    if n <= 1:
        return P
    k = np.ones(n) / n
    pad = np.pad(P, ((n // 2, n - 1 - n // 2), (0, 0)), mode="edge")
    return np.stack([np.convolve(pad[:, j], k, mode="valid") for j in range(P.shape[1])], axis=1)


def kamera(sc, coll, c0, h1, h2, h3, bi_T, bi_P, t0, t1):
    cam = bpy.data.cameras.new("Naerkamera")
    cam.lens = BRAENDVIDDE
    cam.sensor_width = 36
    cam.clip_start = 0.01
    cam.clip_end = 400
    cam.dof.use_dof = True
    cam.dof.aperture_fstop = BLAENDE
    cam.dof.aperture_blades = 7
    ob = bpy.data.objects.new("Naerkamera", cam)
    coll.objects.link(ob)
    sc.camera = ob
    maal = bpy.data.objects.new("Naerkamera_maal", None)
    fokus = bpy.data.objects.new("Naerkamera_fokus", None)
    for o in (maal, fokus):
        coll.objects.link(o)
    tt = ob.constraints.new("TRACK_TO")
    tt.target = maal
    tt.track_axis = "TRACK_NEGATIVE_Z"
    tt.up_axis = "UP_Y"
    cam.dof.focus_object = fokus
    retn = h1["land"] - c0
    retn /= np.linalg.norm(retn)
    hojre = np.cross(retn, [0, 0, 1])
    hojre /= np.linalg.norm(hojre)
    T = np.arange(t0, t1 + 1e-9, 1 / FPS)
    bi_glat = _glat(bi_P, 31)
    bi_rolig = _glat(bi_P, 121)
    Pc, Pm, Pf = [], [], []
    for t in T:
        e = _blid((t - t0) / (t1 - t0))
        Pc.append(c0 + hojre * 0.09 * e + retn * 0.05 * e)
        e2 = _blid((t - t0 - LETTER + 0.2) / 2.2)
        bi = np.array([np.interp(t, bi_T, bi_glat[:, j]) for j in range(3)])
        bi_r = np.array([np.interp(t, bi_T, bi_rolig[:, j]) for j in range(3)])
        Pm.append((0.62 * h1["land"] + 0.38 * h2["land"]) * (1 - e2) + bi_r * e2)
        e3 = _blid((t - t0 - FOKUS_SKIFT[0]) / (FOKUS_SKIFT[1] - FOKUS_SKIFT[0]))
        Pf.append(_vind(h1, t) * (1 - e3) + bi * e3)
    f = 1 + T * FPS
    gg_liv.skriv(ob, "location", f, np.array(Pc))
    gg_liv.skriv(maal, "location", f, np.array(Pm))
    gg_liv.skriv(fokus, "location", f, np.array(Pf))
    return ob


def daemp_vind(amp, tempo):
    """Skalér alle Vind-modifiers: amplitude og sitren med amp, tempo med tempo."""
    for ob in bpy.data.objects:
        mod = ob.modifiers.get("Vind")
        if not mod:
            continue
        for sk in mod.node_group.interface.items_tree:
            if sk.item_type == "SOCKET" and sk.in_out == "INPUT" and sk.name in ("Amplitude", "Flagren", "Tempo"):
                mod[sk.identifier] = mod[sk.identifier] * (tempo if sk.name == "Tempo" else amp)


def opsaet(sc, fra=FRA, til=TIL, frø=3):
    """Byg nærbilledet i den åbne Grid 65-scene: vind, detaljeret bed, insekter, kamera og render-indstillinger."""
    rng = np.random.default_rng(frø)
    par = gg_liv.plante_vind()
    daemp_vind(VIND_AMP, VIND_TEMPO)
    gg_liv.graes_vind(styrke=0.13 * VIND_AMP * 1.5, tempo=2.0 * VIND_TEMPO)
    print(f"Vind på {len(par)} planteobjekter og græsplænen")
    coll = bpy.data.collections.new("Naerbillede")
    sc.collection.children.link(coll)
    ryd_bed()
    blomster = staudebed(coll, rng)
    h1, h2, h3, c0 = vaelg_helte(blomster)
    t0, t1 = (fra - 1) / FPS, (til - 1) / FPS
    tl = t0 + LETTER
    print("Nærbillede: solhat", np.round(h1["land"], 3), "bi på", np.round(h2["land"], 3), "->", np.round(h3["land"], 3),
          "kamera", np.round(c0, 3))
    retn = (h1["land"] - c0) / KAMERA_AFSTAND
    hojre = np.cross(retn, [0, 0, 1])
    hojre /= np.linalg.norm(hojre)
    # takvingen: sidder og soler sig på solhatten, letter og flagrer væk ind i baggrunden
    rod, vinger = ny_sommerfugl_naer("takvinge_helt", "takvinge", coll, rng)
    op = np.array([0.0, 0.0, 1.0])
    bort = np.array([retn[0], retn[1], 0.0]) / np.linalg.norm(retn[:2])     # vandret, væk fra kameraet
    lette = [("sid", h1, tl),
             ("flyv", h1["land"] + op * 0.05, 0.25),                                 # løfter sig fra blomsten
             ("flyv", h1["land"] + op * 0.06 + bort * 0.22 + hojre * 0.08, 0.32),    # flagrer bagud, væk fra kameraet
             ("flyv", h1["land"] + op * 0.02 + bort * 0.70 + hojre * 0.22, 0.50),    # lavt ind over bedet i baggrunden
             ("flyv", h1["land"] + op * 0.15 + bort * 2.0 + hojre * 0.50)]
    skriv_sommerfugl(rod, vinger, *sim_sommerfugl(rng, "takvinge", lette, t0, t1))
    # humlebien: samler på H2, hopper til H3
    rod, foldet, sloer = ny_humlebi_naer("humlebi_helt", coll)
    bi_T, bi_P, bi_Q, bi_S = sim_humlebi(rng, [("saml", h2, t0 + 4.3), ("hop", h3, 0.65, t1 + 5)], t0, t1, se_fra=retn)
    skriv_humlebi(rod, foldet, sloer, bi_T, bi_P, bi_Q, bi_S)
    # baggrund: blomster 0,25-1,6 m bag solhatten
    bag = [b for b in blomster if 0.25 < (b["land"] - h1["land"]) @ retn < 1.6 and b is not h2 and b is not h3]
    # en kålsommerfugl, der kommer ind fra højre og lander i baggrunden
    kaal_land = min(bag, key=lambda b: abs((b["land"] - h1["land"]) @ retn - 0.6) + abs((b["land"] - h1["land"]) @ hojre - 0.05))
    rod, vinger = ny_sommerfugl_naer("kaalsommerfugl_bag", "kaalsommerfugl", coll, rng)
    start = h1["land"] + retn * 0.7 + hojre * 0.9 + np.array([0, 0, 0.25])
    skriv_sommerfugl(rod, vinger, *sim_sommerfugl(rng, "kaalsommerfugl", [("start", start, -hojre * 0.5),
                                                                            ("flyv", h1["land"] + retn * 0.5 + np.array([0, 0, 0.18])),
                                                                            ("land", kaal_land, t1 + 5)], t0, t1))
    # en citronsommerfugl langt ude, der flagrer forbi
    rod, vinger = ny_sommerfugl_naer("citron_bag", "citronsommerfugl", coll, rng)
    a = h1["land"] + retn * 1.6 - hojre * 1.2 + np.array([0, 0, 0.35])
    skriv_sommerfugl(rod, vinger, *sim_sommerfugl(rng, "citronsommerfugl", [("start", a, hojre * 0.4),
                                                                              ("flyv", a + hojre * 1.2 + np.array([0, 0, 0.1])),
                                                                              ("flyv", a + hojre * 2.6 - retn * 0.3)], t0, t1))
    # flere humlebier i baggrunden; én flyver ind og lander lidt efter starten
    for k in range(4):
        b0 = bag[rng.integers(len(bag))]
        rod, foldet, sloer = ny_humlebi_naer(f"humlebi_bag{k}", coll)
        skriv_humlebi(rod, foldet, sloer, *sim_humlebi(rng, bi_manus(rng, bag, b0, t0, t1), t0, t1))
    rod, foldet, sloer = ny_humlebi_naer("humlebi_ind", coll)
    b_ind = min(bag, key=lambda b: abs((b["land"] - h1["land"]) @ retn - 0.35) + abs((b["land"] - h1["land"]) @ hojre + 0.12))
    skriv_humlebi(rod, foldet, sloer, *sim_humlebi(rng, [("start", b_ind["land"] + hojre * 0.6 + np.array([0, 0, 0.15])),
                                                         ("hop", b_ind, 1.1, t1 + 5)], t0, t1))
    kamera(sc, coll, c0, h1, h2, h3, bi_T, bi_P, t0, t1)
    sc.frame_start, sc.frame_end = fra, til
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    print(f"Nærbillede: billede {fra}-{til}, {BRAENDVIDDE:.0f} mm, f/{BLAENDE}")
    return coll
