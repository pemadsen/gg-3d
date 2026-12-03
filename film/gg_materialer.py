"""Materialer (Cycles, procedurale - ingen eksterne teksturer)."""
import bpy

# --- Materialer ---------------------------------------------------------------------
class NT:
    """Lille hjælper til at bygge shader-træer."""

    def __init__(self, mat):
        self.t = mat.node_tree
        self.n = self.t.nodes
        self.l = self.t.links
        self.n.clear()
        self.out = self.n.new("ShaderNodeOutputMaterial")

    def node(self, typ, **kw):
        nd = self.n.new(typ)
        for k, v in kw.items():
            if k in nd.inputs and not hasattr(type(nd), k):
                nd.inputs[k].default_value = v
            else:
                setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.l.new(a, b)

    def bsdf(self, **kw):
        b = self.node("ShaderNodeBsdfPrincipled")
        for k, v in kw.items():
            b.inputs[k].default_value = v
        return b

    def coord(self, typ="Object", skala=(1, 1, 1)):
        tc = self.node("ShaderNodeTexCoord")
        mp = self.node("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = skala
        self.link(tc.outputs[typ], mp.inputs["Vector"])
        return mp.outputs["Vector"]

    def noise(self, vec, scale, detail=4.0, rough=0.55):
        nz = self.node("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = detail
        nz.inputs["Roughness"].default_value = rough
        self.link(vec, nz.inputs["Vector"])
        return nz

    def ramp(self, fac, farver):
        r = self.node("ShaderNodeValToRGB")
        el = r.color_ramp.elements
        for i, (pos, col) in enumerate(farver):
            e = el[i] if i < len(el) else el.new(pos)
            e.position = pos
            e.color = (*col, 1) if len(col) == 3 else col
        self.link(fac, r.inputs["Fac"])
        return r

    def bump(self, h, styrke, afstand=0.002, normal=None):
        b = self.node("ShaderNodeBump")
        b.inputs["Strength"].default_value = styrke
        b.inputs["Distance"].default_value = afstand
        self.link(h, b.inputs["Height"])
        if normal is not None:
            self.link(normal, b.inputs["Normal"])
        return b

    def mix(self, a, b, fac, blend="MIX"):
        m = self.node("ShaderNodeMix")
        m.data_type = "RGBA"
        m.blend_type = blend
        if isinstance(fac, (int, float)):
            m.inputs[0].default_value = fac
        else:
            self.link(fac, m.inputs[0])
        for sock, v in ((m.inputs[6], a), (m.inputs[7], b)):
            if isinstance(v, tuple):
                sock.default_value = (*v, 1) if len(v) == 3 else v
            else:
                self.link(v, sock)
        return m.outputs[2]

    def ud(self, shader):
        self.link(shader, self.out.inputs["Surface"])


def srgb(h):
    """hex -> lineær RGB"""
    c = [(h >> 16 & 255) / 255, (h >> 8 & 255) / 255, (h & 255) / 255]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def nyt_mat(navn):
    m = bpy.data.materials.new(navn)
    m.use_nodes = True
    return m, NT(m)


def mat_corten():
    m, t = nyt_mat("Corten")
    v = t.coord("Object")
    grov = t.noise(v, 6.0, 8, 0.6)
    fin = t.noise(v, 90.0, 6, 0.7)
    pletter = t.noise(v, 2.2, 3, 0.5)
    # rustpatina: mørk brun -> orange, pletvis lysere
    base = t.ramp(grov.outputs["Fac"], [(0.30, srgb(0x3d1a0b)), (0.52, srgb(0x6e3317)), (0.72, srgb(0x9a4a22))])
    lys = t.ramp(pletter.outputs["Fac"], [(0.45, (0, 0, 0)), (0.75, (1, 1, 1))])
    farve = t.mix(base.outputs["Color"], srgb(0xa8582a), lys.outputs["Color"])
    fin_r = t.ramp(fin.outputs["Fac"], [(0.35, (0.75, 0.75, 0.75)), (0.65, (1.25, 1.25, 1.25))])
    farve = t.mix(farve, fin_r.outputs["Color"], fin.outputs["Fac"], "MULTIPLY")
    b = t.bsdf(**{"Metallic": 0.25, "Roughness": 0.88})
    t.link(farve, b.inputs["Base Color"])
    rough = t.ramp(fin.outputs["Fac"], [(0.3, (0.78, 0.78, 0.78)), (0.7, (0.95, 0.95, 0.95))])
    t.link(rough.outputs["Color"], b.inputs["Roughness"])
    bevel = t.node("ShaderNodeBevel")
    bevel.inputs["Radius"].default_value = 0.004
    bevel.samples = 6
    bu = t.bump(fin.outputs["Fac"], 0.25, 0.002, bevel.outputs["Normal"])
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_bambus():
    """Bambusterrasse: brædder langs X, ca. 140 mm brede med fuger."""
    m, t = nyt_mat("Bambus")
    tc = t.node("ShaderNodeTexCoord")
    sep = t.node("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], sep.inputs["Vector"])
    # fuger: brædder på tværs af Y
    bredde = 0.145
    mod = t.node("ShaderNodeMath", operation="DIVIDE")
    mod.inputs[1].default_value = bredde
    t.link(sep.outputs["Y"], mod.inputs[0])
    frac = t.node("ShaderNodeMath", operation="FRACT")
    t.link(mod.outputs[0], frac.inputs[0])
    fuge = t.node("ShaderNodeMapRange")
    fuge.inputs["From Min"].default_value = 0.0
    fuge.inputs["From Max"].default_value = 0.035
    t.link(frac.outputs[0], fuge.inputs["Value"])
    fl = t.node("ShaderNodeMath", operation="FLOOR")
    t.link(mod.outputs[0], fl.inputs[0])
    # tilfældig tone pr. bræt
    hv = t.node("ShaderNodeTexWhiteNoise")
    hv.noise_dimensions = "1D"
    t.link(fl.outputs[0], hv.inputs["W"])
    # årer: strakt støj langs X
    v = t.coord("Object", (2.0, 60.0, 60.0))
    aare = t.noise(v, 3.0, 6, 0.65)
    knaster = t.coord("Object", (1.0, 1.0, 1.0))
    knast = t.noise(knaster, 4.0, 2, 0.5)
    base = t.ramp(aare.outputs["Fac"], [(0.3, srgb(0x8a5a30)), (0.55, srgb(0xb48452)), (0.8, srgb(0xc99a65))])
    tone = t.ramp(hv.outputs["Value"], [(0.0, (0.78, 0.74, 0.70)), (1.0, (1.08, 1.04, 1.0))])
    farve = t.mix(base.outputs["Color"], tone.outputs["Color"], 1.0, "MULTIPLY")
    knr = t.ramp(knast.outputs["Fac"], [(0.62, (1, 1, 1)), (0.7, (0.86, 0.82, 0.8))])
    farve = t.mix(farve, knr.outputs["Color"], 1.0, "MULTIPLY")
    fugefarve = t.mix(srgb(0x1c120a), farve, fuge.outputs["Result"])
    b = t.bsdf(**{"Roughness": 0.5, "Specular IOR Level": 0.45})
    t.link(fugefarve, b.inputs["Base Color"])
    h = t.node("ShaderNodeMath", operation="ADD")
    t.link(fuge.outputs["Result"], h.inputs[0])
    hh = t.node("ShaderNodeMath", operation="MULTIPLY")
    hh.inputs[1].default_value = 0.08
    t.link(aare.outputs["Fac"], hh.inputs[0])
    t.link(hh.outputs[0], h.inputs[1])
    bu = t.bump(h.outputs[0], 0.6, 0.003)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    rr = t.ramp(aare.outputs["Fac"], [(0.3, (0.42, 0.42, 0.42)), (0.8, (0.6, 0.6, 0.6))])
    t.link(rr.outputs["Color"], b.inputs["Roughness"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_beklaedning(navn="Beklaedning", lys=1.0):
    """Lodrette brædder à 100 mm (kabiner og teknikskabe). x+y gør, at fugerne virker på alle facader."""
    m, t = nyt_mat(navn)
    tc = t.node("ShaderNodeTexCoord")
    sep = t.node("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], sep.inputs["Vector"])
    add = t.node("ShaderNodeMath", operation="ADD")
    t.link(sep.outputs["X"], add.inputs[0])
    t.link(sep.outputs["Y"], add.inputs[1])
    div = t.node("ShaderNodeMath", operation="DIVIDE")
    div.inputs[1].default_value = 0.1
    t.link(add.outputs[0], div.inputs[0])
    frac = t.node("ShaderNodeMath", operation="FRACT")
    t.link(div.outputs[0], frac.inputs[0])
    fuge = t.node("ShaderNodeMapRange")
    fuge.inputs["From Min"].default_value = 0.0
    fuge.inputs["From Max"].default_value = 0.05
    t.link(frac.outputs[0], fuge.inputs["Value"])
    fl = t.node("ShaderNodeMath", operation="FLOOR")
    t.link(div.outputs[0], fl.inputs[0])
    hv = t.node("ShaderNodeTexWhiteNoise")
    hv.noise_dimensions = "1D"
    t.link(fl.outputs[0], hv.inputs["W"])
    v = t.coord("Object", (40.0, 40.0, 1.5))
    aare = t.noise(v, 4.0, 6, 0.6)
    k = lys
    base = t.ramp(aare.outputs["Fac"], [(0.3, tuple(c * k for c in srgb(0x6e4a2c))), (0.6, tuple(c * k for c in srgb(0x8f6640))),
                                        (0.85, tuple(c * k for c in srgb(0xa47a50)))])
    tone = t.ramp(hv.outputs["Value"], [(0.0, (0.8, 0.78, 0.76)), (1.0, (1.1, 1.06, 1.02))])
    farve = t.mix(base.outputs["Color"], tone.outputs["Color"], 1.0, "MULTIPLY")
    farve = t.mix(srgb(0x140c06), farve, fuge.outputs["Result"])
    b = t.bsdf(**{"Roughness": 0.72})
    t.link(farve, b.inputs["Base Color"])
    bu = t.bump(fuge.outputs["Result"], 0.7, 0.004)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_solpanel():
    """Sort monokrystallinsk panel med celler ca. 158 mm, tynde sølvlinjer (busbars) og glasoverflade."""
    m, t = nyt_mat("Solpanel")
    tc = t.node("ShaderNodeTexCoord")
    sep = t.node("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], sep.inputs["Vector"])

    def gitter(akse, celle, linje):
        d = t.node("ShaderNodeMath", operation="DIVIDE")
        d.inputs[1].default_value = celle
        t.link(sep.outputs[akse], d.inputs[0])
        f = t.node("ShaderNodeMath", operation="PINGPONG")
        f.inputs[1].default_value = 0.5
        t.link(d.outputs[0], f.inputs[0])
        s = t.node("ShaderNodeMath", operation="LESS_THAN")
        s.inputs[1].default_value = linje
        t.link(f.outputs[0], s.inputs[0])
        return s.outputs[0]

    gx = gitter("X", 0.158, 0.012)
    gy = gitter("Y", 0.158, 0.012)
    mx = t.node("ShaderNodeMath", operation="MAXIMUM")
    t.link(gx, mx.inputs[0])
    t.link(gy, mx.inputs[1])
    bus = gitter("X", 0.0395, 0.012)
    busy = t.node("ShaderNodeMath", operation="MULTIPLY")
    busy.inputs[1].default_value = 0.35
    t.link(bus, busy.inputs[0])
    celle = t.mix(srgb(0x07090e), srgb(0x2b3038), mx.outputs[0])
    celle = t.mix(celle, srgb(0x6f757c), busy.outputs[0])
    v = t.coord("Object")
    nz = t.noise(v, 30.0, 3, 0.5)
    b = t.bsdf(**{"Metallic": 0.0, "Roughness": 0.35, "Coat Weight": 1.0, "Coat Roughness": 0.06, "Coat IOR": 1.5,
                  "Specular IOR Level": 0.3})
    t.link(celle, b.inputs["Base Color"])
    rr = t.ramp(nz.outputs["Fac"], [(0.3, (0.28, 0.28, 0.28)), (0.7, (0.4, 0.4, 0.4))])
    t.link(rr.outputs["Color"], b.inputs["Roughness"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_metal(navn, farve, rough, metal=1.0, anis=0.0):
    m, t = nyt_mat(navn)
    v = t.coord("Object", (1, 1, 1))
    nz = t.noise(v, 120.0, 4, 0.6)
    b = t.bsdf(**{"Base Color": (*farve, 1), "Metallic": metal, "Roughness": rough, "Anisotropic": anis})
    rr = t.ramp(nz.outputs["Fac"], [(0.3, (rough * 0.85,) * 3), (0.7, (rough * 1.15,) * 3)])
    t.link(rr.outputs["Color"], b.inputs["Roughness"])
    bevel = t.node("ShaderNodeBevel")
    bevel.inputs["Radius"].default_value = 0.002
    bevel.samples = 4
    t.link(bevel.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_glas():
    """
    Glas: rigtigt glas for kameraet, men gennemsigtigt for skygge- og diffuse stråler, så sol og
    himmellys falder ind i Sanctuary og Grow Core (Cycles har ellers brug for kaustik til det).
    """
    m, t = nyt_mat("Glas")
    b = t.bsdf(**{"Base Color": (0.93, 0.97, 0.96, 1), "Roughness": 0.0, "Transmission Weight": 1.0, "IOR": 1.52})
    tr = t.node("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (0.9, 0.93, 0.92, 1)
    lp = t.node("ShaderNodeLightPath")
    mx = t.node("ShaderNodeMath", operation="MAXIMUM")
    t.link(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    t.link(lp.outputs["Is Diffuse Ray"], mx.inputs[1])
    ms = t.node("ShaderNodeMixShader")
    t.link(mx.outputs[0], ms.inputs[0])
    t.link(b.outputs["BSDF"], ms.inputs[1])
    t.link(tr.outputs["BSDF"], ms.inputs[2])
    t.ud(ms.outputs["Shader"])
    return m


def mat_simpel(navn, farve, rough, **kw):
    m, t = nyt_mat(navn)
    b = t.bsdf(**{"Base Color": (*farve, 1), "Roughness": rough, **kw})
    t.ud(b.outputs["BSDF"])
    return m


def mat_jord():
    m, t = nyt_mat("Jord")
    v = t.coord("Object")
    nz = t.noise(v, 40.0, 8, 0.7)
    f = t.ramp(nz.outputs["Fac"], [(0.3, srgb(0x1e140c)), (0.7, srgb(0x3b2a1c))])
    b = t.bsdf(**{"Roughness": 1.0})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    bu = t.bump(nz.outputs["Fac"], 0.8, 0.01)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_blad(navn, farver, seed=0):
    """Bladmateriale med farvevariation pr. blad (objektets/instansens random) og gennemskin."""
    m, t = nyt_mat(navn)
    oi = t.node("ShaderNodeObjectInfo")
    attr = t.node("ShaderNodeAttribute")
    attr.attribute_name = "bladvar"
    add = t.node("ShaderNodeMath", operation="ADD")
    t.link(oi.outputs["Random"], add.inputs[0])
    t.link(attr.outputs["Fac"], add.inputs[1])
    fr = t.node("ShaderNodeMath", operation="FRACT")
    t.link(add.outputs[0], fr.inputs[0])
    f = t.ramp(fr.outputs[0], [(i / max(1, len(farver) - 1), c) for i, c in enumerate(farver)])
    b = t.bsdf(**{"Roughness": 0.55, "Specular IOR Level": 0.35})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    tr = t.node("ShaderNodeBsdfTranslucent")
    t.link(f.outputs["Color"], tr.inputs["Color"])
    mixs = t.node("ShaderNodeMixShader")
    mixs.inputs[0].default_value = 0.3
    t.link(b.outputs["BSDF"], mixs.inputs[1])
    t.link(tr.outputs["BSDF"], mixs.inputs[2])
    t.ud(mixs.outputs["Shader"])
    return m


def mat_stof(navn, farve):
    m, t = nyt_mat(navn)
    v = t.coord("Object")
    nz = t.noise(v, 400.0, 2, 0.5)
    f = t.ramp(nz.outputs["Fac"], [(0.3, tuple(c * 0.9 for c in farve)), (0.7, tuple(min(1, c * 1.05) for c in farve))])
    b = t.bsdf(**{"Roughness": 0.95, "Sheen Weight": 0.6, "Sheen Roughness": 0.4})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    bu = t.bump(nz.outputs["Fac"], 0.3, 0.002)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_teak():
    m, t = nyt_mat("Teak")
    v = t.coord("Object", (1.0, 25.0, 25.0))
    nz = t.noise(v, 3.0, 6, 0.6)
    f = t.ramp(nz.outputs["Fac"], [(0.3, srgb(0x6b4a30)), (0.6, srgb(0x8f6845)), (0.85, srgb(0xa07a55))])
    b = t.bsdf(**{"Roughness": 0.6})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_graes():
    """Græsplæne (jordplanet) med pletvis variation; græsstrå oven på bruger 'Graesstraa'."""
    m, t = nyt_mat("Graesplaene")
    v = t.coord("Object")
    stor = t.noise(v, 0.08, 4, 0.6)
    mellem = t.noise(v, 1.5, 6, 0.6)
    fin = t.noise(v, 60.0, 4, 0.7)
    a = t.ramp(stor.outputs["Fac"], [(0.35, srgb(0x2e4219)), (0.55, srgb(0x3d5722)), (0.7, srgb(0x4f6328))])
    b_ = t.ramp(mellem.outputs["Fac"], [(0.4, (0.8, 0.8, 0.8)), (0.65, (1.1, 1.1, 1.05))])
    farve = t.mix(a.outputs["Color"], b_.outputs["Color"], 1.0, "MULTIPLY")
    c = t.ramp(fin.outputs["Fac"], [(0.3, (0.7, 0.7, 0.7)), (0.7, (1.15, 1.15, 1.1))])
    farve = t.mix(farve, c.outputs["Color"], 1.0, "MULTIPLY")
    b = t.bsdf(**{"Roughness": 0.9})
    t.link(farve, b.inputs["Base Color"])
    bu = t.bump(fin.outputs["Fac"], 0.5, 0.01)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_graesstraa():
    """Græsstrå: farve pr. strå (attribut) og pletvis variation efter position - ikke pr. felt."""
    m, t = nyt_mat("Graesstraa")
    attr = t.node("ShaderNodeAttribute")
    attr.attribute_name = "bladvar"
    f = t.ramp(attr.outputs["Fac"], [(0.0, srgb(0x35501c)), (0.4, srgb(0x4a6a24)), (0.75, srgb(0x5e7d2c)), (1.0, srgb(0x75873a))])
    geo = t.node("ShaderNodeNewGeometry")          # verdensposition: samme pletter på tværs af felterne
    nz = t.node("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.12
    nz.inputs["Detail"].default_value = 3.0
    t.link(geo.outputs["Position"], nz.inputs["Vector"])
    pl = t.ramp(nz.outputs["Fac"], [(0.35, (0.85, 0.88, 0.8)), (0.65, (1.1, 1.08, 1.0))])
    farve = t.mix(f.outputs["Color"], pl.outputs["Color"], 1.0, "MULTIPLY")
    gen = t.node("ShaderNodeAttribute")
    gen.attribute_name = "hoejde"
    spids_f = t.node("ShaderNodeMath", operation="MULTIPLY")
    spids_f.inputs[1].default_value = 0.3
    t.link(gen.outputs["Fac"], spids_f.inputs[0])
    spids = t.mix(farve, srgb(0x8c9450), spids_f.outputs[0])
    # mørkere ved roden (selvskygge i tæt græs)
    rod = t.ramp(gen.outputs["Fac"], [(0.0, (0.35, 0.35, 0.35)), (0.5, (1, 1, 1))])
    spids = t.mix(spids, rod.outputs["Color"], 1.0, "MULTIPLY")
    b = t.bsdf(**{"Roughness": 0.5, "Specular IOR Level": 0.4})
    t.link(spids, b.inputs["Base Color"])
    tr = t.node("ShaderNodeBsdfTranslucent")
    t.link(spids, tr.inputs["Color"])
    mixs = t.node("ShaderNodeMixShader")
    mixs.inputs[0].default_value = 0.3
    t.link(b.outputs["BSDF"], mixs.inputs[1])
    t.link(tr.outputs["BSDF"], mixs.inputs[2])
    t.ud(mixs.outputs["Shader"])
    return m


def mat_bark_birk():
    m, t = nyt_mat("Birkebark")
    v = t.coord("Object", (6.0, 6.0, 1.0))
    pl = t.noise(v, 3.0, 3, 0.5)
    v2 = t.coord("Object", (2.0, 2.0, 25.0))
    st = t.noise(v2, 2.0, 2, 0.5)
    hv = t.ramp(pl.outputs["Fac"], [(0.4, srgb(0xe8e4da)), (0.6, srgb(0xd0cbbf))])
    sort = t.ramp(st.outputs["Fac"], [(0.62, (1, 1, 1)), (0.68, (0.08, 0.08, 0.08))])
    farve = t.mix(hv.outputs["Color"], sort.outputs["Color"], 1.0, "MULTIPLY")
    b = t.bsdf(**{"Roughness": 0.75})
    t.link(farve, b.inputs["Base Color"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_tilfaeldig_farve(navn, farver, rough=0.6, **kw):
    """Farve vælges pr. objekt (Object Info > Random) - fx bøger, puder, blomster."""
    m, t = nyt_mat(navn)
    oi = t.node("ShaderNodeObjectInfo")
    f = t.ramp(oi.outputs["Random"], [(i / max(1, len(farver) - 1), c) for i, c in enumerate(farver)])
    f.color_ramp.interpolation = "CONSTANT"
    b = t.bsdf(**{"Roughness": rough, **kw})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_maleri(navn, farver, skala=1.2, seed=0.0):
    """Abstrakt maleri: bløde farvefelter med lærredsstruktur."""
    m, t = nyt_mat(navn)
    v = t.coord("Object", (1, 1, 1))
    nz = t.node("ShaderNodeTexNoise")
    nz.noise_dimensions = "4D"
    nz.inputs["Scale"].default_value = skala
    nz.inputs["Detail"].default_value = 2.0
    nz.inputs["Distortion"].default_value = 1.5
    nz.inputs["W"].default_value = seed
    t.link(v, nz.inputs["Vector"])
    f = t.ramp(nz.outputs["Fac"], [(0.25 + 0.5 * i / max(1, len(farver) - 1), c) for i, c in enumerate(farver)])
    laer = t.noise(t.coord("Object"), 900.0, 2, 0.5)
    lr = t.ramp(laer.outputs["Fac"], [(0.3, (0.9, 0.9, 0.9)), (0.7, (1.05, 1.05, 1.05))])
    farve = t.mix(f.outputs["Color"], lr.outputs["Color"], 1.0, "MULTIPLY")
    b = t.bsdf(**{"Roughness": 0.8})
    t.link(farve, b.inputs["Base Color"])
    bu = t.bump(laer.outputs["Fac"], 0.15, 0.001)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_lampeskaerm(navn="Lampeskaerm", styrke=6.0, farve=(1.0, 0.72, 0.42)):
    """Stofskærm der gløder varmt indefra (lyset selv er en punktlampe)."""
    m, t = nyt_mat(navn)
    b = t.bsdf(**{"Base Color": (0.92, 0.86, 0.76, 1), "Roughness": 0.9, "Emission Color": (*farve, 1),
                  "Emission Strength": styrke * 0.05})
    tr = t.node("ShaderNodeBsdfTranslucent")
    tr.inputs["Color"].default_value = (1.0, 0.85, 0.65, 1)
    mx = t.node("ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.5
    t.link(b.outputs["BSDF"], mx.inputs[1])
    t.link(tr.outputs["BSDF"], mx.inputs[2])
    t.ud(mx.outputs["Shader"])
    return m


def mat_puds(navn="Puds", farve=(0.86, 0.85, 0.82)):
    m, t = nyt_mat(navn)
    v = t.coord("Object")
    nz = t.noise(v, 25.0, 8, 0.7)
    f = t.ramp(nz.outputs["Fac"], [(0.3, tuple(c * 0.95 for c in farve)), (0.7, farve)])
    b = t.bsdf(**{"Roughness": 0.92})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    bu = t.bump(nz.outputs["Fac"], 0.12, 0.002)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_egegulv():
    """Egeplanker ca. 180 mm brede langs Y."""
    m, t = nyt_mat("Egegulv")
    tc = t.node("ShaderNodeTexCoord")
    sep = t.node("ShaderNodeSeparateXYZ")
    t.link(tc.outputs["Object"], sep.inputs["Vector"])
    d = t.node("ShaderNodeMath", operation="DIVIDE")
    d.inputs[1].default_value = 0.18
    t.link(sep.outputs["X"], d.inputs[0])
    fr = t.node("ShaderNodeMath", operation="FRACT")
    t.link(d.outputs[0], fr.inputs[0])
    fu = t.node("ShaderNodeMapRange")
    fu.inputs["From Max"].default_value = 0.012
    t.link(fr.outputs[0], fu.inputs["Value"])
    fl = t.node("ShaderNodeMath", operation="FLOOR")
    t.link(d.outputs[0], fl.inputs[0])
    wn = t.node("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "1D"
    t.link(fl.outputs[0], wn.inputs["W"])
    a = t.noise(t.coord("Object", (40, 2, 40)), 3.0, 7, 0.65)
    base = t.ramp(a.outputs["Fac"], [(0.3, srgb(0x9c7a55)), (0.6, srgb(0xc29e74)), (0.85, srgb(0xd2b088))])
    tone = t.ramp(wn.outputs["Value"], [(0, (0.85, 0.83, 0.8)), (1, (1.08, 1.05, 1.0))])
    farve = t.mix(base.outputs["Color"], tone.outputs["Color"], 1.0, "MULTIPLY")
    farve = t.mix(srgb(0x3a2a1a), farve, fu.outputs["Result"])
    b = t.bsdf(**{"Roughness": 0.38, "Coat Weight": 0.15, "Coat Roughness": 0.25})
    t.link(farve, b.inputs["Base Color"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_beton(navn="Beton", farve=(0.42, 0.41, 0.39)):
    m, t = nyt_mat(navn)
    v = t.coord("Object")
    nz = t.noise(v, 8.0, 10, 0.65)
    fin = t.noise(v, 200.0, 3, 0.5)
    f = t.ramp(nz.outputs["Fac"], [(0.3, tuple(c * 0.85 for c in farve)), (0.7, tuple(min(1, c * 1.1) for c in farve))])
    b = t.bsdf(**{"Roughness": 0.85})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    bu = t.bump(fin.outputs["Fac"], 0.25, 0.002)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_fliser(navn="Flise", farve=(0.36, 0.35, 0.33), fliser=(0.6, 0.6)):
    """Betonfliser med fuger (Brick Texture) og let variation pr. flise."""
    m, t = nyt_mat(navn)
    v = t.coord("Object")
    br = t.node("ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.006
    br.inputs["Brick Width"].default_value = fliser[0]
    br.inputs["Row Height"].default_value = fliser[1]
    br.inputs["Color1"].default_value = (*[c * 1.05 for c in farve], 1)
    br.inputs["Color2"].default_value = (*[c * 0.9 for c in farve], 1)
    br.inputs["Mortar"].default_value = (0.12, 0.12, 0.11, 1)
    t.link(v, br.inputs["Vector"])
    nz = t.noise(v, 9.0, 10, 0.65)
    fin = t.noise(v, 250.0, 3, 0.5)
    vr = t.ramp(nz.outputs["Fac"], [(0.3, (0.85, 0.85, 0.85)), (0.7, (1.1, 1.1, 1.1))])
    farve_ud = t.mix(br.outputs["Color"], vr.outputs["Color"], 1.0, "MULTIPLY")
    b = t.bsdf(**{"Roughness": 0.85})
    t.link(farve_ud, b.inputs["Base Color"])
    h = t.node("ShaderNodeMath", operation="ADD")
    t.link(br.outputs["Fac"], h.inputs[0])
    hm = t.node("ShaderNodeMath", operation="MULTIPLY")
    hm.inputs[1].default_value = 0.15
    t.link(fin.outputs["Fac"], hm.inputs[0])
    t.link(hm.outputs[0], h.inputs[1])
    inv = t.node("ShaderNodeMath", operation="SUBTRACT")
    inv.inputs[0].default_value = 1.0
    t.link(h.outputs[0], inv.inputs[1])
    bu = t.bump(inv.outputs[0], 0.5, 0.004)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_jute(navn="Jutetaeppe", farve=(0.42, 0.33, 0.22)):
    """Vævet tæppe: fine riller i to retninger, en bort og lidt farvevariation."""
    m, t = nyt_mat(navn)
    v = t.coord("Object")
    w1 = t.node("ShaderNodeTexWave")
    w1.inputs["Scale"].default_value = 90.0
    w1.wave_profile = "SAW"
    t.link(v, w1.inputs["Vector"])
    w2 = t.node("ShaderNodeTexWave")
    w2.inputs["Scale"].default_value = 90.0
    w2.bands_direction = "Y"
    t.link(v, w2.inputs["Vector"])
    vaev = t.node("ShaderNodeMath", operation="MULTIPLY")
    t.link(w1.outputs["Fac"], vaev.inputs[0])
    t.link(w2.outputs["Fac"], vaev.inputs[1])
    nz = t.noise(v, 6.0, 4, 0.5)
    f = t.ramp(nz.outputs["Fac"], [(0.3, tuple(c * 0.85 for c in farve)), (0.7, tuple(min(1, c * 1.15) for c in farve))])
    vr = t.ramp(vaev.outputs[0], [(0.0, (0.75, 0.75, 0.75)), (1.0, (1.1, 1.1, 1.1))])
    farve_ud = t.mix(f.outputs["Color"], vr.outputs["Color"], 1.0, "MULTIPLY")
    b = t.bsdf(**{"Roughness": 1.0, "Sheen Weight": 0.4})
    t.link(farve_ud, b.inputs["Base Color"])
    bu = t.bump(vaev.outputs[0], 0.6, 0.002)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_rattan():
    m, t = nyt_mat("Rattan")
    v = t.coord("Object", (1, 1, 1))
    w1 = t.node("ShaderNodeTexWave")
    w1.inputs["Scale"].default_value = 60.0
    w1.inputs["Distortion"].default_value = 2.0
    t.link(v, w1.inputs["Vector"])
    f = t.ramp(w1.outputs["Fac"], [(0.2, srgb(0x6b4a26)), (0.8, srgb(0xb88a52))])
    b = t.bsdf(**{"Roughness": 0.6})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    bu = t.bump(w1.outputs["Fac"], 0.5, 0.003)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_terracotta():
    m, t = nyt_mat("Terracotta")
    v = t.coord("Object")
    nz = t.noise(v, 30.0, 6, 0.6)
    f = t.ramp(nz.outputs["Fac"], [(0.3, srgb(0x9a5236)), (0.7, srgb(0xb8694a))])
    b = t.bsdf(**{"Roughness": 0.9})
    t.link(f.outputs["Color"], b.inputs["Base Color"])
    t.ud(b.outputs["BSDF"])
    return m


def mat_stearin():
    m, t = nyt_mat("Stearin")
    b = t.bsdf(**{"Base Color": (0.95, 0.92, 0.85, 1), "Roughness": 0.4, "Subsurface Weight": 0.6,
                  "Subsurface Radius": (0.05, 0.03, 0.02), "Subsurface Scale": 0.02})
    t.ud(b.outputs["BSDF"])
    return m


def mat_flamme():
    m, t = nyt_mat("Flamme")
    em = t.node("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.55, 0.18, 1)
    em.inputs["Strength"].default_value = 25.0
    t.ud(em.outputs["Emission"])
    return m


def mat_hus_beklaedning():
    """Mørk, lodret træbeklædning (sortbejdset) til huset."""
    return mat_beklaedning("Hus_beklaedning", 0.28)


def mat_loevmasse(navn, farver):
    """Tæt løv set på afstand (skovbryn, hækkens kerne): farvepletter og kraftig bladstruktur."""
    m, t = nyt_mat(navn)
    v = t.coord("Object")
    stor = t.noise(v, 0.6, 3, 0.5)
    vor = t.node("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 14.0
    t.link(v, vor.inputs["Vector"])
    f = t.ramp(stor.outputs["Fac"], [(0.3 + 0.4 * i / max(1, len(farver) - 1), c) for i, c in enumerate(farver)])
    sk = t.ramp(vor.outputs["Distance"], [(0.0, (1.15, 1.15, 1.1)), (0.6, (0.45, 0.5, 0.4))])
    farve = t.mix(f.outputs["Color"], sk.outputs["Color"], 1.0, "MULTIPLY")
    b = t.bsdf(**{"Roughness": 0.75, "Specular IOR Level": 0.3})
    t.link(farve, b.inputs["Base Color"])
    bu = t.bump(vor.outputs["Distance"], 1.0, 0.06)
    t.link(bu.outputs["Normal"], b.inputs["Normal"])
    t.ud(b.outputs["BSDF"])
    return m


def alle_materialer():
    M = {
        "corten": mat_corten(),
        "bambus": mat_bambus(),
        "panel": mat_solpanel(),
        "aas": mat_metal("Alu_antracit", srgb(0x2a2c2e), 0.38),
        "lamel": mat_metal("Lamel_antracit", srgb(0x2d2f31), 0.32),
        "skrue": mat_metal("Galvaniseret", srgb(0x9aa0a3), 0.42),
        "kabine": mat_beklaedning("Beklaedning_kabine"),
        "techcore": mat_beklaedning("Beklaedning_tech", 0.92),
        "techdoer": mat_metal("Doer_antracit", srgb(0x34373a), 0.5, 0.6),
        "glas": mat_glas(),
        "jord": mat_jord(),
        "plante": mat_blad("Plante", [srgb(0x3e6a26), srgb(0x5b8a33), srgb(0x7a9a3e)]),
        "sokkel": mat_simpel("Sokkel", srgb(0x1a1a1a), 0.85),
        "led": mat_simpel("LED", srgb(0xf2efe8), 0.4, **{"Emission Color": (1.0, 0.75, 0.45, 1), "Emission Strength": 0.0}),
        # omgivelser
        "graes": mat_graes(), "graesstraa": mat_graesstraa(), "bark": mat_bark_birk(),
        "bark_moerk": mat_simpel("Bark_moerk", srgb(0x3a3128), 0.9),
        "birkeblad": mat_blad("Birkeblad", [srgb(0x34501c), srgb(0x4a6824), srgb(0x5c782c), srgb(0x405e20)]),
        "loev": mat_blad("Loev", [srgb(0x263f18), srgb(0x34521f), srgb(0x456226)]),
        "loevmasse": mat_loevmasse("Loevmasse", [srgb(0x24401a), srgb(0x34552a), srgb(0x4a6a2c)]),
        "haekmasse": mat_loevmasse("Haekmasse", [srgb(0x2a4a1c), srgb(0x3c5f26), srgb(0x4f7230)]),
        "busk": mat_blad("Busk", [srgb(0x2f4f1d), srgb(0x456b26), srgb(0x5f7d33)]),
        "bladfrodig": mat_blad("Blad_frodig", [srgb(0x2d5a1e), srgb(0x3f7a26), srgb(0x5c9632), srgb(0x77a83c)]),
        "monstera": mat_blad("Blad_moerk", [srgb(0x1f4318), srgb(0x2b5a1f), srgb(0x3a6b26)]),
        "lavendel_blad": mat_blad("Lavendel_blad", [srgb(0x6f8466), srgb(0x8a9a7e)]),
        "graes_pryd": mat_blad("Prydgraes", [srgb(0x8f9a55), srgb(0xb0a868), srgb(0x7c8a48)]),
        "blomst": mat_blad("Blomster", [srgb(0xe8e2d0), srgb(0xf2d34a), srgb(0xd9476a), srgb(0x8a5ab8),
                                         srgb(0xf08a3c), srgb(0xffffff), srgb(0xc23a3a)]),
        "lavendel": mat_blad("Lavendel", [srgb(0x6a5a9e), srgb(0x7f6ab4), srgb(0x5b4b8a)]),
        "rose": mat_blad("Roser", [srgb(0xe8a0a8), srgb(0xf2c4c0), srgb(0xd4707e)]),
        "tomat": mat_simpel("Tomat", srgb(0xc8261a), 0.25, **{"Coat Weight": 0.4, "Subsurface Weight": 0.1}),
        "tomat_groen": mat_simpel("Tomat_groen", srgb(0x7a9a2a), 0.3),
        # indretning
        "stof": mat_stof("Stof_lys", srgb(0xd8d0c0)), "stof2": mat_stof("Stof_groen", srgb(0x7d8566)),
        "stof_terra": mat_stof("Stof_terra", srgb(0xb0664a)), "stof_okker": mat_stof("Stof_okker", srgb(0xc89a4a)),
        "linned": mat_stof("Linned", srgb(0xece6da)), "uld": mat_stof("Uld_plaid", srgb(0x9c8f7a)),
        "teak": mat_teak(), "taeppe": mat_stof("Taeppe", srgb(0xbdb6a6)),
        "taeppe_moenster": mat_jute("Jutetaeppe"), "taeppe_lyst": mat_jute("Uldtaeppe_lyst", (0.62, 0.58, 0.5)),
        "krukke": mat_simpel("Krukke", srgb(0x3d3b38), 0.75),
        "keramik": mat_tilfaeldig_farve("Keramik", [srgb(0xe8e0d0), srgb(0x6a7a6a), srgb(0xb07050), srgb(0x2e3a44)], 0.35),
        "boeger": mat_tilfaeldig_farve("Boeger", [srgb(0x8a3a2a), srgb(0x2a4a6a), srgb(0xd8c8a0), srgb(0x3a5a3a),
                                                 srgb(0xc89a3a), srgb(0x1a1a1a), srgb(0xe8e0d0), srgb(0x6a4a7a)], 0.7),
        "puder": mat_tilfaeldig_farve("Puder", [srgb(0xc87a50), srgb(0xd8c8a8), srgb(0x6a7a5a), srgb(0xb89a5a), srgb(0x8a5a4a)], 0.95,
                                      **{"Sheen Weight": 0.5}),
        "maleri1": mat_maleri("Maleri1", [srgb(0xe8dcc4), srgb(0xc8784a), srgb(0x2e4a5a), srgb(0xd8b060)], 1.4, 0.3),
        "maleri2": mat_maleri("Maleri2", [srgb(0xdce4dc), srgb(0x7a9a7a), srgb(0x3a5a4a), srgb(0xe8d8b8)], 0.9, 5.1),
        "maleri3": mat_maleri("Maleri3", [srgb(0xf0e8d8), srgb(0x2a2a2a), srgb(0xb8a080), srgb(0xa84a3a)], 2.0, 9.7),
        "ramme": mat_simpel("Ramme_eg", srgb(0xb89468), 0.5),
        "ramme_sort": mat_simpel("Ramme_sort", srgb(0x161616), 0.4),
        "passepartout": mat_simpel("Passepartout", srgb(0xf2efe6), 0.9),
        "skaerm": mat_lampeskaerm(),
        "messing": mat_metal("Messing", srgb(0xc8a060), 0.3),
        "sort_metal": mat_metal("Sort_metal", srgb(0x141414), 0.45),
        "puds": mat_puds(), "puds_ude": mat_puds("Puds_ude", (0.82, 0.81, 0.78)),
        "egegulv": mat_egegulv(), "beton": mat_beton(), "flise": mat_fliser("Flise", (0.27, 0.26, 0.245)), "traedesten": mat_beton("Traedesten", (0.24, 0.235, 0.22)),
        "rattan": mat_rattan(), "terracotta": mat_terracotta(), "stearin": mat_stearin(), "flamme": mat_flamme(),
        "hus_bekl": mat_hus_beklaedning(),
        "vinduesramme": mat_metal("Vinduesramme", srgb(0x202224), 0.4),
        "grus": mat_beton("Grus", (0.5, 0.47, 0.42)),
        "hvid_mat": mat_simpel("Hvid", srgb(0xf0eee8), 0.6),
        "jord_bed": mat_jord(),
    }
    M["hoejbed"] = M["corten"]
    return M
