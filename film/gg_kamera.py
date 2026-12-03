"""
Kamera: man går ud af huset, over plænen til Sanctuary, kigger ind i soveværelset, går langs
anlægget og op på dækket, under lamellerne og ind i Grow Core - og letter så som en drone
og ser det hele fra oven.

Nøglepunkter: (sekund, kameraets position, punktet der kigges på). Øjenhøjde 1,62 m over det
man står på (huset 0,15, plænen 0, dækket 0,30).
"""

import bpy

FPS = 25
OJE = 1.62

# fmt: off
STI = [
    # inde i stuen, kigger ud gennem den åbne skydedør
    (0.0,  (1.85, -15.4, 0.15 + OJE), (1.8, -6.0, 1.45)),
    (1.5,  (1.82, -15.1, 0.15 + OJE), (1.8, -6.0, 1.45)),
    (5.0,  (1.72, -12.05, 0.15 + OJE), (1.6, -2.0, 1.55)),
    # ud på terrassen og afsløring af anlægget
    (6.2,  (1.66, -10.9, 0.14 + OJE), (2.5, 0.0, 1.7)),
    (9.5,  (1.70, -7.6, OJE), (4.2, 2.0, 1.7)),
    # over trædestenene mod Sanctuary
    (14.0, (1.62, -3.2, OJE), (1.5, 1.6, 1.35)),
    (16.5, (1.52, -0.95, OJE), (1.6, 2.4, 1.15)),
    (17.6, (1.50, -0.25, 0.15 + OJE), (1.8, 2.6, 1.05)),
    # indenfor i soveværelset: seng, hylder, læsestol og kunst
    (18.8, (1.50, 0.42, 0.30 + OJE), (2.15, 2.9, 0.95)),
    (21.0, (1.52, 0.45, 0.30 + OJE), (2.2, 2.9, 1.25)),
    (23.2, (1.52, 0.45, 0.30 + OJE), (0.3, 1.5, 1.45)),
    (25.4, (1.55, 0.45, 0.30 + OJE), (3.5, 1.1, 1.45)),
    # vend om mod døren (kig ud over haven mod huset) og gå ud
    (27.0, (1.52, 0.30, 0.30 + OJE), (1.6, -4.0, 1.35)),
    (28.0, (1.52, -0.45, 0.15 + OJE), (2.6, -4.0, 1.35)),
    (29.0, (1.75, -1.25, OJE), (6.0, -1.8, 1.2)),
    # langs loungen
    (31.5, (4.20, -1.65, OJE), (5.55, 1.6, 0.95)),
    (32.6, (5.60, -1.65, OJE), (5.9, 1.6, 0.95)),
    (34.5, (8.20, -1.05, OJE), (9.3, 1.6, 1.15)),
    # op ad trinnet til spisepladsen
    (35.5, (8.55, -0.28, 0.15 + OJE), (9.6, 2.0, 1.3)),
    (36.6, (8.95, 0.55, 0.30 + OJE), (10.4, 4.0, 1.5)),
    # forbi spisebordet og ind under lamellerne
    (39.2, (10.55, 2.0, 0.30 + OJE), (10.2, 7.5, 1.35)),
    (42.0, (10.45, 5.25, 0.30 + OJE), (7.5, 5.6, 1.45)),
    # ind i Grow Core
    (44.6, (8.15, 5.55, 0.30 + OJE), (5.3, 5.5, 1.25)),
    (46.6, (6.85, 5.55, 0.30 + OJE), (4.2, 4.6, 1.1)),
    (49.0, (6.80, 5.60, 0.30 + OJE), (4.1, 6.6, 1.55)),
    (51.0, (6.80, 5.60, 0.30 + OJE), (5.0, 6.5, 2.6)),
    # vend om og gå ud under lamellerne
    (52.8, (7.10, 5.55, 0.30 + OJE), (11.0, 5.2, 1.7)),
    (55.0, (9.60, 5.40, 0.30 + OJE), (13.5, 4.9, 1.15)),
    # ud til kanten af dækket og kig ud over haven mod øst
    (57.0, (10.85, 5.30, 0.30 + OJE), (15.2, 5.8, 0.55)),
    # drone: let ud over staudebedet, stig op og drej roligt tilbage mod anlægget
    (59.5, (12.70, 5.00, 3.2), (12.3, 9.8, 0.5)),
    (62.0, (14.60, 3.20, 6.8), (9.0, 8.0, 0.4)),
    (65.0, (15.80, -2.80, 11.0), (6.2, 5.2, 0.0)),
    (69.5, (7.00, -10.5, 16.0), (5.5, 4.6, 0.0)),
    (74.5, (-4.50, -6.0, 19.5), (5.2, 4.8, 0.0)),
]
# fmt: on
GANG_SLUT = 57.5      # hovedbevægelse (skridt) til og med dette sekund

TITEL = "Garden Grid 65"

# Scener til storyboardet (film/storyboard.py): (start, slut, titel, beskrivelse[, sekund for billedet]).
# Uden det sidste tal bruges midten af scenen.
# fmt: off
SCENER = [
    (0.0,  6.2,  "Stuen", "Vi står inde i huset og kigger ud gennem den åbne skydedør. Anlægget ligger i haven med lyset tændt i Sanctuary.", 2.5),
    (6.2,  14.0, "Terrassen", "Ud på terrassen. Hele anlægget kommer til syne: Sanctuary, lounge, spiseplads og lameller.", 9.0),
    (14.0, 17.6, "Trædestenene", "Over plænen ad trædestenene mod den åbne glasdør i Sanctuary.", 15.6),
    (17.6, 23.2, "Sanctuary: sengen", "Ind i soveværelset. Sengen med puder og tæppe, sengelamper og kunst over sengegavlen.", 20.0),
    (23.2, 27.0, "Sanctuary: hylder og læsestol", "Blikket går forbi bogreolen og læsestolen til gardinerne og planterne.", 23.8),
    (27.0, 29.0, "Ud igen", "Vi vender om og kigger ud gennem døren mod huset, inden vi går ud.", 27.4),
    (29.0, 34.5, "Loungen", "Langs loungen med sofa, lænestole, sofabord og lanterne.", 31.8),
    (34.5, 39.2, "Op på dækket", "Op ad trinnet til spisepladsen med det dækkede bord.", 37.0),
    (39.2, 44.6, "Under lamellerne", "Forbi spisebordet og ind under lamelmodulerne med daybed og cafébord.", 41.5),
    (44.6, 52.8, "Grow Core", "Ind i drivhuset: tomater, krydderurter, figen og hængeplanter i fuldt sollys.", 48.0),
    (52.8, 57.0, "Ud på dækkanten", "Vi vender om, går ud under lamellerne og kigger ud over haven mod øst.", 56.0),
    (57.0, 65.0, "Dronen letter", "Kameraet løfter sig over staudebedet og drejer tilbage mod anlægget.", 62.0),
    (65.0, 74.5, "Overblik", "Højt over haven: hele Grid 65 med Grow Core, huset og skovbrynet.", 72.0),
]
# fmt: on


def _fcurves(ob):
    ad = ob.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves") and len(getattr(act, "fcurves", [])):
        return list(act.fcurves)
    kurver = []
    for lag in getattr(act, "layers", []):
        for strip in lag.strips:
            for kb in strip.channelbags:
                kurver += list(kb.fcurves)
    return kurver


def gaa_kamera(sc):
    cam = bpy.data.cameras.new("Kamera")
    cam.lens = 22
    cam.sensor_width = 36
    cam.clip_start = 0.05
    cam.clip_end = 600
    cam.dof.use_dof = True
    cam.dof.aperture_fstop = 8.0
    ob = bpy.data.objects.new("Kamera", cam)
    sc.collection.objects.link(ob)
    sc.camera = ob
    maal = bpy.data.objects.new("Kamera_maal", None)
    sc.collection.objects.link(maal)
    tt = ob.constraints.new("TRACK_TO")
    tt.target = maal
    tt.track_axis = "TRACK_NEGATIVE_Z"
    tt.up_axis = "UP_Y"
    cam.dof.focus_object = maal

    for t, p, m in STI:
        f = 1 + round(t * FPS)
        ob.location = p
        ob.keyframe_insert("location", frame=f)
        maal.location = m
        maal.keyframe_insert("location", frame=f)
    for o in (ob, maal):
        for fc in _fcurves(o):
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
            fc.update()
    # skridt: let op-og-ned og sidelæns vuggen, kun mens man går (ca. 1,8 skridt i sekundet)
    slut = 1 + round(GANG_SLUT * FPS)
    for fc in _fcurves(ob):
        if fc.data_path != "location" or fc.array_index not in (0, 2):
            continue
        nm = fc.modifiers.new("NOISE")
        nm.scale = FPS / (1.8 if fc.array_index == 2 else 0.9)
        nm.strength = 0.022 if fc.array_index == 2 else 0.012
        nm.phase = 3.0 + fc.array_index
        nm.use_restricted_range = True
        nm.frame_start = 1 + round(1.5 * FPS)
        nm.frame_end = slut
        nm.blend_in = FPS * 1.0
        nm.blend_out = FPS * 1.5
    # brændvidde: lidt længere når dronen er højt oppe
    cam.keyframe_insert("lens", frame=1 + round(58 * FPS))
    cam.lens = 26
    cam.keyframe_insert("lens", frame=1 + round(70 * FPS))
    cam.lens = 22
    # eksponering som et kamera, der tilpasser sig: lysere inde i stuen og i Sanctuary
    vs = sc.view_settings
    for t, ev in ((0.0, 0.8), (3.2, 0.7), (6.0, 0.0), (17.0, 0.0), (19.0, 0.7), (25.4, 0.7), (27.5, 0.0),
                  (45.0, 0.0), (52.0, 0.0)):
        vs.exposure = ev
        vs.keyframe_insert("exposure", frame=1 + round(t * FPS))
    sc.frame_start = 1
    sc.frame_end = 1 + round(STI[-1][0] * FPS)
    sc.render.fps = FPS
    return ob
