"""
Storyboard for en film: ét billede pr. scene og et kort set oppefra med kameraets rute.

Brug (fra mappen med repoet):
    blender -b -P film/storyboard.py                                     (bygger scenen, renderer skitser)
    blender -b -P film/storyboard.py -- --blend film/gg65.blend          (brug en gemt scene)
    blender -b -P film/storyboard.py -- --fra-mappe film/render_preview  (brug billeder fra en render)
    blender -b -P film/storyboard.py -- --opl 1280x720 --spp 32          (skarpere skitser)
    blender -b -P film/storyboard.py -- --scene byg_scene                (en anden film, fx byggefilmen)

Resultatet er én selvstændig side, film/storyboard/storyboard.html, som kan åbnes i en browser,
sendes videre eller lægges på nettet. Billederne ligger også som JPG i samme mappe.

Scenerne står i SCENER i scene-modulet eller kamera-modulet (standard gg_kamera.py):
    (start-sekund, slut-sekund, titel, beskrivelse[, sekund for billedet])
Har modulet ingen SCENER, laves et billede pr. nøglepunkt i STI.
"""
import base64
import datetime
import importlib
import json
import os
import sys

import bpy
from mathutils import Vector

HER = os.path.dirname(os.path.abspath(__file__))
if HER not in sys.path:
    sys.path.insert(0, HER)

import render_film as RF  # noqa: E402  (argv, arg, brug_gpu, png_ok)

OJE = 1.62


def scene_klar(a, scene_modul):
    blend = RF.arg(a, "--blend")
    if blend:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
    else:
        scene_modul.main()
    return bpy.context.scene


def scener_fra(kam, fps):
    """[(nr, start, slut, titel, tekst, billede_sekund)]"""
    if getattr(kam, "SCENER", None):
        ud = []
        for i, s in enumerate(kam.SCENER):
            start, slut, titel, tekst = s[:4]
            t = s[4] if len(s) > 4 else (start + slut) / 2
            ud.append((i + 1, start, slut, titel, tekst, t))
        return ud
    sti = kam.STI
    return [(i + 1, p[0], sti[i + 1][0] if i + 1 < len(sti) else p[0], f"Punkt {i + 1}", "", p[0])
            for i, p in enumerate(sti)]


def kamera_maal(sc):
    cam = sc.camera
    for c in cam.constraints:
        if c.type in ("TRACK_TO", "DAMPED_TRACK", "LOCKED_TRACK") and getattr(c, "target", None):
            return cam, c.target
    return cam, None


def position(sc, cam, maal, frame):
    sc.frame_set(frame)
    p = cam.matrix_world.translation.copy()
    if maal:
        m = maal.matrix_world.translation.copy()
    else:
        m = p + cam.matrix_world.to_quaternion() @ Vector((0, 0, -6))
    return p, m


def foerste_kvalitet(sc, opl, spp):
    r = sc.render
    r.resolution_x, r.resolution_y = opl
    r.resolution_percentage = 100
    sc.cycles.samples = spp
    sc.cycles.adaptive_threshold = 0.05
    sc.cycles.use_denoising = True
    r.use_motion_blur = False                 # skarpe skitser
    im = r.image_settings
    if hasattr(im, "media_type"):
        im.media_type = "IMAGE"
    im.file_format = "JPEG"
    im.quality = 84
    r.use_file_extension = False


def render_billede(sc, sti):
    sc.render.filepath = sti
    bpy.ops.render.render(write_still=True)


def png_til_jpg(png, jpg):
    """Gem et færdigt PNG som JPG uden at lægge farvestyring på igen."""
    tmp = bpy.data.scenes.new("_jpg")
    tmp.view_settings.view_transform = "Standard"
    tmp.view_settings.look = "None"
    tmp.view_settings.exposure = 0
    tmp.view_settings.gamma = 1
    im = tmp.render.image_settings
    if hasattr(im, "media_type"):
        im.media_type = "IMAGE"
    im.file_format = "JPEG"
    im.quality = 84
    billede = bpy.data.images.load(png)
    billede.save_render(jpg, scene=tmp)
    bpy.data.images.remove(billede)
    bpy.data.scenes.remove(tmp)


def render_kort(sc, punkter, sti, bredde_px):
    """Ortografisk luftfoto, nord opad, der dækker hele ruten. Returnerer (x0, y0, x1, y1, w_px, h_px)."""
    xs = [p[0] for p in punkter]
    ys = [p[1] for p in punkter]
    x0, x1 = min(xs) - 4.0, max(xs) + 4.0
    y0, y1 = min(ys) - 4.0, max(ys) + 4.0
    w, h = x1 - x0, y1 - y0
    h_px = max(200, round(bredde_px * h / w))
    cd = bpy.data.cameras.new("Storyboard_kort")
    cd.type = "ORTHO"
    cd.sensor_fit = "HORIZONTAL"
    cd.ortho_scale = w
    cd.clip_start, cd.clip_end = 1.0, 400.0
    ob = bpy.data.objects.new("Storyboard_kort", cd)
    sc.collection.objects.link(ob)
    ob.location = ((x0 + x1) / 2, (y0 + y1) / 2, 90.0)
    ob.rotation_euler = (0.0, 0.0, 0.0)          # kigger lige ned, +Y (nord) er opad i billedet
    film_cam = sc.camera
    sc.camera = ob
    r = sc.render
    gem = (r.resolution_x, r.resolution_y)
    r.resolution_x, r.resolution_y = bredde_px, h_px
    render_billede(sc, sti)
    r.resolution_x, r.resolution_y = gem
    sc.camera = film_cam
    return x0, y0, x1, y1, bredde_px, h_px


def data_uri(sti):
    with open(sti, "rb") as fh:
        return "data:image/jpeg;base64," + base64.b64encode(fh.read()).decode("ascii")


def main():
    a = RF.argv()
    scene_navn = RF.arg(a, "--scene", "gg65_scene")
    scene_modul = importlib.import_module(scene_navn)
    kam = importlib.import_module(RF.arg(a, "--kamera", scene_navn if hasattr(scene_modul, "SCENER") else "gg_kamera"))
    film = getattr(scene_modul, "FILMNAVN", None)
    ud = os.path.abspath(RF.arg(a, "--ud", os.path.join(HER, f"storyboard_{film}" if film else "storyboard")))
    os.makedirs(ud, exist_ok=True)
    opl = tuple(int(v) for v in RF.arg(a, "--opl", "960x540").lower().split("x"))
    spp = int(RF.arg(a, "--spp", 24))
    fra_mappe = RF.arg(a, "--fra-mappe")

    sc = scene_klar(a, scene_modul)
    print("Render-enhed:", RF.brug_gpu(sc))
    fps = sc.render.fps / sc.render.fps_base
    cam, maal = kamera_maal(sc)
    scener = scener_fra(kam, fps)

    # kameraets rute, 5 punkter i sekundet
    rute = []
    for f in range(sc.frame_start, sc.frame_end + 1, max(1, round(fps / 5))):
        p, _ = position(sc, cam, maal, f)
        rute.append([round(p.x, 2), round(p.y, 2), round(p.z, 2), round((f - 1) / fps, 2)])

    foerste_kvalitet(sc, opl, spp)
    paneler = []
    for nr, start, slut, titel, tekst, t in scener:
        f = 1 + round(t * fps)
        p, m = position(sc, cam, maal, f)
        jpg = os.path.join(ud, f"scene_{nr:02d}.jpg")
        png = os.path.join(fra_mappe, f"{f:04d}.png") if fra_mappe else None
        if png and RF.png_ok(png):
            png_til_jpg(png, jpg)
            kilde = "render"
        else:
            print(f"Scene {nr}: {titel} (billede {f})")
            render_billede(sc, jpg)
            kilde = "skitse"
        paneler.append({
            "nr": nr, "start": start, "slut": slut, "t": t, "titel": titel, "tekst": tekst,
            "kam": [round(p.x, 2), round(p.y, 2), round(p.z, 2)],
            "maal": [round(m.x, 2), round(m.y, 2), round(m.z, 2)],
            "billede": data_uri(jpg), "kilde": kilde,
        })

    print("Kort set oppefra")
    # i dagslys (KORT_TID i scene-modulet), og stort nok til både ruten, det kameraet kigger på og anlægget
    sc.frame_set(1 + round(getattr(scene_modul, "KORT_TID", (sc.frame_end - 1) / fps) * fps))
    punkter = rute + [pn["kam"] for pn in paneler] + [pn["maal"] for pn in paneler]
    omr = getattr(scene_modul, "KORT_OMRAADE", None)
    if omr:
        punkter += [[omr[0] + 4, omr[1] + 4], [omr[2] - 4, omr[3] - 4]]
    kort_jpg = os.path.join(ud, "kort.jpg")
    x0, y0, x1, y1, wpx, hpx = render_kort(sc, punkter, kort_jpg, int(RF.arg(a, "--kort-bredde", 1200)))
    data = {
        "titel": getattr(kam, "TITEL", "Film"),
        "laengde": round((sc.frame_end - 1) / fps, 2),
        "fps": fps,
        "opl": [sc.render.resolution_x, sc.render.resolution_y],
        "oje": getattr(kam, "OJE", OJE),
        "dato": datetime.date.today().isoformat(),
        "scener": paneler,
        "rute": rute,
        "kort": {"billede": data_uri(kort_jpg), "x0": x0, "y0": y0, "x1": x1, "y1": y1, "w": wpx, "h": hpx},
    }
    html = os.path.join(ud, "storyboard.html")
    with open(os.path.join(HER, "storyboard_skabelon.html"), encoding="utf-8") as fh:
        side = fh.read()
    side = side.replace("__TITEL__", data["titel"].replace("<", "").replace("&", "og"))
    side = side.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    with open(html, "w", encoding="utf-8") as fh:
        fh.write(side)
    print("Storyboard gemt:", html)


if __name__ == "__main__":
    main()
