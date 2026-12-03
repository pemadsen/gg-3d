"""
Indretning og omgivelser: huset man går ud fra, haven, hyggen på dækket, Sanctuary-soveværelset
og en frodig Grow Core. Alle mål i meter i verdenskoordinater (nord = +Y, øst = +X).

Anlæggets celler er 3,7 m: Sanctuary (0,0), lounge (1,0), spisebord (2,0), lameller (2,1) og (2,2),
Grow Core (1,1) med døren mod øst. Gulvet på anlægget ligger i 0,30 m.
"""
import math

import bpy
import numpy as np

import gg_geo as G

ZG = 0.30          # gulvhøjde på anlægget
HUS_Y = -12.0      # husets nordfacade (yderside)
HUS_Z = 0.15       # husets gulv


def byg_alt(sc, maal, celler, M, rng, samling, celle_matrix):
    hus(samling("Hus"), M, rng)
    have(samling("Have"), M, rng, celler)
    sanctuary(samling("Sanctuary_indretning"), M, rng)
    lounge(samling("Lounge"), M, rng)
    spiseplads(samling("Spiseplads"), M, rng)
    lamelrum(samling("Lamelmoduler"), M, rng)
    grow(samling("Grow_Core_planter"), M, rng)


def udeluk(coll):
    """Udeluk en kilde-samling fra view layer (vises kun via instanser/Geometry Nodes)."""
    def find(lc):
        if lc.collection == coll:
            return lc
        for c in lc.children:
            r = find(c)
            if r:
                return r
    lc = find(bpy.context.view_layer.layer_collection)
    if lc:
        lc.exclude = True


# --- Huset -------------------------------------------------------------------------------
def _vaeg_med_huller(navn, x0, x1, y0, y1, z0, z1, huller, mat, coll):
    """Lodret væg langs X med rektangulære huller [(hx0, hx1, hz0, hz1)]."""
    xs = sorted({x0, x1, *[h[0] for h in huller], *[h[1] for h in huller]})
    for a, b in zip(xs[:-1], xs[1:]):
        hul = [h for h in huller if h[0] <= a and h[1] >= b]
        zs = [(z0, z1)]
        for h in hul:
            ny = []
            for (p, q) in zs:
                if h[2] > p:
                    ny.append((p, min(q, h[2])))
                if h[3] < q:
                    ny.append((max(p, h[3]), q))
            zs = ny
        for (p, q) in zs:
            if q - p > 1e-4:
                G.kasse(navn, b - a, y1 - y0, q - p, mat, (a + b) / 2, (y0 + y1) / 2, p, coll, 0)


def vindue(navn, x0, x1, z0, z1, y, coll, M, ramme=0.05):
    w, h = x1 - x0, z1 - z0
    cx = (x0 + x1) / 2
    G.kasse(navn + "_ramme_b", w, 0.08, ramme, M["vinduesramme"], cx, y, z0, coll, 0.004)
    G.kasse(navn + "_ramme_t", w, 0.08, ramme, M["vinduesramme"], cx, y, z1 - ramme, coll, 0.004)
    G.kasse(navn + "_ramme_v", ramme, 0.08, h, M["vinduesramme"], x0 + ramme / 2, y, z0, coll, 0.004)
    G.kasse(navn + "_ramme_h", ramme, 0.08, h, M["vinduesramme"], x1 - ramme / 2, y, z0, coll, 0.004)
    G.kasse(navn + "_glas", w - 2 * ramme, 0.012, h - 2 * ramme, M["glas"], cx, y, z0 + ramme, coll, 0)


def hus(coll, M, rng):
    """Moderne dansk hus med sortbejdset træbeklædning og en stor skydedør mod haven (nord)."""
    x0, x1, y0, y1 = -6.0, 10.0, -21.0, HUS_Y
    top = 3.0
    dor = (0.6, 4.0, HUS_Z, 2.45)
    vin1 = (-3.8, -1.2, 0.85, 2.45)
    vin2 = (5.0, 7.9, 0.85, 2.45)
    huller = [dor, vin1, vin2]
    # bærende væg (indvendig puds) og udvendig beklædning
    _vaeg_med_huller("facade", x0, x1, y1 - 0.30, y1 - 0.025, 0, top, huller, M["puds"], coll)
    _vaeg_med_huller("beklaedning", x0, x1, y1 - 0.025, y1, 0, top, huller, M["hus_bekl"], coll)
    # sokkel
    G.kasse("sokkel", x1 - x0, 0.02, 0.12, M["beton"], (x0 + x1) / 2, y1 + 0.005, 0, coll, 0)
    # øvrige ydervægge, tag, gulv og loft
    G.kasse("vaeg_v", 0.3, y1 - y0, top, M["hus_bekl"], x0 + 0.15, (y0 + y1) / 2, 0, coll, 0)
    G.kasse("vaeg_o", 0.3, y1 - y0, top, M["hus_bekl"], x1 - 0.15, (y0 + y1) / 2, 0, coll, 0)
    G.kasse("vaeg_s", x1 - x0, 0.3, top, M["hus_bekl"], (x0 + x1) / 2, y0 + 0.15, 0, coll, 0)
    G.kasse("gulv", x1 - x0, y1 - y0, HUS_Z, M["egegulv"], (x0 + x1) / 2, (y0 + y1) / 2, 0, coll, 0)
    G.kasse("loft", x1 - x0, y1 - y0, 0.25, M["puds"], (x0 + x1) / 2, (y0 + y1) / 2, 2.75, coll, 0)
    G.kasse("tag", x1 - x0 + 0.5, y1 - y0 + 0.5, 0.25, M["sort_metal"], (x0 + x1) / 2, (y0 + y1) / 2, top, coll, 0.01)
    # stuen: indervægge
    G.kasse("indervaeg_v", 0.12, 6.0, 2.75, M["puds"], -4.3, y1 - 3.0, 0, coll, 0)
    G.kasse("indervaeg_o", 0.12, 6.0, 2.75, M["puds"], 9.0, y1 - 3.0, 0, coll, 0)
    G.kasse("indervaeg_s", 13.3, 0.12, 2.75, M["puds"], 2.35, y1 - 6.0, 0, coll, 0)
    # vinduer og skydedør (den ene fløj skubbet ind bag den faste)
    vindue("vindue1", vin1[0], vin1[1], vin1[2], vin1[3], y1 - 0.12, coll, M)
    vindue("vindue2", vin2[0], vin2[1], vin2[2], vin2[3], y1 - 0.12, coll, M)
    # tre fløje: én fast og to skubbet ind bag den, så åbningen er 2,3 m (x 0,6-2,9)
    vindue("doer_fast", 2.9, 4.0, HUS_Z, 2.45, y1 - 0.10, coll, M)
    vindue("doer_skudt1", 2.86, 3.96, HUS_Z, 2.45, y1 - 0.19, coll, M)
    vindue("doer_skudt2", 2.82, 3.92, HUS_Z, 2.45, y1 - 0.27, coll, M)
    G.kasse("doer_karm", 3.4, 0.30, 0.02, M["vinduesramme"], 2.3, y1 - 0.15, HUS_Z - 0.02, coll, 0.003)
    # stuen: sofa, tæppe, sofabord, lampe, planter, kunst, skænk
    zi = HUS_Z
    G.kasse("stue_taeppe", 3.2, 2.4, 0.012, M["taeppe_moenster"], -1.6, y1 - 3.4, zi, coll, 0.004)
    G.kasse("stue_sofa", 0.95, 2.6, 0.42, M["stof2"], -3.6, y1 - 3.4, zi, coll, 0.05)
    G.kasse("stue_sofa_ryg", 0.22, 2.6, 0.45, M["stof2"], -4.0, y1 - 3.4, zi + 0.42, coll, 0.07)
    for k, dy in enumerate((-0.8, 0.0, 0.8)):
        G.kasse(f"stue_pude{k}", 0.16, 0.48, 0.42, M["puder"], -3.75, y1 - 3.4 + dy, zi + 0.45, coll, 0.07, rotz=0.15 * k)
    G.kasse("stue_sofabord", 1.2, 0.7, 0.36, M["teak"], -1.9, y1 - 3.4, zi, coll, 0.01)
    G.cylinder("stue_vase", 0.07, 0.05, 0.22, M["keramik"], -1.7, y1 - 3.3, zi + 0.36, coll)
    G.busk("stue_buket", -1.7, y1 - 3.3, zi + 0.5, 0.14, coll, M["blomst"], rng, 500, 0.03)
    for k in range(3):
        G.kasse(f"stue_bog{k}", 0.24, 0.17, 0.03, M["boeger"], -2.2, y1 - 3.5, zi + 0.36 + k * 0.03, coll, 0.003, rotz=0.2 * k)
    # standerlampe ved sofaen
    G.cylinder("stue_lampefod", 0.012, 0.012, 1.45, M["messing"], -3.7, y1 - 1.8, zi, coll)
    G.cylinder("stue_lampeskaerm", 0.16, 0.22, 0.28, M["skaerm"], -3.7, y1 - 1.8, zi + 1.45, coll, lukket=False)
    G.punktlys("stue_lys", -3.7, y1 - 1.8, zi + 1.55, coll, 35)
    # stor plante i krukke ved døren og en lænestol
    G.cylinder("stue_krukke", 0.22, 0.18, 0.45, M["terracotta"], 4.3, y1 - 0.8, zi, coll)
    G.stueplante("stue_plante", 4.3, y1 - 0.8, zi + 0.42, 1.3, coll, M, rng)
    G.kasse("stue_skaenk", 2.2, 0.45, 0.6, M["teak"], 7.0, y1 - 5.7, zi, coll, 0.01)
    G.kasse("stue_kunst", 1.2, 0.03, 0.85, M["maleri2"], 7.0, y1 - 5.92, 1.25, coll, 0.003)
    G.kasse("stue_kunst_ramme", 1.26, 0.025, 0.91, M["ramme"], 7.0, y1 - 5.935, 1.22, coll, 0.003)
    G.cylinder("stue_skaenk_vase", 0.08, 0.06, 0.35, M["keramik"], 6.4, y1 - 5.7, zi + 0.6, coll)
    G.kasse("stue_laenestol", 0.8, 0.8, 0.4, M["stof_okker"], 6.2, y1 - 1.6, zi, coll, 0.06, rotz=0.6)
    G.kasse("stue_laenestol_ryg", 0.8, 0.2, 0.42, M["stof_okker"], 6.45, y1 - 1.3, zi + 0.4, coll, 0.07, rotz=0.6)
    # pendel over sofabordet
    G.cylinder("stue_pendel_ledning", 0.004, 0.004, 1.0, M["sort_metal"], -1.9, y1 - 3.4, 1.75, coll)
    G.cylinder("stue_pendel", 0.06, 0.25, 0.22, M["sort_metal"], -1.9, y1 - 3.4, 1.55, coll, lukket=False)
    G.punktlys("stue_pendel_lys", -1.9, y1 - 3.4, 1.6, coll, 30)
    # terrasse foran døren med krukker og en bænk
    G.kasse("terrasse", 7.0, 3.0, 0.14, M["flise"], 2.5, y1 + 1.5, 0, coll, 0.005)
    for k, (x, s) in enumerate(((-0.6, 0.55), (5.6, 0.6), (4.8, 0.42))):
        G.cylinder(f"terrasse_krukke{k}", s * 0.48, s * 0.36, s, M["terracotta"], x, y1 + 0.5, 0.14, coll)
        if k == 2:
            G.prydgraes(f"terrasse_graes{k}", x, y1 + 0.5, 0.14 + s * 0.9, 0.8, coll, M, rng)
        else:
            G.busk(f"terrasse_busk{k}", x, y1 + 0.5, 0.14 + s * 0.8, s * 0.8, coll, M["bladfrodig"], rng, 3500, 0.045)
    G.kasse("baenk", 1.8, 0.45, 0.42, M["teak"], -0.3, y1 + 2.2, 0.14, coll, 0.01, rotz=0.08)
    # roser og stauder langs facaden
    G.blomsterbed("facadebed_v", -5.8, y1 + 0.05, -1.2, y1 + 0.9, coll, M, rng, 35, (0.4, 0.9), "rose")
    G.blomsterbed("facadebed_o", 6.3, y1 + 0.05, 9.8, y1 + 0.9, coll, M, rng, 35, (0.4, 0.9))


# --- Haven ----------------------------------------------------------------------------------
def have(coll, M, rng, celler):
    CC = 3.7
    # jord og græsplæne
    bpy.ops.mesh.primitive_plane_add(size=1600, location=(0, 0, 0))   # i origo: græssets koordinater = verden
    jord = bpy.context.active_object
    jord.name = "Jord"
    jord.data.materials.append(M["graes"])
    for c in jord.users_collection:
        c.objects.unlink(jord)
    coll.objects.link(jord)
    fc = bpy.data.collections.new("Graesfelt_kilde")
    coll.children.link(fc)
    G.graesfelt(fc, M["graesstraa"], rng)
    udeluk(fc)
    undtag = [(i * CC - 0.02, j * CC - 0.02, (i + 1) * CC + 0.02, (j + 1) * CC + 0.02) for (i, j) in celler]
    undtag += [(-6.2, -21.5, 10.2, HUS_Y + 0.05), (-1.0, HUS_Y, 6.0, HUS_Y + 3.0)]
    G.graes_gn(jord, fc, 18.0, 17.0, (5.0, 1.5), undtag)

    # trædesten fra terrassen til Sanctuary-døren, og trin op til Sanctuary og dækket
    sti = [(1.65 + 0.12 * math.sin(k * 0.7), HUS_Y + 3.4 + k * 0.62) for k in range(int((HUS_Y * -1 - 3.4 - 0.9) / 0.62))]
    for k, (x, y) in enumerate(sti):
        G.kasse(f"traedesten{k}", 0.72, 0.44, 0.05, M["traedesten"], x + rng.normal() * 0.03, y, -0.02, coll, 0.01,
                rotz=rng.normal() * 0.05)
    G.kasse("trin_sanctuary", 1.4, 0.42, 0.15, M["bambus"], 1.5, -0.24, 0, coll, 0.005)
    G.kasse("trin_daek", 1.3, 0.42, 0.15, M["bambus"], 8.6, -0.24, 0, coll, 0.005)
    for k in range(9):    # trædesten langs anlægget til trinnet op til dækket
        G.kasse(f"sti_daek{k}", 0.6, 0.42, 0.05, M["traedesten"], 2.8 + k * 0.68, -1.35 + 0.08 * math.sin(k), -0.02, coll, 0.01,
                rotz=rng.normal() * 0.05)

    # staudebede og lavendel langs anlægget
    G.blomsterbed("bed_lounge", 3.9, -0.95, 7.9, -0.15, coll, M, rng, 45, (0.35, 0.85))
    for k in range(7):
        G.lavendel(f"lavendel{k}", 9.45 + k * 0.25, -0.55, 0.0, 0.42, coll, M, rng)
    G.blomsterbed("bed_oest", 11.35, 0.2, 12.7, 10.9, coll, M, rng, 40, (0.4, 1.0))
    for k in range(6):
        G.prydgraes(f"prydgraes_oest{k}", 12.2 + rng.normal() * 0.2, 0.8 + k * 1.9, 0, 1.1, coll, M, rng)
    G.blomsterbed("bed_nord", 3.0, 11.35, 11.0, 12.6, coll, M, rng, 40, (0.4, 1.0), "rose")
    G.blomsterbed("bed_vest", -1.6, 0.4, -0.3, 6.5, coll, M, rng, 40, (0.4, 1.0), "rose")
    for k in range(4):
        G.prydgraes(f"prydgraes_vest{k}", -0.9, 0.8 + k * 1.5, 0, 1.0, coll, M, rng)
    # køkkenhave i vinklen: højbede af corten med urter og grøntsager, og et æbletræ
    for k in range(4):
        y = 4.4 + k * 1.6
        G.kasse(f"hoejbed{k}", 2.4, 1.0, 0.5, M["corten"], 1.75, y, 0, coll, 0.004)
        G.kasse(f"hoejbed_jord{k}", 2.3, 0.9, 0.02, M["jord_bed"], 1.75, y, 0.47, coll, 0)
        G.urter(f"hoejbed_urter{k}", 0.65, y - 0.4, 2.85, y + 0.4, 0.49, coll, M, rng, 0.3)
    G.loevtrae("aebletrae", 5.6, 9.4, 4.2, coll, M, rng, 9000, 0.06)
    for k in range(14):
        a = rng.random() * 2 * math.pi
        G.kugle("aeble", 0.035, M["tomat"], 5.6 + math.cos(a) * 1.0, 9.4 + math.sin(a) * 1.0, 2.6 + rng.random() * 0.9, coll)

    # træer: birke og løvtræer som varianter, der genbruges som instanser (sparer hukommelse)
    tc = bpy.data.collections.new("Traeer")
    coll.children.link(tc)
    kilder = bpy.data.collections.new("Trae_varianter")
    bpy.context.scene.collection.children.link(kilder)
    birke = []
    for v in range(3):
        c = G.variant_samling(f"Birk_v{v}", kilder)
        G.birk(f"birk_v{v}", 0, 0, 9.0, c, M, rng)
        birke.append(c)
    for k, (x, y, h) in enumerate(((13.7, 13.7, 9.0), (-2.8, 9.5, 8.0), (5.5, 16.0, 10.0), (-7.5, 1.0, 8.5),
                                    (17.5, 4.0, 9.5), (-8.5, -7.0, 9.0), (18.5, -8.5, 10.5), (-10.5, 6.0, 9.5))):
        G.instans(f"birk{k}", birke[k % 3], tc, x, y, 0, rng.random() * 6.28, h / 9.0)
    loev = []
    for v in range(2):
        c = G.variant_samling(f"Loevtrae_v{v}", kilder)
        G.loevtrae(f"loevtrae_v{v}", 0, 0, 13.0, c, M, rng, 60000, 0.14)
        loev.append(c)
    for k, (x, y, h) in enumerate(((-11.0, 13.0, 13.0), (22.0, 15.0, 14.0), (24.0, -4.0, 12.0), (-13.0, -14.0, 12.5))):
        G.instans(f"loevtrae{k}", loev[k % 2], tc, x, y, 0, rng.random() * 6.28, h / 13.0)
    buske = []
    for v in range(4):
        c = G.variant_samling(f"Busk_v{v}", kilder)
        G.busk(f"busk_v{v}", 0, 0, 0, 0.8, c, M["busk"], rng, 9000, 0.06)
        buske.append(c)
    for k in range(26):
        a = 0.1 * math.pi + rng.random() * 0.8 * math.pi
        d = 2.0 + rng.random() * 5.0
        G.instans(f"busk{k}", buske[k % 4], tc, 5.5 + math.cos(a) * (6.5 + d), 5.5 + math.sin(a) * (6.5 + d), 0,
                  rng.random() * 6.28, 0.6 + rng.random() * 0.8)
    # bøgehæk rundt om haven: tæt kerne + blade på overfladen
    hk = bpy.data.collections.new("Haek")
    coll.children.link(hk)
    for (x0, y0, x1, y1) in ((-14.5, 19.0, 26.5, 20.0), (-15.0, -20.0, -14.0, 19.5), (26.0, -20.0, 27.0, 19.5)):
        G.kasse("haek_kerne", x1 - x0, y1 - y0, 1.7, M["haekmasse"], (x0 + x1) / 2, (y0 + y1) / 2, 0, hk, 0.3)
    haek_pkt = [(x, 19.5) for x in np.arange(-14, 26, 1.0)]
    haek_pkt += [(xx, y) for y in np.arange(-20, 19.5, 1.0) for xx in (-14.5, 26.5)]
    centre = [(x, y, 0.9) for (x, y) in haek_pkt]
    V, Fc, var = G.blad_geo(len(centre) * 1500, centre, [(0.62, 0.62, 0.92)] * len(centre), 0.1, rng, op_bias=0.2,
                            retning_ud=1.0)
    G.mesh_obj("haek_blade", V, Fc, hk, M["busk"], attrs={"bladvar": var})
    # skovbryn i horisonten: løvmasser på stammer, få varianter genbrugt
    sk = bpy.data.collections.new("Skovbryn")
    coll.children.link(sk)
    skov = []
    for v in range(4):
        c = G.variant_samling(f"Skov_v{v}", kilder)
        h = 14.0
        p, f = G.gren_mesh([(0, 0, 0), (0, 0, h * 0.5)], [0.35, 0.22], 8)
        G.mesh_obj(f"skov_v{v}_stamme", p, f, c, M["bark_moerk"], glat=True)
        centre, radier = [], []
        for _ in range(14):
            centre.append(((rng.random() - 0.5) * 7, (rng.random() - 0.5) * 7, h * (0.42 + 0.4 * rng.random())))
            r = 2.0 + rng.random() * 1.6
            radier.append((r, r, r * 0.85))
        G.loevmasse_krone(f"skov_v{v}_krone", centre, radier, c, M["loevmasse"])
        skov.append(c)
    for k in range(90):
        a = rng.random() * 2 * math.pi
        d = 40 + rng.random() * 35
        G.instans(f"skov{k}", skov[k % 4], sk, 5.5 + math.cos(a) * d, math.sin(a) * d, 0, rng.random() * 6.28,
                  0.8 + rng.random() * 0.6)
    # underskov foran skovbrynet, så stammerne ikke står som pinde
    for k in range(70):
        a = rng.random() * 2 * math.pi
        d = 35 + rng.random() * 6
        G.instans(f"underskov{k}", buske[k % 4], sk, 5.5 + math.cos(a) * d, math.sin(a) * d, 0, rng.random() * 6.28,
                  3.5 + rng.random() * 3.0)
    # skjul variant-originalerne (de vises kun gennem instanserne)
    udeluk(kilder)


# --- Sanctuary: soveværelse ---------------------------------------------------------------
def gardin(navn, x0, x1, y, z0, z1, coll, M, folder=9, dybde=0.06):
    """Linnedgardin med folder (bølget flade)."""
    n = folder * 8
    P, F = [], []
    for k in range(n + 1):
        t = k / n
        x = x0 + (x1 - x0) * t
        dy = math.sin(t * folder * 2 * math.pi) * dybde * 0.5
        P.append((x, y + dy, z0))
        P.append((x, y + dy * 1.1, z1))
    for k in range(n):
        F.append((2 * k, 2 * k + 2, 2 * k + 3, 2 * k + 1))
    ob = G.mesh_obj(navn, P, F, coll, M["linned"], glat=True)
    s = ob.modifiers.new("tykkelse", "SOLIDIFY")
    s.thickness = 0.004
    return ob


def ramme_billede(navn, x, y, z, w, h, mat, coll, M, normal="-Y", sort=False):
    """Indrammet billede på en væg; normal angiver hvilken vej billedet vender."""
    rm = M["ramme_sort"] if sort else M["ramme"]
    if normal in ("-Y", "+Y"):
        s = -1 if normal == "-Y" else 1
        G.kasse(navn + "_ramme", w, 0.03, h, rm, x, y + s * 0.015, z, coll, 0.004)
        G.kasse(navn + "_pp", w - 0.06, 0.03, h - 0.06, M["passepartout"], x, y + s * 0.02, z + 0.03, coll, 0)
        G.kasse(navn, w - 0.2, 0.03, h - 0.2, mat, x, y + s * 0.025, z + 0.1, coll, 0)
    else:
        s = -1 if normal == "-X" else 1
        G.kasse(navn + "_ramme", 0.03, w, h, rm, x + s * 0.015, y, z, coll, 0.004)
        G.kasse(navn + "_pp", 0.03, w - 0.06, h - 0.06, M["passepartout"], x + s * 0.02, y, z + 0.03, coll, 0)
        G.kasse(navn, 0.03, w - 0.2, h - 0.2, mat, x + s * 0.025, y, z + 0.1, coll, 0)


def lanterne(navn, x, y, z, coll, M, h=0.28, lys=True):
    G.kasse(navn + "_bund", 0.16, 0.16, 0.02, M["sort_metal"], x, y, z, coll, 0.003)
    G.kasse(navn + "_top", 0.16, 0.16, 0.02, M["sort_metal"], x, y, z + h - 0.02, coll, 0.003)
    G.kasse(navn + "_glas", 0.14, 0.14, h - 0.04, M["glas"], x, y, z + 0.02, coll, 0)
    G.cylinder(navn + "_lys", 0.035, 0.035, 0.09, M["stearin"], x, y, z + 0.02, coll, 20)
    if lys:
        G.kugle(navn + "_flamme", 0.008, M["flamme"], x, y, z + 0.125, coll, 2.2)
        G.punktlys(navn + "_flammelys", x, y, z + 0.14, coll, 1.5, (1.0, 0.6, 0.25), 0.01)


def sanctuary(coll, M, rng):
    """
    Hyggeligt soveværelse. Rummet: x 0,15-3,55, y 0,09-2,95, gulv 0,30, loft 2,43.
    Glasfacaden mod syd (åbning 0,84-2,18 m), skillevæg mod teknikrummet ved y = 2,95.
    """
    z = ZG
    # tæppe og dobbeltseng med hovedgærde mod skillevæggen
    G.kasse("sov_taeppe", 2.3, 2.6, 0.012, M["taeppe_moenster"], 2.15, 1.65, z, coll, 0.004)
    bx, by0, by1 = 2.15, 0.92, 2.93
    G.kasse("seng_ramme", 1.70, 2.0, 0.28, M["teak"], bx, (by0 + by1) / 2, z, coll, 0.015)
    G.kasse("seng_madras", 1.60, 1.95, 0.22, M["linned"], bx, (by0 + by1) / 2 + 0.01, z + 0.28, coll, 0.05)
    G.kasse("seng_dyne", 1.66, 1.45, 0.12, M["linned"], bx, by0 + 0.72, z + 0.46, coll, 0.06)
    G.kasse("seng_dyne_fold", 1.66, 0.25, 0.14, M["linned"], bx, by0 + 1.52, z + 0.46, coll, 0.07)
    G.kasse("seng_plaid", 1.75, 0.55, 0.05, M["uld"], bx, by0 + 0.35, z + 0.56, coll, 0.025)
    G.kasse("seng_hovedgaerde", 1.80, 0.08, 0.95, M["stof_okker"], bx, 2.90, z + 0.25, coll, 0.03)
    for k, dx in enumerate((-0.42, 0.42)):
        G.kasse(f"hovedpude{k}", 0.70, 0.22, 0.42, M["linned"], bx + dx, 2.72, z + 0.48, coll, 0.08, rot=(math.radians(-18), 0, 0))
        G.kasse(f"pynt_pude{k}", 0.45, 0.14, 0.40, M["puder"], bx + dx * 0.9, 2.55, z + 0.5, coll, 0.07,
                rot=(math.radians(-12), 0, 0.1 * (k - 0.5)))
    # natborde med lamper, bøger, kop og lys
    for side, nx in (("v", 0.98), ("o", 3.32)):
        G.kasse(f"natbord_{side}", 0.45, 0.40, 0.50, M["teak"], nx, 2.70, z, coll, 0.01)
        G.cylinder(f"natlampe_fod_{side}", 0.06, 0.08, 0.22, M["keramik"], nx - 0.06, 2.75, z + 0.50, coll)
        G.cylinder(f"natlampe_skaerm_{side}", 0.11, 0.15, 0.2, M["skaerm"], nx - 0.06, 2.75, z + 0.70, coll, lukket=False)
        G.punktlys(f"natlampe_lys_{side}", nx - 0.06, 2.75, z + 0.78, coll, 18)
        for k in range(2):
            G.kasse(f"natbog_{side}{k}", 0.15, 0.22, 0.025, M["boeger"], nx + 0.1, 2.62, z + 0.5 + k * 0.025, coll, 0.002,
                    rotz=0.3 * k)
    G.cylinder("kop", 0.04, 0.035, 0.08, M["keramik"], 3.42, 2.58, z + 0.55, coll)
    lanterne("sov_lanterne", 0.95, 2.6, z + 0.5, coll, M, 0.22)
    # kunst over sengen og på væggene
    ramme_billede("kunst_seng", bx, 2.95 - 0.01, z + 1.08, 1.10, 0.75, M["maleri1"], coll, M, "-Y")
    ramme_billede("kunst_lille1", 0.95, 2.95 - 0.01, z + 1.25, 0.40, 0.52, M["maleri3"], coll, M, "-Y", True)
    ramme_billede("kunst_ost1", 3.55, 1.25, z + 1.15, 0.6, 0.8, M["maleri2"], coll, M, "-X")
    ramme_billede("kunst_ost2", 3.55, 0.55, z + 1.35, 0.4, 0.5, M["maleri3"], coll, M, "-X", True)
    # væghylde på vestvæggen med bøger, krukker og en hængeplante
    hx = 0.15 + 0.11
    G.kasse("hylde1", 0.22, 1.5, 0.03, M["teak"], hx, 1.35, z + 1.45, coll, 0.005)
    G.kasse("hylde2", 0.22, 1.5, 0.03, M["teak"], hx, 1.35, z + 1.05, coll, 0.005)
    for hz in (z + 1.48, z + 1.08):
        y = 0.72
        while y < 1.6:
            t = 0.02 + rng.random() * 0.03
            h = 0.18 + rng.random() * 0.08
            G.kasse("bog", 0.16, t, h, M["boeger"], hx + 0.01, y, hz, coll, 0.002, rotz=0)
            y += t + 0.003
        G.cylinder("hyldekrukke", 0.06, 0.05, 0.13, M["keramik"], hx, 1.8, hz, coll)
        G.busk("hyldeplante", hx, 1.8, hz + 0.1, 0.1, coll, M["bladfrodig"], rng, 600, 0.03)
    G.cylinder("haengekrukke", 0.08, 0.06, 0.12, M["terracotta"], hx, 1.95, z + 1.48, coll)
    G.haengeplante("hylde_ranke", hx, 1.95, z + 1.58, 0.65, coll, M, rng, 18)
    # læsestol af rattan med plaid og gulvlampe i sydvesthjørnet
    G.kasse("laesestol", 0.72, 0.72, 0.40, M["rattan"], 0.55, 0.55, z, coll, 0.06, rotz=0.6)
    G.kasse("laesestol_ryg", 0.72, 0.16, 0.45, M["rattan"], 0.42, 0.72, z + 0.38, coll, 0.06, rotz=0.6)
    G.kasse("laesestol_hynde", 0.6, 0.6, 0.1, M["stof"], 0.56, 0.54, z + 0.40, coll, 0.04, rotz=0.6)
    G.kasse("laesestol_plaid", 0.5, 0.06, 0.5, M["uld"], 0.40, 0.70, z + 0.35, coll, 0.02, rotz=0.6)
    G.cylinder("gulvlampe_fod", 0.01, 0.01, 1.35, M["messing"], 0.30, 0.22, z, coll)
    G.cylinder("gulvlampe_skaerm", 0.12, 0.18, 0.24, M["skaerm"], 0.30, 0.22, z + 1.35, coll, lukket=False)
    G.punktlys("gulvlampe_lys", 0.30, 0.22, z + 1.43, coll, 18)
    # stor plante i østhjørnet ved glasset og en hængeplante fra loftet
    G.cylinder("sov_krukke", 0.2, 0.16, 0.4, M["terracotta"], 3.25, 0.45, z, coll)
    G.stueplante("sov_plante", 3.25, 0.45, z + 0.38, 1.25, coll, M, rng)
    G.cylinder("loft_ophaeng", 0.002, 0.002, 0.55, M["sort_metal"], 3.15, 1.6, 2.43 - 0.55, coll)
    G.cylinder("loft_krukke", 0.1, 0.08, 0.14, M["keramik"], 3.15, 1.6, 2.43 - 0.69, coll)
    G.haengeplante("loft_ranke", 3.15, 1.6, 2.43 - 0.56, 0.8, coll, M, rng)
    # gardiner i hver ende af glasfacaden
    gardin("gardin_v", 0.16, 0.80, 0.16, z + 0.02, 2.40, coll, M, 7)
    gardin("gardin_o", 2.88, 3.54, 0.16, z + 0.02, 2.40, coll, M, 7)
    # lille bænk for enden af sengen med en kurv og bøger
    G.kasse("sengebaenk", 1.2, 0.36, 0.42, M["teak"], bx, 0.68, z, coll, 0.01)
    G.cylinder("kurv", 0.16, 0.14, 0.24, M["rattan"], bx + 0.35, 0.68, z + 0.42, coll)
    G.kasse("baenk_plaid", 0.5, 0.3, 0.06, M["uld"], bx - 0.3, 0.68, z + 0.42, coll, 0.02)


# --- Dækket: lounge ved teknikvæggen -----------------------------------------------------------
def lounge(coll, M, rng):
    cx, cy = 5.55, 1.85 - 0.35
    z = ZG
    G.kasse("lounge_taeppe", 2.8, 2.1, 0.012, M["taeppe_moenster"], cx, cy, z, coll, 0.004)
    # sofa med ryggen mod teknikvæggen
    G.kasse("sofa_ramme", 2.3, 0.9, 0.36, M["teak"], cx, cy + 0.55, z, coll, 0.015)
    G.kasse("sofa_hynde", 2.2, 0.8, 0.15, M["stof"], cx, cy + 0.52, z + 0.36, coll, 0.05)
    G.kasse("sofa_ryg", 2.2, 0.22, 0.45, M["stof"], cx, cy + 0.88, z + 0.38, coll, 0.07)
    for k, dx in enumerate((-0.8, -0.3, 0.35, 0.85)):
        G.kasse(f"sofa_pude{k}", 0.46, 0.15, 0.42, M["puder"], cx + dx, cy + 0.72, z + 0.5, coll, 0.08,
                rot=(math.radians(-15), 0, rng.normal() * 0.12))
    G.kasse("sofa_plaid", 0.6, 0.85, 0.05, M["uld"], cx + 0.85, cy + 0.5, z + 0.51, coll, 0.02, rotz=0.05)
    # to loungestole drejet mod sofaen
    for sx in (-1, 1):
        x, y = cx + sx * 1.2, cy - 0.45
        rz = sx * 2.2
        G.kasse("stol_ramme", 0.82, 0.82, 0.36, M["teak"], x, y, z, coll, 0.015, rotz=rz)
        G.kasse("stol_hynde", 0.74, 0.72, 0.15, M["stof"], x, y, z + 0.36, coll, 0.05, rotz=rz)
        bx, by = math.sin(-rz) * -0.32, math.cos(-rz) * 0.32
        G.kasse("stol_ryg", 0.74, 0.2, 0.42, M["stof"], x + bx, y + by, z + 0.40, coll, 0.07, rotz=rz)
        G.kasse("stol_pude", 0.42, 0.14, 0.38, M["puder"], x + bx * 0.6, y + by * 0.6, z + 0.52, coll, 0.06, rotz=rz)
    # sofabord med bakke, kaffe, kande, bøger, lanterne og blomster
    G.kasse("sofabord", 1.1, 0.65, 0.38, M["teak"], cx, cy - 0.2, z, coll, 0.01)
    zt = z + 0.38
    G.kasse("bakke", 0.45, 0.32, 0.02, M["sort_metal"], cx - 0.2, cy - 0.2, zt, coll, 0.006)
    for k, (dx, dy) in enumerate(((-0.32, -0.27), (-0.1, -0.12), (0.0, -0.3))):
        G.cylinder(f"kaffekop{k}", 0.042, 0.035, 0.08, M["keramik"], cx + dx, cy + dy, zt + 0.02, coll)
    G.cylinder("kande", 0.06, 0.075, 0.2, M["keramik"], cx - 0.3, cy - 0.12, zt + 0.02, coll)
    G.cylinder("vase", 0.05, 0.07, 0.18, M["keramik"], cx + 0.3, cy - 0.1, zt, coll)
    G.busk("vase_buket", cx + 0.3, cy - 0.1, zt + 0.2, 0.15, coll, M["blomst"], rng, 700, 0.03)
    for k in range(3):
        G.kasse("bordbog", 0.24, 0.17, 0.03, M["boeger"], cx + 0.2, cy - 0.35, zt + k * 0.03, coll, 0.003, rotz=0.15 * k)
    lanterne("lounge_lanterne", cx - 0.35, cy + 0.05, zt, coll, M, 0.28, lys=False)
    # store krukker med planter i hjørnerne og ved teknikvæggen
    for k, (x, y, s) in enumerate(((3.95, 0.35, 0.6), (7.15, 0.35, 0.55), (4.0, 2.75, 0.5), (7.1, 2.75, 0.62))):
        G.cylinder(f"lounge_krukke{k}", s * 0.48, s * 0.38, s, M["krukke"] if k % 2 else M["terracotta"], x, y, z, coll)
        if k == 1:
            G.prydgraes("lounge_graes", x, y, z + s * 0.9, 0.9, coll, M, rng)
        elif k == 3:
            G.stueplante("lounge_figen", x, y, z + s * 0.9, 1.3, coll, M, rng)
        else:
            G.busk(f"lounge_busk{k}", x, y, z + s * 0.8, s * 0.75, coll, M["bladfrodig"], rng, 3200, 0.045)
            G.blomsterbed(f"lounge_blomst{k}", x - 0.2, y - 0.2, x + 0.2, y + 0.2, coll, M, rng, 60, (s + 0.4, s + 0.65))
    # hængeplanter fra remmen foran
    for k, x in enumerate((4.5, 6.6)):
        G.cylinder(f"lounge_ophaeng{k}", 0.002, 0.002, 0.6, M["sort_metal"], x, 0.25, 2.55 - 0.6, coll)
        G.cylinder(f"lounge_haengekrukke{k}", 0.11, 0.08, 0.16, M["keramik"], x, 0.25, 2.55 - 0.76, coll)
        G.haengeplante(f"lounge_ranke{k}", x, 0.25, 2.55 - 0.62, 0.7, coll, M, rng)


def spiseplads(coll, M, rng):
    cx, cy, z = 9.25, 1.85, ZG
    G.kasse("bordplade", 1.9, 0.95, 0.04, M["teak"], cx, cy, z + 0.70, coll, 0.008)
    for sx in (-1, 1):
        for sy in (-1, 1):
            G.kasse("bordben", 0.06, 0.06, 0.70, M["teak"], cx + sx * 0.85, cy + sy * 0.4, z, coll, 0.005)
    for sy in (-1, 1):
        for sx in (-1, 0, 1):
            x, y = cx + sx * 0.62, cy + sy * 0.72
            G.kasse("saede", 0.46, 0.46, 0.04, M["teak"], x, y, z + 0.43, coll, 0.008)
            G.kasse("saedehynde", 0.42, 0.42, 0.04, M["puder"], x, y, z + 0.47, coll, 0.015)
            G.kasse("ryglaen", 0.46, 0.03, 0.42, M["teak"], x, y + sy * 0.22, z + 0.47, coll, 0.008)
            for lx in (-1, 1):
                for ly in (-1, 1):
                    G.kasse("stolben", 0.035, 0.035, 0.43, M["teak"], x + lx * 0.19, y + ly * 0.19, z, coll, 0.003)
    zt = z + 0.74
    G.kasse("bordloeber", 1.7, 0.35, 0.004, M["linned"], cx, cy, zt, coll, 0.001)
    for sy in (-1, 1):
        for sx in (-1, 0, 1):
            x, y = cx + sx * 0.62, cy + sy * 0.3
            G.cylinder("tallerken", 0.13, 0.12, 0.015, M["keramik"], x, y, zt, coll, 40)
            G.cylinder("glas", 0.035, 0.03, 0.12, M["glas"], x + 0.17, y - sy * 0.05, zt, coll, 24, lukket=False)
    G.cylinder("karaffel", 0.05, 0.065, 0.26, M["glas"], cx + 0.3, cy, zt, coll)
    G.cylinder("frugtskaal", 0.16, 0.09, 0.08, M["keramik"], cx - 0.35, cy, zt, coll, 40)
    for k in range(7):
        a = k * 0.9
        G.kugle("frugt", 0.04, M["tomat"] if k % 2 else M["tomat_groen"], cx - 0.35 + math.cos(a) * 0.07,
                cy + math.sin(a) * 0.07, zt + 0.09 + (k % 3) * 0.02, coll)
    G.cylinder("bordvase", 0.05, 0.06, 0.16, M["keramik"], cx, cy, zt, coll)
    G.busk("bordbuket", cx, cy, zt + 0.15, 0.13, coll, M["blomst"], rng, 600, 0.03)
    for k, dx in enumerate((-0.12, 0.12)):
        G.cylinder(f"lysestage{k}", 0.012, 0.025, 0.06, M["messing"], cx + dx, cy + 0.08, zt, coll)
        G.cylinder(f"stearinlys{k}", 0.011, 0.011, 0.22, M["stearin"], cx + dx, cy + 0.08, zt + 0.06, coll, 16)
    # krukker ved hjørnerne
    for k, (x, y, s) in enumerate(((7.75, 0.35, 0.55), (10.75, 0.35, 0.5))):
        G.cylinder(f"spise_krukke{k}", s * 0.48, s * 0.38, s, M["terracotta"], x, y, z, coll)
        G.lavendel(f"spise_lavendel{k}", x, y, z + s, 0.45, coll, M, rng)


def lamelrum(coll, M, rng):
    """Under lamellerne: daybed, to rattanstole med cafébord, og store krukker."""
    z = ZG
    # (2,2): daybed med hynder og puder, sidebord med lanterne
    cx, cy = 9.3, 9.6
    G.kasse("daybed_ramme", 2.0, 1.3, 0.32, M["teak"], cx, cy, z, coll, 0.02)
    G.kasse("daybed_madras", 1.95, 1.25, 0.16, M["stof"], cx, cy, z + 0.32, coll, 0.06)
    for k, dx in enumerate((-0.6, -0.1, 0.4)):
        G.kasse(f"daybed_pude{k}", 0.5, 0.16, 0.45, M["puder"], cx + dx, cy + 0.5, z + 0.48, coll, 0.08,
                rot=(math.radians(-14), 0, rng.normal() * 0.1))
    G.kasse("daybed_plaid", 0.7, 1.1, 0.04, M["uld"], cx + 0.6, cy - 0.05, z + 0.48, coll, 0.02, rotz=0.1)
    G.kasse("sidebord", 0.45, 0.45, 0.45, M["teak"], cx + 1.35, cy + 0.2, z, coll, 0.01)
    lanterne("daybed_lanterne", cx + 1.35, cy + 0.2, z + 0.45, coll, M, 0.3, lys=False)
    G.kasse("daybed_taeppe", 2.6, 2.0, 0.01, M["taeppe"], cx, cy - 0.2, z, coll, 0.004)
    # (2,1): rattanstole og cafébord ved nordkanten, plads til at gå igennem i midten
    for k, (x, y, rz) in enumerate(((8.4, 6.85, 0.4), (9.6, 6.85, -0.4))):
        G.kasse(f"rattanstol{k}", 0.7, 0.7, 0.38, M["rattan"], x, y, z, coll, 0.06, rotz=rz)
        G.kasse(f"rattanstol_ryg{k}", 0.7, 0.16, 0.45, M["rattan"], x - math.sin(rz) * 0.27, y + math.cos(rz) * 0.27, z + 0.36,
                coll, 0.06, rotz=rz)
        G.kasse(f"rattanstol_hynde{k}", 0.58, 0.58, 0.1, M["stof_terra"], x, y, z + 0.38, coll, 0.04, rotz=rz)
    G.cylinder("cafebord_fod", 0.02, 0.02, 0.5, M["sort_metal"], 9.0, 6.55, z, coll)
    G.cylinder("cafebord_plade", 0.32, 0.32, 0.03, M["teak"], 9.0, 6.55, z + 0.5, coll, 40)
    G.cylinder("cafe_kop1", 0.04, 0.035, 0.08, M["keramik"], 8.9, 6.5, z + 0.53, coll)
    G.cylinder("cafe_kop2", 0.04, 0.035, 0.08, M["keramik"], 9.1, 6.62, z + 0.53, coll)
    for k, (x, y, s) in enumerate(((7.75, 4.05, 0.7), (10.75, 4.05, 0.55), (10.75, 7.1, 0.6), (7.75, 7.1, 0.5),
                                   (10.75, 10.75, 0.6), (7.75, 10.75, 0.7))):
        G.cylinder(f"lamel_krukke{k}", s * 0.48, s * 0.38, s, M["krukke"] if k % 2 else M["terracotta"], x, y, z, coll)
        if k in (0, 5):
            G.loevtrae(f"oliven{k}", x, y, 1.9, coll, M, rng, 2500, 0.035)
        elif k in (1, 4):
            G.prydgraes(f"lamel_graes{k}", x, y, z + s * 0.9, 0.95, coll, M, rng)
        else:
            G.busk(f"lamel_busk{k}", x, y, z + s * 0.8, s * 0.7, coll, M["bladfrodig"], rng, 3000, 0.045)
            G.blomsterbed(f"lamel_blomst{k}", x - 0.2, y - 0.2, x + 0.2, y + 0.2, coll, M, rng, 60, (s + 0.4, s + 0.6))


# --- Grow Core ------------------------------------------------------------------------------
def grow(coll, M, rng):
    """
    Grow Core i celle (1,1), drejet 90°:
      - seks lave tomatkasser langs vestvæggen (x 3,75-4,35), jordoverflade i 0,25 m, med snore til taget
      - to plantebborde langs syd- og nordglasset (y 3,75-4,35 og 6,75-7,35, x 4,95-7,35), bordplade 1,10 m
      - skydedøren mod øst ved y 5,0-6,1
    """
    z = ZG
    # tomater (og en agurk) i kasserne, urter og salat foran
    for k in range(6):
        yc = 3.75 + 0.30 + k * 0.60
        if k == 3:
            G.stueplante("agurk", 4.05, yc, 0.25, 1.6, coll, M, rng, store_blade=True)
        else:
            G.tomatplante(f"tomat{k}", 4.05, yc + rng.normal() * 0.03, 0.25, 1.75 + rng.random() * 0.3, coll, M, rng)
        G.urter(f"bed_urter{k}", 4.22, yc - 0.24, 4.32, yc + 0.24, 0.25, coll, M, rng, 0.16)
    # krukker med urter og småplanter på bordene, frøbakker og en kurv med høstede tomater
    for side, yy in (("s", 4.05), ("n", 7.05)):
        x = 5.05
        while x < 7.25:
            s_ = 0.12 + rng.random() * 0.06
            G.cylinder(f"bordkrukke_{side}", s_ * 0.55, s_ * 0.42, s_, M["terracotta"], x, yy + rng.normal() * 0.08, 1.10, coll)
            if rng.random() < 0.55:
                G.busk(f"bordplante_{side}", x, yy, 1.10 + s_ * 0.8, 0.11 + rng.random() * 0.06, coll, M["bladfrodig"], rng, 900, 0.03)
            else:
                G.urter(f"bordurt_{side}", x - 0.07, yy - 0.07, x + 0.07, yy + 0.07, 1.10 + s_ * 0.85, coll, M, rng, 0.14)
            x += s_ + 0.07
        # lavere hylde (0,57 m): kasser og vandkande
        G.kasse(f"hyldekasse_{side}", 0.5, 0.35, 0.22, M["teak"], 5.6, yy, 0.57, coll, 0.006)
        G.cylinder(f"hyldekrukke_{side}", 0.12, 0.1, 0.2, M["terracotta"], 6.5, yy, 0.57, coll)
    G.kasse("froebakke", 0.5, 0.3, 0.06, M["sort_metal"], 6.0, 4.05, 1.10, coll, 0.005)
    G.urter("spirer", 5.77, 3.92, 6.23, 4.18, 1.14, coll, M, rng, 0.08)
    G.cylinder("kurv_tomater", 0.16, 0.13, 0.12, M["rattan"], 6.9, 6.95, 1.10, coll)
    for k in range(10):
        a = k * 0.7
        G.kugle("hoestet_tomat", 0.03, M["tomat"], 6.9 + math.cos(a) * 0.08, 6.95 + math.sin(a) * 0.08, 1.21 + (k % 2) * 0.02,
                coll, 0.85)
    # på gulvet: stor figen i krukke, vandkande og en lille skammel
    G.cylinder("grow_krukke", 0.26, 0.2, 0.5, M["terracotta"], 4.75, 6.35, z, coll)
    G.stueplante("grow_figen", 4.75, 6.35, z + 0.45, 1.5, coll, M, rng)
    G.cylinder("vandkande", 0.09, 0.1, 0.24, M["skrue"], 6.95, 4.65, z, coll)
    G.cylinder("vandkande_tud", 0.01, 0.015, 0.25, M["skrue"], 7.05, 4.65, z + 0.12, coll, 12, rot=(0, math.radians(50), 0))
    G.kasse("skammel", 0.36, 0.36, 0.45, M["teak"], 6.6, 6.35, z, coll, 0.01)
    # hængeplanter fra taget
    for k, (x, y) in enumerate(((4.9, 4.9), (6.3, 6.3), (5.5, 6.4), (6.6, 4.9), (5.6, 5.0))):
        G.cylinder(f"grow_ophaeng{k}", 0.002, 0.002, 0.45, M["sort_metal"], x, y, 2.6 - 0.45, coll)
        G.cylinder(f"grow_haengekrukke{k}", 0.1, 0.07, 0.14, M["terracotta"], x, y, 2.6 - 0.59, coll)
        G.haengeplante(f"grow_ranke{k}", x, y, 2.6 - 0.46, 0.75, coll, M, rng, 30)
