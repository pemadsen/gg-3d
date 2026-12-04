"""
Renderer Garden Grid-filmen og samler den til en MP4.

Brug (fra mappen med repoet):
    blender -b -P film/render_film.py -- --kvalitet fuld
    blender -b -P film/render_film.py -- --kvalitet preview
    blender -b -P film/render_film.py -- --kvalitet fuld --fra 1 --til 500      (kun et udsnit)
    blender -b -P film/render_film.py -- --kun-video                            (saml eksisterende billeder)
    blender -b -P film/render_film.py -- --kvalitet preview --opl 640x360 --spp 12   (egen opløsning/samples)
    blender -b -P film/render_film.py -- --scene byg_scene --kvalitet fuld          (byggefilmen, med tekster)

Scriptet:
  * bygger scenen med gg65_scene.py (eller åbner --blend <fil>, hvis du har gemt en),
  * bruger automatisk grafikkortet: OptiX/CUDA (NVIDIA), HIP (AMD), oneAPI (Intel) eller Metal (Mac),
    og stopper med en forklaring, hvis der ikke findes et (undtagen ved preview eller med --tillad-cpu),
  * gemmer hvert billede som PNG i film/render_<kvalitet>/ og springer billeder over, der allerede findes -
    så kan en afbrudt rendering bare startes igen, og flere computere kan dele arbejdet,
  * samler til sidst billederne til film/garden_grid_65_<kvalitet>.mp4 med Blenders egen video-encoder.
"""
import os
import sys

import bpy

HER = os.path.dirname(os.path.abspath(__file__))
if HER not in sys.path:
    sys.path.insert(0, HER)

KVALITET = {
    #            opløsning      samples  støjgrænse
    "preview": ((960, 540), 24, 0.05),
    "fuld":    ((1920, 1080), 96, 0.02),
    "4k":      ((3840, 2160), 128, 0.02),
}


def argv():
    a = sys.argv
    return a[a.index("--") + 1:] if "--" in a else []


def arg(a, navn, std=None):
    return a[a.index(navn) + 1] if navn in a else std


def brug_gpu(sc):
    """Slå den bedste GPU-backend til. Returnerer en beskrivelse af enheden."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return "CPU (Cycles-add-on ikke fundet)"
    for typ in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = typ
        except TypeError:
            continue
        prefs.get_devices()
        gpuer = [d for d in prefs.devices if d.type == typ]
        if gpuer:
            for d in prefs.devices:
                d.use = d.type == typ
            sc.cycles.device = "GPU"
            return f"{typ}: " + ", ".join(d.name for d in gpuer)
    sc.cycles.device = "CPU"
    return "CPU (ingen understøttet GPU fundet)"


PNG_START = b"\x89PNG\r\n\x1a\n"


def png_ok(sti):
    """Et færdigskrevet PNG: har signaturen i starten og IEND-blokken i slutningen."""
    try:
        if os.path.getsize(sti) < 64:
            return False
        with open(sti, "rb") as fh:
            if fh.read(8) != PNG_START:
                return False
            fh.seek(-12, os.SEEK_END)
            return fh.read(12)[4:8] == b"IEND"
    except OSError:
        return False


def fjern_tomme(mappe):
    """Slet tomme pladsholdere og halvt skrevne billeder fra en afbrudt rendering,
    så de bliver renderet igen."""
    n = 0
    for f in os.listdir(mappe):
        sti = os.path.join(mappe, f)
        if f.endswith(".png") and not png_ok(sti):
            os.remove(sti)
            n += 1
    if n:
        print(f"Fjernede {n} tomme/ufærdige billede(r) fra en afbrudt rendering - de renderes igen.")


def faerdige_billeder(mappe, vent=60):
    """Billeder klar til video. Venter lidt på det sidste billede, hvis det stadig skrives
    (set på Windows), og springer ufærdige billeder over med en advarsel."""
    import time
    filer = sorted(f for f in os.listdir(mappe) if f.endswith(".png"))
    slut = time.time() + vent
    while True:
        daarlige = [f for f in filer if not png_ok(os.path.join(mappe, f))]
        if not daarlige or time.time() > slut:
            break
        time.sleep(1)
    if daarlige:
        print(f"ADVARSEL: {len(daarlige)} billede(r) er tomme eller ufærdige og springes over i videoen: "
              + ", ".join(daarlige[:10]) + (" ..." if len(daarlige) > 10 else ""))
        print("          Kør samme kommando igen for at rendere dem.")
        for f in daarlige:              # slet dem, så næste kørsel renderer dem igen
            try:
                os.remove(os.path.join(mappe, f))
            except OSError:
                pass
    return [f for f in filer if f not in daarlige]


def tekst_font():
    """Inter (følger med Blender 4+), ellers Segoe UI på Windows eller Helvetica på Mac."""
    kandidater = []
    d = bpy.utils.system_resource("DATAFILES", path="fonts")
    if d:
        kandidater.append(os.path.join(d, "Inter.woff2"))
    kandidater += [r"C:\Windows\Fonts\segoeuib.ttf", "/System/Library/Fonts/Helvetica.ttc"]
    for sti in kandidater:
        if os.path.isfile(sti):
            try:
                return bpy.data.fonts.load(sti, check_existing=True)
            except RuntimeError:
                continue
    return None


def laeg_tekster(samling, tekster, fps, hoejde):
    """Korte tekster nederst til venstre, der toner ind og ud: [(start-sek., slut-sek., tekst)]."""
    font = tekst_font()
    for k, (t0, t1, tekst) in enumerate(tekster):
        f0, f1 = 1 + round(t0 * fps), 1 + round(t1 * fps)
        try:
            st = samling.new_effect(f"tekst{k}", type="TEXT", channel=2, frame_start=f0, length=f1 - f0)
        except TypeError:                                  # Blender 4.x
            st = samling.new_effect(f"tekst{k}", type="TEXT", channel=2, frame_start=f0, frame_end=f1)
        st.text = tekst
        if font:
            st.font = font
        st.font_size = round(hoejde * 0.058)
        st.color = (1, 1, 1, 1)
        for navn, v in (("use_bold", True), ("use_shadow", True), ("shadow_color", (0, 0, 0, 0.55)),
                        ("shadow_blur", 0.35), ("shadow_offset", 0.03)):
            if hasattr(st, navn):
                setattr(st, navn, v)
        st.location = (0.055, 0.085)
        for navn in ("anchor_x", "align_x"):
            if hasattr(st, navn):
                setattr(st, navn, "LEFT")
        for navn in ("anchor_y", "align_y"):
            if hasattr(st, navn):
                setattr(st, navn, "BOTTOM")
        fade = round(0.45 * fps)
        for f, a in ((f0, 0.0), (f0 + fade, 1.0), (f1 - fade, 1.0), (f1, 0.0)):
            st.blend_alpha = a
            st.keyframe_insert("blend_alpha", frame=f)


def saml_video_ffmpeg_eller_blender(mappe, mp4, fps=25, tekster=None):
    import shutil
    import subprocess
    filer = faerdige_billeder(mappe)
    if not filer:
        print("Ingen billeder at samle i", mappe)
        return False
    if shutil.which("ffmpeg") and not tekster:
        liste = os.path.join(mappe, "_filer.txt")
        with open(liste, "w") as fh:
            for f in filer:
                fh.write(f"file '{os.path.join(mappe, f)}'\nduration {1 / fps:.6f}\n")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-r", str(fps), "-f", "concat", "-safe", "0", "-i", liste,
               "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4]
        subprocess.run(cmd, check=True)
        os.remove(liste)
        print("Film gemt:", mp4)
        return True
    # uden ffmpeg: Blenders egen encoder via Video Sequencer
    sc = bpy.data.scenes.new("Videosamling")
    sc.render.fps = fps
    x, y = bpy.data.images.load(os.path.join(mappe, filer[0])).size
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = x, y, 100
    ed = sc.sequence_editor_create()
    samling = ed.strips if hasattr(ed, "strips") else ed.sequences
    strip = samling.new_image("film", os.path.join(mappe, filer[0]), channel=1, frame_start=1)
    for f in filer[1:]:
        strip.elements.append(f)
    sc.frame_start, sc.frame_end = 1, len(filer)
    if tekster:
        laeg_tekster(samling, tekster, fps, y)
    im = sc.render.image_settings
    if hasattr(im, "media_type"):
        im.media_type = "VIDEO"
    im.file_format = "FFMPEG"
    sc.render.ffmpeg.format = "MPEG4"
    sc.render.ffmpeg.codec = "H264"
    sc.render.ffmpeg.constant_rate_factor = "HIGH"
    sc.render.ffmpeg.ffmpeg_preset = "GOOD"
    sc.render.filepath = mp4
    sc.render.use_file_extension = False
    with bpy.context.temp_override(scene=sc):
        bpy.ops.render.render(animation=True, scene=sc.name)
    print("Film gemt:", mp4)
    return True


def main():
    import importlib
    a = argv()
    kval = arg(a, "--kvalitet", "preview")
    (rx, ry), spp, graense = KVALITET[kval]
    if arg(a, "--opl"):                                  # fx --opl 1280x720
        rx, ry = (int(v) for v in arg(a, "--opl").lower().split("x"))
    scene_modul = importlib.import_module(arg(a, "--scene", "gg65_scene"))   # hvilken film
    film = getattr(scene_modul, "FILMNAVN", None)
    tekster = getattr(scene_modul, "TEKSTER", None) if "--uden-tekst" not in a else None
    mappe = os.path.abspath(arg(a, "--ud", os.path.join(HER, f"render_{film}_{kval}" if film else f"render_{kval}")))
    mp4 = os.path.abspath(arg(a, "--mp4", os.path.join(HER, f"{film or 'garden_grid_65'}_{kval}.mp4")))
    os.makedirs(mappe, exist_ok=True)
    if "--kun-video" not in a:
        fjern_tomme(mappe)
        blend = arg(a, "--blend")
        if blend:
            bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
        else:
            scene_modul.main()
        sc = bpy.context.scene
        enhed = brug_gpu(sc)
        print("Render-enhed:", enhed)
        if sc.cycles.device != "GPU" and kval != "preview" and "--tillad-cpu" not in a:
            print("\nSTOP: Intet understøttet grafikkort fundet, og på CPU tager filmen flere døgn.\n"
                  "  * Opdatér grafikkortdriveren (NVIDIA: nyeste Studio- eller Game Ready-driver) og prøv igen.\n"
                  "  * Tjek i Blender under Edit > Preferences > System > Cycles Render Devices,\n"
                  "    at dit kort står under OptiX, CUDA, HIP eller oneAPI.\n"
                  "  * Vil du alligevel rendere på CPU, så tilføj --tillad-cpu.\n")
            sys.exit(1)
        sc.render.resolution_x, sc.render.resolution_y = rx, ry
        sc.render.resolution_percentage = 100
        sc.cycles.samples = int(arg(a, "--spp", spp))
        sc.cycles.adaptive_threshold = graense
        sc.render.use_persistent_data = True
        sc.render.image_settings.file_format = "PNG"
        sc.render.filepath = os.path.join(mappe, "")
        sc.render.use_overwrite = False          # spring færdige billeder over (genoptag)
        sc.render.use_placeholder = True         # reserver billedet, så flere maskiner kan dele arbejdet
        if "--naerbillede" in a:                 # nærbillede med sommerfugle og humlebier (gg_naerbillede.py)
            import gg_naerbillede
            gg_naerbillede.opsaet(sc)
        sc.frame_start = int(arg(a, "--fra", sc.frame_start))
        sc.frame_end = int(arg(a, "--til", sc.frame_end))
        if "--liv" in a and "--naerbillede" not in a:   # vind, sommerfugle og humlebier (gg_liv.py)
            import gg_liv
            gg_liv.tilfoej_liv(sc)
        print(f"Renderer billede {sc.frame_start}-{sc.frame_end} i {rx}x{ry} med {sc.cycles.samples} samples til {mappe}")
        bpy.ops.render.render(animation=True)
    saml_video_ffmpeg_eller_blender(mappe, mp4, tekster=tekster)


if __name__ == "__main__":
    main()
