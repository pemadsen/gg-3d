"""
Byggefilm: Garden Grid vokser fra ét modul til et stort anlæg og bliver lavet om undervejs.

Hvert trin i TRIN er et helt anlæg (samme regler som konfiguratoren). Scriptet sammenligner trinene:
dele der bliver stående, står stille; nye dele svæver blødt ned i byggeorden (skruer, bundramme, gulv,
søjler, remme, tag, kabiner, møbler); samme slags del, der skal et andet sted hen, flytter i en bue
(fx teknikvæggen og møbelsættene); og dele der skal væk, løfter sig roligt af. Ved en omlægning
(mange dele flytter) løfter alt sig i lag som en eksploderet tegning, glider samlet til de nye pladser
og lægger sig på plads nedefra og op.

Kameraet kredser langsomt rundt i én retning og zoomer blødt med anlæggets størrelse (kamera_bane()).

Kør (Blender 4.2+, testet med 5.0):
    blender -b -P film/byg_scene.py -- --gem film/byggefilm.blend
Render:
    blender -b -P film/render_film.py -- --scene byg_scene --kvalitet fuld
Storyboard:
    blender -b -P film/storyboard.py -- --scene byg_scene
"""
import importlib
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HER = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if HER not in sys.path:
    sys.path.insert(0, HER)
import gg65_scene as S        # noqa: E402
import gg_geo as G            # noqa: E402
import gg_indretning as IND   # noqa: E402
import gg_kamera as KAM       # noqa: E402
import gg_materialer as MAT   # noqa: E402

for _m in (MAT, G, IND, KAM, S):
    importlib.reload(_m)

FPS = 25
OJE = 1.62
CC = 3.7
ZG = 0.30
TITEL = "Garden Grid: byg videre"
FILMNAVN = "byggefilm"


def m(tag, rum=None, tek=None, rot=0, inv=None):
    """Et modul. inv: møbelsæt (se HJEM), der drejes med modulet."""
    return dict(tag=tag, rum=rum, tek=tek, rot=rot, inv=inv)


# --- Trinene -----------------------------------------------------------------------------
# Regler for alle trin (tjekkes af regler() ved hver kørsel):
#  * man kan gå mellem alle åbne moduler uden at træde ned på græsset (teknikvægge og kabiner spærrer),
#  * Sanctuary, Work Core og Shelter har facaden ud mod et åbent modul, Sanctuary mod et soldæk,
#  * et Grow Core/orangeri har mindst én dør ud mod et åbent modul,
#  * er der solceller, er der også en Tech-Core (teknikvæg med "t" eller Utility Core).
# rot: 0..3 = ryggen (teknikvæg, kabinens bagside, højbedene) mod nord, vest, syd, øst; facaden modsat.
L1 = {(0, 0): m("sol", tek="1t2")}
L2 = {**L1, (1, 0): m("daek", inv="solseng")}
L3 = {**L2, (2, 0): m("lamel", rot=3, inv="lounge")}
L4 = {(0, 0): m("sol", "sanctuary", rot=1, inv="sov"), (1, 0): m("daek", inv="solseng"),
      (2, 0): m("lamel", tek="ut1", rot=3, inv="lounge")}
L5 = {**L4, (2, 0): m("sol", tek="ut1", rot=3, inv="lounge"), (1, 1): m("daek", inv="spise")}
L6 = {**L5, (2, 1): m("lamel", inv="cafe"), (2, 2): m("daek", inv="daybed")}
L7a = {**L6, (1, 2): m("glas", "grow", rot=0, inv="grow")}
L7b = {**L7a, (0, 2): m("glas", "grow", rot=0, inv="grow"), (0, 1): m("daek", tek="ppp", rot=1)}
# lav om: en lang række med kabinerne bagerst og et soldæk hele vejen langs fronten
L8 = {(-1, 1): m("glas", "grow", rot=0, inv="grow"), (0, 1): m("glas", "grow", rot=0, inv="grow"),
      (1, 1): m("sol", "sanctuary", rot=0, inv="sov"), (2, 1): m("sol", tek="ut1", rot=0, inv="lounge"),
      (3, 1): m("lamel", inv="cafe"),
      (-1, 0): m("daek", tek="ppp", rot=1), (0, 0): m("daek", inv="daybed"), (1, 0): m("daek", inv="solseng"),
      (2, 0): m("daek", inv="spise")}
# U-form om en gårdhave af soldæk
L9 = {(0, 0): m("sol", tek="ut1", rot=0, inv="lounge"), (0, 1): m("sol", "sanctuary", rot=1, inv="sov"),
      (0, 2): m("glas", "grow", rot=1, inv="grow"), (1, 2): m("glas", "grow", rot=0, inv="grow"),
      (2, 2): m("lamel", inv="daybed"), (2, 1): m("lamel", inv="cafe"), (2, 0): m("daek", inv="solseng"),
      (1, 1): m("daek", inv="spise"), (1, 0): m("daek", tek="ppp", rot=2)}
# det store anlæg med alle modultyper og en soldæk-terrasse foran
L10 = {**L9, (1, 0): m("daek"), (3, 0): m("sol", "work", rot=3, inv="kontor"),
       (3, 1): m("sol", tek="1tu", rot=3), (3, 2): m("sol", "utility", rot=0),
       (-1, 0): m("sol", "shelter", rot=1, inv="atelier"),
       (0, -1): m("daek"), (1, -1): m("daek", tek="ppp", rot=2)}

RYG = [(0, 1), (-1, 0), (0, -1), (1, 0)]


def regler(celler):
    """Tjek trinets layout mod reglerne øverst. Returnerer en liste med brud (tom = i orden)."""
    brud = []
    aaben = {k for k, c in celler.items() if c["rum"] in (None, "utility")}

    def spaerret(a, b):          # kanten mellem nabocellerne a og b har en teknikvæg eller et skur
        for x, y in ((a, b), (b, a)):
            c = celler.get(x)
            if c and (c["tek"] or c["rum"] == "utility"):
                d = RYG[c["rot"]]
                if (x[0] + d[0], x[1] + d[1]) == y:
                    return True
        return False

    def naboer(k):
        return [(k[0] + d[0], k[1] + d[1]) for d in RYG]

    if aaben:                    # alle åbne moduler hænger sammen
        start = next(iter(aaben))
        set_, stak = {start}, [start]
        while stak:
            k = stak.pop()
            for n in naboer(k):
                if n in aaben and n not in set_ and not spaerret(k, n):
                    set_.add(n)
                    stak.append(n)
        if set_ != aaben:
            brud.append(f"åbne moduler hænger ikke sammen: {sorted(aaben - set_)}")

    def ud_mod(k):
        d = RYG[celler[k]["rot"]]
        return (k[0] - d[0], k[1] - d[1])

    for k, c in celler.items():
        if c["rum"] in ("sanctuary", "work", "shelter"):
            f = ud_mod(k)
            if f not in aaben or spaerret(k, f):
                brud.append(f"{c['rum']} {k}: facaden vender ikke ud mod et åbent modul")
            elif c["rum"] == "sanctuary" and celler[f]["tag"] != "daek":
                brud.append(f"sanctuary {k}: facaden vender ikke ud mod et soldæk")
        if c["tag"] == "daek" and (c["rum"] or (c["tek"] and "t" in c["tek"])):
            brud.append(f"dæk {k} kan ikke have kabine eller teknik")
    groende = {k for k, c in celler.items() if c["rum"] == "grow"}
    set_ = set()
    for k in groende:
        if k in set_:
            continue
        gruppe, stak = {k}, [k]
        while stak:
            x = stak.pop()
            for n in naboer(x):
                if n in groende and n not in gruppe:
                    gruppe.add(n)
                    stak.append(n)
        set_ |= gruppe
        if not any(ud_mod(g) in aaben and not spaerret(g, ud_mod(g)) for g in gruppe):
            brud.append(f"grow {sorted(gruppe)}: ingen dør ud mod et åbent modul")
    if any(c["tag"] == "sol" for c in celler.values()) and not any(
            (c["tek"] and "t" in c["tek"]) or c["rum"] == "utility" for c in celler.values()):
        brud.append("solceller uden Tech-Core")
    return brud


# t: start (sek.), D: byggetid, ud: tid til at løfte dele af
TRIN = [
    dict(t=0.0, celler={}),
    dict(t=4.0, celler=L1, D=5.5),
    dict(t=11.0, celler=L2, D=3.2),
    dict(t=16.0, celler=L3, D=3.4),
    dict(t=21.0, celler=L4, D=4.2),
    dict(t=27.0, celler=L5, D=4.2),
    dict(t=33.0, celler=L6, D=3.8),
    dict(t=38.0, celler=L7a, D=2.6),
    dict(t=41.0, celler=L7b, D=2.4),
    dict(t=44.0, celler=L8, D=4.0, ud=1.4),
    dict(t=50.0, celler=L9, D=4.0, ud=1.3),
    dict(t=56.0, celler=L10, D=6.0),
]
SLUT = 72.5
AFTEN = (64.5, SLUT)        # solen går fra eftermiddag til aften
SOL_FRA, SOL_TIL = 15.0, 19.25
KORT_TID = 63.5             # storyboardets kort: det store anlæg i dagslys
KORT_OMRAADE = (-7.5, -7.5, 18.6, 14.9)

TEKSTER = [
    (4.6, 10.6, "Start med ét modul"),
    (11.4, 15.7, "Byg videre, når du vil"),
    (16.4, 20.7, "Lameller giver skygge"),
    (21.6, 26.7, "Et soveværelse i haven"),
    (27.6, 32.7, "Skift tag, når du vil"),
    (33.6, 37.7, "Skygge og sol, side om side"),
    (38.6, 43.7, "Dyrk dine egne tomater"),
    (44.6, 49.7, "Lav om, når livet ændrer sig"),
    (50.6, 55.7, "Samme dele, nye muligheder"),
    (56.8, 64.4, "Byg det, der passer til dig"),
    (66.0, SLUT, "Garden Grid"),
]

# fmt: off
SCENER = [
    (0.0,  4.0,  "Tom plæne", "Sommereftermiddag i en have. Kameraet glider ind over plænen.", 3.0),
    (4.0,  11.0, "Ét modul", "Jordskruer, bundramme, gulv, søjler, remme og solpaneler falder på plads. Bagerst en teknikvæg med Tech-Core.", 10.5),
    (11.0, 16.0, "Et soldæk", "Ved siden af: skruer, bundramme og gulv. Et soldæk uden tag med to liggestole og en parasol.", 15.5),
    (16.0, 21.0, "Lameller", "Et tredje modul med lameller og lounge. Man går fra modul til modul over dækket.", 20.5),
    (21.0, 27.0, "Sanctuary", "Det første modul bliver et soveværelse med døren ud til soldækket. Teknikvæggen flytter over til loungen.", 26.5),
    (27.0, 33.0, "Skift tag", "Lamellerne over loungen skiftes til solceller, og et soldæk med spisebord kommer til bagved.", 32.5),
    (33.0, 38.0, "Skygge og sol", "Et lamelmodul med cafébord og et soldæk med daybed mod nord.", 37.6),
    (38.0, 44.0, "Grow Core og orangeri", "To Grow Cores bliver ét orangeri med døre ud til dækkene. Et dæk med plantekasser binder det sammen.", 43.6),
    (44.0, 50.0, "Lav om: én lang række", "Delene løfter sig og samler sig igen: kabinerne på en række og et soldæk hele vejen langs fronten.", 49.6),
    (50.0, 56.0, "Lav om: U-form", "Samme moduler som en U om en gårdhave af soldæk. Sanctuary og orangeri har døren ud til gården.", 55.6),
    (56.0, 64.5, "Alle modultyper", "Shelter, Work Core, Utility Core, en teknikvæg mere og en soldæk-terrasse foran.", 63.5),
    (64.5, 72.5, "Aften", "Kameraet stiger op, solen går ned, og lyset tænder i kabinerne.", 72.0),
]
# fmt: on

# kamera: én rolig kredsbevægelse. Indramningen beregnes for hvert trin ud fra anlæggets størrelse
# (indramning()) og udglattes over flere sekunder, så kameraet aldrig drejer eller zoomer hurtigt.
KAM_LINSE = 26.0
KAM_HOEJDEVINKEL = 24.0                # grader over vandret
KAM_TOP = 50.0                         # højdevinkel til sidst, når kameraet stiger op om aftenen
KAM_STIG = 61.0                        # kameraet begynder at stige
KAM_SLUT_AFSTAND = 0.72                # afstanden til sidst i forhold til indramningen
KAM_RETNING = ((0.0, 216.0), (SLUT, 150.0))   # kameraets retning fra anlægget (grader fra nord)
KAM_FORUD = 1.2                        # kameraet begynder at gøre plads lidt før næste trin
KAM_UDGLATNING = 2.1                   # sekunder

# møbelsættenes hjem: celle og drejning, de er bygget i (verdenskoordinater i gg_indretning)
HJEM = {"sov": ((0, 0), 0), "lounge": ((1, 0), 0), "spise": ((2, 0), 0), "cafe": ((2, 1), 0),
        "daybed": ((2, 2), 0), "grow": ((1, 1), 1), "kontor": ((0, 0), 0), "atelier": ((0, 0), 0),
        "solseng": ((1, 0), 0)}

# byggeorden: (start, slut) som andel af byggetiden, faldhøjde (m), varighed (s)
ORDEN = {0: (0.00, 0.22, 1.9, 0.75), 1: (0.12, 0.28, 1.3, 0.5), 2: (0.20, 0.36, 1.3, 0.55), 3: (0.30, 0.48, 1.1, 0.55),
         4: (0.42, 0.56, 2.2, 0.55), 5: (0.50, 0.64, 1.6, 0.55), 6: (0.55, 0.68, 1.6, 0.5), 7: (0.62, 0.82, 1.6, 0.6),
         8: (0.72, 0.90, 1.4, 0.6), 9: (0.80, 0.95, 0.0, 0.5), 10: (0.84, 1.00, 0.0, 0.6)}


def f_af(t):
    return 1 + round(t * FPS)


# --- Møbler og planter ---------------------------------------------------------------------
def celle_centrum(i, j):
    return Vector((i * CC + CC / 2, j * CC + CC / 2, 0))


def inventar_matrix(navn, i, j, rot):
    (hi, hj), hrot = HJEM[navn]
    return (Matrix.Translation(celle_centrum(i, j)) @ Matrix.Rotation(math.radians((rot - hrot) * 90), 4, "Z")
            @ Matrix.Translation(-celle_centrum(hi, hj)))


def kontor(coll, M, rng):
    """Work Core: plante, tæppe og lampe (skrivebord og reol er en del af modulet)."""
    G.kasse("kontor_taeppe", 1.6, 1.2, 0.01, M["jute"] if "jute" in M else M["taeppe"], 1.4, 1.5, ZG, coll, 0.004)
    G.cylinder("kontor_krukke", 0.2, 0.16, 0.42, M["terracotta"], 0.5, 0.55, ZG, coll)
    G.stueplante("kontor_plante", 0.5, 0.55, ZG + 0.4, 1.2, coll, M, rng)
    G.cylinder("kontor_lampefod", 0.01, 0.01, 1.35, M["messing"], 0.45, 2.55, ZG, coll)
    G.cylinder("kontor_skaerm", 0.12, 0.18, 0.24, M["skaerm"], 0.45, 2.55, ZG + 1.35, coll, lukket=False)
    G.punktlys("kontor_lys", 0.45, 2.55, ZG + 1.43, coll, 18)


def atelier(coll, M, rng):
    """Shelter som havestue: tæppe, to rattanstole, bord med lanterne, plante og lampe."""
    G.kasse("atelier_taeppe", 2.0, 1.5, 0.01, M["taeppe_lyst"], 1.85, 1.55, ZG, coll, 0.004)
    for k, (x, rz) in enumerate(((1.2, 0.5), (2.5, -0.5))):
        G.kasse(f"atelier_stol{k}", 0.7, 0.7, 0.38, M["rattan"], x, 1.3, ZG, coll, 0.06, rotz=rz)
        G.kasse(f"atelier_ryg{k}", 0.7, 0.16, 0.45, M["rattan"], x - math.sin(rz) * 0.27, 1.3 + math.cos(rz) * 0.27,
                ZG + 0.36, coll, 0.06, rotz=rz)
        G.kasse(f"atelier_hynde{k}", 0.58, 0.58, 0.1, M["stof_terra"], x, 1.3, ZG + 0.38, coll, 0.04, rotz=rz)
    G.cylinder("atelier_bord", 0.3, 0.3, 0.03, M["teak"], 1.85, 0.85, ZG + 0.45, coll, 40)
    G.cylinder("atelier_bordfod", 0.02, 0.02, 0.45, M["sort_metal"], 1.85, 0.85, ZG, coll)
    IND.lanterne("atelier_lanterne", 1.85, 0.85, ZG + 0.48, coll, M, 0.26)
    G.cylinder("atelier_krukke", 0.22, 0.17, 0.44, M["terracotta"], 3.2, 2.55, ZG, coll)
    G.stueplante("atelier_plante", 3.2, 2.55, ZG + 0.42, 1.3, coll, M, rng)
    G.cylinder("atelier_lampefod", 0.01, 0.01, 1.35, M["messing"], 0.4, 2.6, ZG, coll)
    G.cylinder("atelier_skaerm", 0.12, 0.18, 0.24, M["skaerm"], 0.4, 2.6, ZG + 1.35, coll, lukket=False)
    G.punktlys("atelier_lys", 0.4, 2.6, ZG + 1.43, coll, 18)


def solseng(coll, M, rng):
    """Soldæk: to liggestole med hynder, sidebord med lanterne, parasol og krukker (bygget i celle (1,0))."""
    z = ZG
    for k, x in enumerate((4.8, 6.3)):
        G.kasse(f"liggestol{k}", 0.68, 1.95, 0.26, M["teak"], x, 1.75, z, coll, 0.015)
        G.kasse(f"liggestol_hynde{k}", 0.62, 1.3, 0.07, M["stof"], x, 1.42, z + 0.26, coll, 0.03)
        G.kasse(f"liggestol_ryg{k}", 0.62, 0.68, 0.07, M["stof"], x, 2.33, z + 0.46, coll, 0.03,
                rot=(math.radians(38), 0, 0))
        G.kasse(f"liggestol_pude{k}", 0.42, 0.13, 0.26, M["puder"], x, 2.47, z + 0.56, coll, 0.06,
                rot=(math.radians(-52), 0, rng.normal() * 0.08))
        G.kasse(f"haandklaede{k}", 0.5, 0.36, 0.035, M["uld"] if k else M["stof_terra"], x + 0.02, 1.05, z + 0.33,
                coll, 0.012, rotz=rng.normal() * 0.1)
    G.cylinder("sidebord_sol", 0.22, 0.22, 0.03, M["teak"], 5.55, 2.25, z + 0.42, coll, 40)
    G.cylinder("sidebord_sol_fod", 0.02, 0.02, 0.42, M["sort_metal"], 5.55, 2.25, z, coll)
    G.cylinder("sol_karaffel", 0.045, 0.06, 0.24, M["glas"], 5.48, 2.2, z + 0.45, coll)
    G.cylinder("sol_glas", 0.035, 0.03, 0.11, M["glas"], 5.65, 2.32, z + 0.45, coll, 24, lukket=False)
    IND.lanterne("sol_lanterne", 5.62, 2.12, z + 0.45, coll, M, 0.22)
    # parasol i det bageste hjørne, så den ikke skjuler modulerne bagved
    px, py = 6.95, 3.0
    G.cylinder("parasol_fod", 0.22, 0.24, 0.07, M["beton"], px, py, z, coll, 32)
    G.cylinder("parasol_stang", 0.02, 0.02, 2.15, M["teak"], px, py, z, coll, 16)
    G.cylinder("parasol_skaerm", 0.03, 1.1, 0.36, M["linned"], px, py, z + 1.82, coll, 48, lukket=False)
    G.cylinder("parasol_skaerm_under", 0.03, 1.08, 0.35, M["linned"], px, py, z + 1.815, coll, 48, lukket=False)
    # krukker i de forreste hjørner
    G.cylinder("sol_krukke0", 0.31, 0.24, 0.62, M["krukke"], 7.05, 0.4, z, coll)
    G.loevtrae("sol_oliven", 7.05, 0.4, 1.8, coll, M, rng, 2500, 0.035)
    G.cylinder("sol_krukke1", 0.24, 0.19, 0.46, M["terracotta"], 4.05, 0.4, z, coll)
    G.lavendel("sol_lavendel", 4.05, 0.4, z + 0.46, 0.45, coll, M, rng)


def inventar_kilder(M, rng, foraelder):
    """Byg hvert møbelsæt én gang i sin hjemcelle og gem det som en samling til instanser."""
    kilder = {}

    def ny(navn):
        c = bpy.data.collections.new("Inv_" + navn)
        foraelder.children.link(c)
        kilder[navn] = c
        return c

    IND.sanctuary(ny("sov"), M, rng)
    IND.lounge(ny("lounge"), M, rng)
    IND.spiseplads(ny("spise"), M, rng)
    IND.grow(ny("grow"), M, rng)
    kontor(ny("kontor"), M, rng)
    atelier(ny("atelier"), M, rng)
    solseng(ny("solseng"), M, rng)
    # lamelrummet deles i cafébordet (2,1) og daybed (2,2)
    tmp = ny("cafe")
    IND.lamelrum(tmp, M, rng)
    dag = ny("daybed")
    for ob in list(tmp.objects):
        y = ob.matrix_world.translation.y
        if ob.type == "MESH" and ob.data.vertices:
            y = (ob.matrix_world @ Vector(np.mean([v.co[:] for v in ob.data.vertices], axis=0))).y
        if y > 7.4:
            tmp.objects.unlink(ob)
            dag.objects.link(ob)
    return kilder


def plantekasse_planter(M, rng, foraelder, jord):
    """Rigtige planter i plantekasserne (i stedet for CAD-kuglerne), bygget i delens egne koordinater."""
    (x0, y0, x1, y1, z) = jord
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    varianter = []
    for v in range(3):
        c = bpy.data.collections.new(f"Plantekasse_v{v}")
        foraelder.children.link(c)
        if v == 0:
            for k in range(3):
                G.lavendel(f"pk_lavendel{k}", x0 + (k + 0.5) * (x1 - x0) / 3, cy, z, 0.36, c, M, rng)
        elif v == 1:
            G.prydgraes("pk_graes", cx, cy, z, 0.75, c, M, rng)
            G.urter("pk_urter", x0 + 0.03, y0 + 0.03, x1 - 0.03, y1 - 0.03, z, c, M, rng, 0.2)
        else:
            for k in range(2):
                G.busk(f"pk_blomst{k}", x0 + (k + 0.5) * (x1 - x0) / 2, cy, z + 0.12, 0.2, c, M["blomst"], rng, 900, 0.03)
            G.urter("pk_urter2", x0 + 0.03, y0 + 0.03, x1 - 0.03, y1 - 0.03, z, c, M, rng, 0.15)
        varianter.append(c)
    return varianter


def jord_boks(dele, navn):
    """Jordfladen i en plantekasse (lokale meter): x0, y0, x1, y1, top-z."""
    P = np.concatenate([pos for mat, pos, _, _ in dele[navn] if mat == "jord"]) * S.MM
    return P[:, 0].min(), P[:, 1].min(), P[:, 0].max(), P[:, 1].max(), P[:, 2].max()


# --- Dele pr. trin og sammenligning ---------------------------------------------------------
def trin_dele(maal, celler, pk_varianter):
    """Dele (inkl. møbler og plantekasse-planter) for et trin: [(navn, Matrix, kategori)]."""
    if not celler:
        return []
    ud = S.dele_liste(maal, {k: {kk: v[kk] for kk in ("tag", "rum", "tek", "rot")} for k, v in celler.items()})
    ekstra = []
    for mesh, mat, kat in ud:
        if mesh == "tek_plantekasse":
            t = mat.translation
            v = int(abs(round(t.x * 7 + t.y * 3 + mat.to_euler().z * 5))) % len(pk_varianter)
            ekstra.append((f"@pk{v}", mat.copy(), 9))
    for (i, j), c in celler.items():
        if c.get("inv"):
            ekstra.append(("@" + c["inv"], inventar_matrix(c["inv"], i, j, c["rot"]), 10))
    return ud + ekstra


def noegle(navn, mat):
    t = mat.translation
    return (navn, round(t.x, 2), round(t.y, 2), round(t.z, 2))


def ens(a, b):
    return all(abs(a[r][c] - b[r][c]) < 1e-4 for r in range(4) for c in range(4))


# --- Animation ---------------------------------------------------------------------------
class Del:
    def __init__(self, ob, navn, mat, kat):
        self.ob, self.navn, self.mat, self.kat = ob, navn, mat, kat
        self.keys = []          # (frame, interpolation, easing)
        self.rot = mat.to_euler("XYZ")

    def slags(self):
        """Dele af samme slags kan flytte over i hinandens pladser (plantekasse-varianter tæller som én slags)."""
        return "@pk" if self.navn.startswith("@pk") else self.navn


def ny_del(navn, mat, kat, lib, inv, pk, coll):
    if navn.startswith("@"):
        ob = bpy.data.objects.new(navn[1:], None)
        ob.instance_type = "COLLECTION"
        ob.instance_collection = inv[navn[1:]] if not navn.startswith("@pk") else pk[int(navn[3:])]
    else:
        ob = bpy.data.objects.new(navn, lib[navn])
    ob.matrix_world = mat
    ob.rotation_mode = "XYZ"
    coll.objects.link(ob)
    return Del(ob, navn, mat, kat)


def saet_synlig(ob, synlig, f):
    ob.hide_render = not synlig
    ob.hide_viewport = not synlig
    ob.keyframe_insert("hide_render", frame=f)
    ob.keyframe_insert("hide_viewport", frame=f)


def key_tr(d, f, loc, rot, skala, interp="CONSTANT", easing="AUTO"):
    """Nøglebillede på delens placering. interp/easing gælder bevægelsen fra dette billede til det næste."""
    if d.keys and f <= d.keys[-1][0]:
        f = d.keys[-1][0] + 1
    ob = d.ob
    ob.location, ob.rotation_euler, ob.scale = loc, rot, skala
    ob.keyframe_insert("location", frame=f)
    ob.keyframe_insert("rotation_euler", frame=f)
    ob.keyframe_insert("scale", frame=f)
    d.keys.append((f, interp, easing))
    return f


NUL = Vector((0.0, 0.0, 0.0))
# omlægning som "eksploderet tegning": hvor højt hver kategori løfter sig (m), så delene ligger i lag
LOEFT = {0: 0.3, 1: 0.55, 2: 0.8, 3: 1.1, 9: 1.5, 10: 1.5, 8: 1.9, 4: 2.2, 5: 2.8, 6: 3.1, 7: 3.5}


def _rot_naer(q, ref):
    """Euler-vinkler for q, der ligger tættest på ref (så en drejning tager den korte vej)."""
    return q.to_euler("XYZ", ref)


def anim_ind(d, t0, hoejde=None, fra_skala=None):
    """Ny del: svæver blødt ned på plads (skruer drejes i, møbler og planter vokser frem)."""
    _, _, H, dur = ORDEN[d.kat]
    H = H if hoejde is None else hoejde
    loc, q, sk = d.mat.decompose()
    rot = d.rot = q.to_euler("XYZ")
    f0 = f_af(t0)
    saet_synlig(d.ob, False, max(1, f0 - 1))
    saet_synlig(d.ob, True, f0)
    if d.navn.startswith("@"):                      # møbler og planter: vokser frem med et lille overshoot
        f0 = key_tr(d, f0, loc, rot, Vector((0.001, 0.001, 0.001)), "BACK", "EASE_OUT")
        key_tr(d, f0 + round(0.9 * FPS), loc, rot, sk)
    elif d.navn == "skrue":                         # skrues ned i jorden
        r0 = rot.copy()
        r0.z -= 4 * math.pi
        f0 = key_tr(d, f0, loc + Vector((0, 0, H)), r0, sk, "SINE", "EASE_OUT")
        key_tr(d, f0 + round(dur * 1.5 * FPS), loc, rot, sk)
    else:                                           # svæver ned og lander blødt
        s0 = sk * (fra_skala or 1.0)
        f0 = key_tr(d, f0, loc + Vector((0, 0, H)), rot, s0, "QUINT", "EASE_OUT")
        key_tr(d, f0 + round(dur * 1.9 * FPS), loc, rot, sk)


def anim_ud(d, t0, dur=1.0):
    """Del der skal væk: løfter sig roligt og svinder ind."""
    loc, q, sk = d.mat.decompose()
    rot = d.rot
    f0 = key_tr(d, f_af(t0), loc, rot, sk, "CUBIC", "EASE_IN")
    r1 = rot.copy()
    if d.navn == "skrue":
        r1.z += 3 * math.pi
    f1 = key_tr(d, f0 + round(dur * FPS), loc + Vector((0, 0, 1.6)), r1, sk * 0.001)
    saet_synlig(d.ob, False, f1 + 1)


def anim_flyt(d, ny_mat, t0, loeft=0.7, dur=None):
    """Samme del flytter (eller drejer) til en ny plads: løfter sig, glider over i en bue og sætter sig."""
    loc0, _, sk = d.mat.decompose()
    loc1, q1, sk1 = ny_mat.decompose()
    r0 = d.rot
    r1 = _rot_naer(q1, r0)
    afst = (loc1 - loc0).length
    dur = dur or (1.0 + min(1.2, afst * 0.12))
    op = Vector((0, 0, loeft))
    f0 = key_tr(d, f_af(t0), loc0, r0, sk, "SINE", "EASE_IN_OUT")
    f1 = key_tr(d, f0 + round(0.32 * dur * FPS), loc0 + op, r0, sk, "SINE", "EASE_IN_OUT")
    f2 = key_tr(d, f1 + round(0.46 * dur * FPS), loc1 + op, r1, sk1, "QUART", "EASE_OUT")
    key_tr(d, f2 + round(0.32 * dur * FPS), loc1, r1, sk1)
    d.mat, d.rot = ny_mat, r1


def anim_eksploder(d, ny_mat, ta, faser):
    """Omlægning: delen løfter sig til sit lag, glider sammen med alle de andre til den nye plads og lægger
    sig på plads nedefra og op (skruer først, tag sidst). ny_mat=None: delen forsvinder i luften."""
    t_op, t_glid, t_ned, glid = faser
    loc0, _, sk = d.mat.decompose()
    h = Vector((0, 0, LOEFT.get(d.kat, 2.0)))
    r0 = d.rot
    start = t_op + 0.45 * (1 - d.kat / 10)           # taget løfter sig først
    f0 = key_tr(d, f_af(start), loc0, r0, sk, "SINE", "EASE_IN_OUT")
    rr = r0.copy()
    if d.navn == "skrue":
        rr.z += 2 * math.pi
    if ny_mat is None:
        f1 = key_tr(d, f_af(start + 0.9), loc0 + h, rr, sk, "CUBIC", "EASE_IN")
        f2 = key_tr(d, f1 + round(0.7 * FPS), loc0 + h + Vector((0, 0, 0.6)), rr, sk * 0.001)
        saet_synlig(d.ob, False, f2 + 1)
        return
    loc1, q1, sk1 = ny_mat.decompose()
    r1 = _rot_naer(q1, rr)
    f1 = key_tr(d, f_af(start + 0.9), loc0 + h, rr, sk, "SINE", "EASE_IN_OUT")
    key_tr(d, max(f1 + 1, f_af(t_glid)), loc0 + h, rr, sk, "SINE", "EASE_IN_OUT")
    f3 = key_tr(d, f_af(t_glid + glid), loc1 + h, r1, sk1, "SINE", "EASE_IN_OUT")
    ned = t_ned + 0.13 * d.kat                       # skruer først, tag sidst
    rl = r1.copy()
    if d.navn == "skrue":
        rl.z -= 2 * math.pi
    f4 = key_tr(d, max(f3 + 1, f_af(ned)), loc1 + h, r1, sk1, "QUINT", "EASE_OUT")
    key_tr(d, f4 + round(1.0 * FPS), loc1, r1 if d.navn != "skrue" else rl, sk1)
    d.mat, d.rot = ny_mat, (r1 if d.navn != "skrue" else rl)


def anim_ind_eksploderet(d, faser):
    """Ny del i en omlægning: dukker op i sit lag, mens de andre glider, og lægger sig på plads med sin kategori."""
    t_op, t_glid, t_ned, glid = faser
    loc, q, sk = d.mat.decompose()
    rot = d.rot = q.to_euler("XYZ")
    h = Vector((0, 0, LOEFT.get(d.kat, 2.0)))
    f0 = f_af(t_glid + glid * 0.45)
    saet_synlig(d.ob, False, max(1, f0 - 1))
    saet_synlig(d.ob, True, f0)
    f0 = key_tr(d, f0, loc + h, rot, sk * 0.001, "BACK", "EASE_OUT")
    f1 = key_tr(d, f0 + round(0.6 * FPS), loc + h, rot, sk, "QUINT", "EASE_OUT")
    ned = t_ned + 0.13 * d.kat
    f2 = key_tr(d, max(f1 + 1, f_af(ned)), loc + h, rot, sk, "QUINT", "EASE_OUT")
    key_tr(d, f2 + round(1.0 * FPS), loc, rot, sk)


def efterbehandl(d):
    """Sæt interpolation pr. keyframe (bevægelse ind/ud), og hold værdien mellem animationerne."""
    plan = {f: (i, e) for f, i, e in d.keys}
    for fc in KAM._fcurves(d.ob):
        if fc.data_path.startswith("hide"):
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
            continue
        for kp in fc.keyframe_points:
            i, e = plan.get(int(round(kp.co.x)), ("CONSTANT", "AUTO"))
            kp.interpolation = i
            if i not in ("CONSTANT", "LINEAR", "BEZIER"):
                kp.easing = e
            if i == "BACK":
                kp.back = 1.2


def par_af(gamle, nye):
    """Par dele, der skal væk, med nye pladser for samme slags del (nærmeste først)."""
    par, brugt_g, brugt_n = [], set(), set()
    kand = []
    for ig, g in enumerate(gamle):
        for i_n, (navn, mat, kat) in enumerate(nye):
            if g.slags() == ("@pk" if navn.startswith("@pk") else navn):
                kand.append(((g.mat.translation - mat.translation).length, ig, i_n))
    for _, ig, i_n in sorted(kand):
        if ig in brugt_g or i_n in brugt_n:
            continue
        brugt_g.add(ig)
        brugt_n.add(i_n)
        par.append((gamle[ig], nye[i_n]))
    return par, [g for k, g in enumerate(gamle) if k not in brugt_g], [n for k, n in enumerate(nye) if k not in brugt_n]


def byg_tidslinje(maal, lib, inv, pk, coll):
    aktive = {}           # noegle -> [Del]
    alle = []
    for n, tr in enumerate(TRIN):
        t = tr["t"]
        brud = regler(tr["celler"])
        if brud:
            raise SystemExit(f"Trin {n} bryder reglerne: " + "; ".join(brud))
        nye = trin_dele(maal, tr["celler"], pk)
        grp = {}
        for navn, mat, kat in nye:
            grp.setdefault(noegle(navn, mat), []).append((navn, mat, kat))
        gamle, rest, ny_aktive = [], [], {}
        for k in set(aktive) | set(grp):
            gl = list(aktive.get(k, []))
            for navn, mat, kat in grp.get(k, []):          # de dele, der står præcis som før, bliver stående
                match = next((d for d in gl if ens(d.mat, mat)), None)
                if match is not None:
                    gl.remove(match)
                    ny_aktive.setdefault(k, []).append(match)
                else:
                    rest.append((navn, mat, kat))
            gamle += gl
        # resten: samme slags del flytter (eller drejer) over på en ny plads; ellers væk eller ny
        par, fjern, tilf = par_af(gamle, rest)
        tilfoej = []
        for navn, mat, kat in tilf:
            d = ny_del(navn, mat, kat, lib, inv, pk, coll)
            alle.append(d)
            tilfoej.append(d)
            ny_aktive.setdefault(noegle(navn, mat), []).append(d)
        for d, (navn, mat, kat) in par:
            ny_aktive.setdefault(noegle(navn, mat), []).append(d)
        D = tr.get("D", 3.0)
        if len(par) >= 25:
            # omlægning: eksploderet tegning, hvor alle dele glider til deres nye plads samtidig
            faser = (t, t + 1.5, t + 3.1, 1.5)       # løft, glid (start), læg ned (start), glidetid
            for d, (navn, mat, kat) in par:
                anim_eksploder(d, mat, t, faser)
            for d in fjern:
                anim_eksploder(d, None, t, faser)
            for d in tilfoej:
                anim_ind_eksploderet(d, faser)
            print(f"Trin {n} ({t:.0f} s): omlægning, {len(par)} dele flytter, {len(tilfoej)} nye, {len(fjern)} væk")
        else:
            ud_tid = tr.get("ud", 0.9) if fjern else 0.0
            fjern.sort(key=lambda d: (-d.kat, d.mat.translation.x + d.mat.translation.y))
            for k, d in enumerate(fjern):
                anim_ud(d, t + ud_tid * 0.75 * (k / max(1, len(fjern) - 1)))
            tb = t + (ud_tid * 0.8 if fjern else 0.0)
            par.sort(key=lambda p: (-p[0].kat, p[0].mat.translation.x))
            for k, (d, (navn, mat, kat)) in enumerate(par):
                drej = (d.mat.translation - mat.translation).length < 0.05
                anim_flyt(d, mat, tb + 0.06 * k, 0.35 if drej else 0.9)
            # byg: kategori for kategori, i en diagonal fejning hen over anlægget
            pr_kat = {}
            for d in tilfoej:
                pr_kat.setdefault(d.kat, []).append(d)
            for kat, ds in pr_kat.items():
                w0, w1, _, dur = ORDEN[kat]
                ds.sort(key=lambda d: (d.mat.translation.x + 0.7 * d.mat.translation.y))
                for k, d in enumerate(ds):
                    s = tb + D * (w0 + (w1 - w0) * (k / max(1, len(ds) - 1))) - dur * 0.5
                    anim_ind(d, max(tb, s))
            print(f"Trin {n} ({t:.0f} s): {len(tilfoej)} nye dele, {len(fjern)} væk, {len(par)} flytter/drejer")
        aktive = ny_aktive
    for d in alle:
        efterbehandl(d)
    return alle


# --- Kamera --------------------------------------------------------------------------------
def _blid(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def indramning(celler, az, el, fyld=0.74, top=2.9):
    """Centrum og afstand, så hele anlægget (celler) fylder 'fyld' af billedet set fra az/el (grader)."""
    if not celler:
        celler = L1
    xs = [v for (i, j) in celler for v in (i * CC, (i + 1) * CC)]
    ys = [v for (i, j) in celler for v in (j * CC, (j + 1) * CC)]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    c = np.array([(x0 + x1) / 2, (y0 + y1) / 2, 1.0])
    a, e = math.radians(az), math.radians(el)
    d = np.array([math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])
    fw = -d
    hojre = np.cross(fw, [0, 0, 1.0])
    hojre /= np.linalg.norm(hojre)
    op = np.cross(hojre, fw)
    th = math.tan(math.atan(18 / KAM_LINSE)) * fyld
    tv = math.tan(math.atan(18 * 9 / 16 / KAM_LINSE)) * fyld
    r = 0.0
    for x in (x0, x1):
        for y in (y0, y1):
            for z in (0.0, top):
                p = np.array([x, y, z]) - c
                r = max(r, abs(p @ hojre) / th - p @ fw, abs(p @ op) / tv - p @ fw)
    return c, r


def kamera_bane():
    """Kameraets position og sigtepunkt pr. billede: én rolig kredsbevægelse, der hele tiden har plads til
    anlægget. Indramningen for hvert trin udglattes over flere sekunder, så der aldrig er hurtige ryk."""
    T = np.arange(0, SLUT + 1e-6, 1 / FPS)
    az = np.interp(T, [k[0] for k in KAM_RETNING], [k[1] for k in KAM_RETNING])
    el = np.array([KAM_HOEJDEVINKEL + (KAM_TOP - KAM_HOEJDEVINKEL) * _blid((t - KAM_STIG) / (SLUT - KAM_STIG)) for t in T])
    C, R = np.zeros((len(T), 3)), np.zeros(len(T))
    for k, t in enumerate(T):
        n = max(i for i, tr in enumerate(TRIN) if tr["t"] <= t + KAM_FORUD)
        # under en omlægning svæver delene i lag op til ca. 6 m: gør plads til dem
        omlaeg = "ud" in TRIN[n] and t < TRIN[n]["t"] + 4.2
        c, r = indramning(TRIN[n]["celler"], az[k], el[k], top=6.6 if omlaeg else 2.9)
        if omlaeg:
            c = c + np.array([0, 0, 0.9])
        if n == 0:                                   # tom plæne: lidt længere væk, glider ind mod det første modul
            r *= 1.0 + 0.7 * (1 - _blid(t / TRIN[1]["t"]))
        C[k], R[k] = c, r
    # Gauss-udglatning (kanterne holdes)
    s = KAM_UDGLATNING * FPS
    x = np.arange(-int(4 * s), int(4 * s) + 1)
    g = np.exp(-0.5 * (x / s) ** 2)
    g /= g.sum()
    pad = len(x) // 2

    def glat(v):
        return np.convolve(np.pad(v, pad, mode="edge"), g, mode="valid")
    C = np.stack([glat(C[:, i]) for i in range(3)], axis=1)
    R = glat(R)
    R *= np.array([1.0 - (1.0 - KAM_SLUT_AFSTAND) * _blid((t - KAM_STIG) / (SLUT - KAM_STIG)) for t in T])
    a, e = np.radians(az), np.radians(el)
    D = np.stack([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)], axis=1)
    return T, C + D * R[:, None], C


def kamera(sc):
    cd = bpy.data.cameras.new("Kamera")
    cd.lens = KAM_LINSE
    cd.sensor_width = 36
    cd.clip_start, cd.clip_end = 0.1, 800
    ob = bpy.data.objects.new("Kamera", cd)
    sc.collection.objects.link(ob)
    sc.camera = ob
    maal = bpy.data.objects.new("Kamera_maal", None)
    sc.collection.objects.link(maal)
    tt = ob.constraints.new("TRACK_TO")
    tt.target, tt.track_axis, tt.up_axis = maal, "TRACK_NEGATIVE_Z", "UP_Y"
    T, P, C = kamera_bane()
    for o, V in ((ob, P), (maal, C)):
        o.animation_data_create()
        o.animation_data.action = bpy.data.actions.new(o.name + "_bane")
        for i in range(3):
            fc = o.animation_data.action.fcurve_ensure_for_datablock(o, "location", index=i)
            fc.keyframe_points.add(len(T))
            co = np.empty(2 * len(T))
            co[0::2], co[1::2] = 1 + T * FPS, V[:, i]
            fc.keyframe_points.foreach_set("co", co)
            fc.keyframe_points.foreach_set("interpolation", [1] * len(T))   # LINEAR (et nøglebillede pr. billede)
            fc.update()
    sc.frame_start, sc.frame_end = 1, f_af(SLUT)
    sc.render.fps = FPS
    return ob


# --- Omgivelser: plæne, hæk, træer og skovbryn -----------------------------------------------
def omgivelser(coll, M, rng):
    bpy.ops.mesh.primitive_plane_add(size=1600, location=(0, 0, 0))
    jord = bpy.context.active_object
    jord.name = "Jord"
    jord.data.materials.append(M["graes"])
    for c in jord.users_collection:
        c.objects.unlink(jord)
    coll.objects.link(jord)
    fc = bpy.data.collections.new("Graesfelt_kilde")
    coll.children.link(fc)
    G.graesfelt(fc, M["graesstraa"], rng)
    IND.udeluk(fc)
    G.graes_gn(jord, fc, 29.0, 27.0, (5.5, 4.5), [(900.0, 900.0, 901.0, 901.0)])   # intet undtaget: græs under dækket

    kilder = bpy.data.collections.new("Trae_varianter")
    bpy.context.scene.collection.children.link(kilder)
    tc = bpy.data.collections.new("Traeer")
    coll.children.link(tc)
    birke = []
    for v in range(3):
        c = G.variant_samling(f"Birk_v{v}", kilder)
        G.birk(f"birk_v{v}", 0, 0, 9.0, c, M, rng)
        birke.append(c)
    for k in range(11):
        a = math.radians(15 + k * 33 + rng.normal() * 6)
        d = 31 + rng.random() * 4
        G.instans(f"birk{k}", birke[k % 3], tc, 5.5 + math.sin(a) * d, 5.0 + math.cos(a) * d, 0, rng.random() * 6.28,
                  (8.0 + rng.random() * 2.5) / 9.0)
    buske = []
    for v in range(4):
        c = G.variant_samling(f"Busk_v{v}", kilder)
        G.busk(f"busk_v{v}", 0, 0, 0, 0.8, c, M["busk"], rng, 9000, 0.06)
        buske.append(c)
    k = 0
    while k < 34:
        a = rng.random() * 2 * math.pi
        d = 15 + rng.random() * 9
        x, y = 5.5 + math.sin(a) * d, 5.0 + math.cos(a) * d
        if -8 < x < 19.5 and -8 < y < 15.5:
            continue
        G.instans(f"busk{k}", buske[k % 4], tc, x, y, 0, rng.random() * 6.28, 0.7 + rng.random() * 0.9)
        k += 1
    # bøgehæk rundt om haven
    hk = bpy.data.collections.new("Haek")
    coll.children.link(hk)
    x0, x1, y0, y1 = -24.0, 35.0, -22.0, 32.0
    for (a0, b0, a1, b1) in ((x0, y1 - 0.5, x1, y1 + 0.5), (x0, y0 - 0.5, x1, y0 + 0.5),
                             (x0 - 0.5, y0, x0 + 0.5, y1), (x1 - 0.5, y0, x1 + 0.5, y1)):
        G.kasse("haek_kerne", a1 - a0, b1 - b0, 1.7, M["haekmasse"], (a0 + a1) / 2, (b0 + b1) / 2, 0, hk, 0.3)
    pkt = [(x, y) for x in np.arange(x0, x1, 1.0) for y in (y0, y1)]
    pkt += [(x, y) for y in np.arange(y0, y1, 1.0) for x in (x0, x1)]
    V, Fc, var = G.blad_geo(len(pkt) * 1200, [(x, y, 0.9) for x, y in pkt], [(0.62, 0.62, 0.92)] * len(pkt), 0.1, rng,
                            op_bias=0.2, retning_ud=1.0)
    G.mesh_obj("haek_blade", V, Fc, hk, M["busk"], attrs={"bladvar": var})
    # skovbryn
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
    for k in range(120):
        a = rng.random() * 2 * math.pi
        d = 46 + rng.random() * 35
        G.instans(f"skov{k}", skov[k % 4], sk, 5.5 + math.cos(a) * d, 5.0 + math.sin(a) * d, 0, rng.random() * 6.28,
                  0.8 + rng.random() * 0.6)
    for k in range(80):
        a = rng.random() * 2 * math.pi
        d = 41 + rng.random() * 6
        G.instans(f"underskov{k}", buske[k % 4], sk, 5.5 + math.cos(a) * d, 5.0 + math.sin(a) * d, 0, rng.random() * 6.28,
                  3.5 + rng.random() * 3.0)
    IND.udeluk(kilder)


# --- Aftenlys -------------------------------------------------------------------------------
def aften(sc):
    sky = next(n for n in sc.world.node_tree.nodes if n.bl_idname == "ShaderNodeTexSky")
    sol = bpy.data.objects["Sol"]
    vs = sc.view_settings
    t0, t1 = AFTEN
    n = 12
    for k in range(n + 1):
        u = k / n
        u = u * u * (3 - 2 * u)
        tid = SOL_FRA + (SOL_TIL - SOL_FRA) * u
        alt, az = S.solretning(tid)
        f = f_af(t0 + (t1 - t0) * k / n)
        sky.sun_elevation, sky.sun_rotation = alt, az
        sky.keyframe_insert("sun_elevation", frame=f)
        sky.keyframe_insert("sun_rotation", frame=f)
        d = Vector((math.sin(az) * math.cos(alt), math.cos(az) * math.cos(alt), math.sin(alt)))
        sol.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        sol.keyframe_insert("rotation_euler", frame=f)
        sol.data.energy = 5.0 * (0.55 + 0.45 * min(1.0, math.sin(alt) / math.sin(math.radians(25))))
        sol.data.color = (1.0, 0.93 - 0.25 * u, 0.84 - 0.45 * u)
        sol.data.keyframe_insert("energy", frame=f)
        sol.data.keyframe_insert("color", frame=f)
        vs.exposure = 1.3 * u
        vs.keyframe_insert("exposure", frame=f)
    # lamper og lys i kabinerne skrues op, når det bliver aften (gælder alle instanser af møbelsættene)
    for ld in {o.data for o in bpy.data.objects if o.type == "LIGHT" and o.data.type == "POINT"}:
        e = ld.energy
        ld.keyframe_insert("energy", frame=f_af(t0))
        ld.energy = e * 3.0
        ld.keyframe_insert("energy", frame=f_af(t1))
        ld.energy = e


# --- Samlet ---------------------------------------------------------------------------------
def main():
    a = S.argv()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    M = MAT.alle_materialer()
    maal, j, binb = S.laes_glb(S.DELE_JSON)
    dele = S.laes_primitiver(j, binb)
    lib = S.byg_bibliotek(dele, M)
    lib["tek_plantekasse"] = S.lav_mesh("tek_plantekasse_uden", dele["tek_plantekasse"], M, skjul=("plante",))
    rng = np.random.default_rng(11)
    kilder = S.samling("Kilder")
    inv = inventar_kilder(M, rng, kilder)
    pk = plantekasse_planter(M, rng, kilder, jord_boks(dele, "tek_plantekasse"))
    IND.udeluk(kilder)
    S.himmel_og_sol(sc)
    omgivelser(S.samling("Have"), M, rng)
    byg_tidslinje(maal, lib, inv, pk, S.samling("Anlaeg"))
    kamera(sc)
    S.render_indstillinger(sc)
    aften(sc)
    if "--gem" in a:
        sti = os.path.abspath(a[a.index("--gem") + 1])
        bpy.ops.wm.save_as_mainfile(filepath=sti, compress=True)
        print("Gemt:", sti)


if __name__ == "__main__":
    main()
