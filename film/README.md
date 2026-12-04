# Garden Grid 65 – fotorealistisk film i Blender

En gå-film i øjenhøjde: man står i stuen, går ud gennem skydedøren, over plænen til **Sanctuary**
(soveværelse med seng, kunst, hylder og lamper), langs **loungen** og op på dækket ved **spisepladsen**,
under **lamellerne** og ind i en frodig **Grow Core** – og letter til sidst som en **drone** og ser
det hele fra oven. Sommerdag, 21. juni kl. 15 (soltid) ved 56° nord. Ca. 75 sekunder, 25 billeder/s.

Anlægget er bygget af de rigtige CAD-dele i `../dele.json` med samme placeringslogik som
konfiguratoren (`byg()` i `index.html`): Grid 65 plus en Grow Core i den indre vinkel.

## Filer

| Fil | Indhold |
| --- | --- |
| `gg65_scene.py` | Bygger hele scenen: delene, anlægget, sol og himmel med skyer, render-indstillinger |
| `gg_materialer.py` | Procedurale materialer (corten, bambus, solceller, glas, træ, stof, planter …) – ingen eksterne teksturer |
| `gg_geo.py` | Geometri: kasser, planter, træer, græsplæne (Geometry Nodes), instanser |
| `gg_indretning.py` | Huset, haven, Sanctuary, lounge, spiseplads, lamelmoduler og Grow Core |
| `gg_kamera.py` | Kamerastien (gåtur + drone) med skridt, eksponering og brændvidde |
| `render_film.py` | Renderer filmen på GPU og samler den til MP4 |
| `byg_scene.py` | Byggefilmen: trin for trin fra ét modul til et stort anlæg, med byggesæt-animation |
| `gg_liv.py` | Vind i græs og planter, sommerfugle og humlebier (`--liv`) |
| `gg_naerbillede.py` | Nærbillede af sommerfugle og humlebier i staudebedet (`--naerbillede`) |
| `storyboard.py` | Laver et storyboard: billede pr. scene, tidslinje og kort med kameraets rute |
| `storyboard_skabelon.html` | Siden, storyboardet fyldes ind i |

## Render filmen på din PC (anbefalet: NVIDIA-grafikkort)

Kræver Blender 4.2 eller nyere (testet med 5.0).

**Nemmest på Windows:** dobbeltklik på `render_film_windows.bat` i gg-3d-mappen og vælg i menuen
(prøve, 1080p, 1440p eller 4K). Den finder selv Blender.

Eller åbn en terminal i repo-mappen:

```bash
blender -b -P film/render_film.py -- --kvalitet fuld
```

Scriptet finder selv grafikkortet (OptiX/CUDA, HIP, oneAPI eller Metal), gemmer billederne i
`film/render_fuld/` og samler dem til `film/garden_grid_65_fuld.mp4` (1920×1080, 25 billeder/s).
Finder det intet grafikkort, stopper det med en forklaring i stedet for at rendere i flere døgn på CPU
(tilføj `--tillad-cpu`, hvis du alligevel vil).

* **Højere opløsning:** `--kvalitet 4k` (3840×2160, ca. 4 gange så lang tid) eller fx `--opl 2560x1440`.

* **Afbrudt?** Kør samme kommando igen – færdige billeder springes over.
* **To computere?** Start kommandoen på begge (fx PC og Mac mini) med samme `render_fuld`-mappe
  (fx på et delt drev) – de tager hver sine billeder. Saml til sidst med `--kun-video`.
* **Hurtig prøve:** `--kvalitet preview` (960×540) eller et udsnit med `--fra 1 --til 250`.
* **Færre/flere samples:** `--spp 160` for endnu renere billeder (standard 96 i fuld kvalitet; denoiseren klarer resten).
* **Tid:** ca. 1.860 billeder. Målt på et RTX 4080: ca. 5 sekunder pr. billede i 1080p, dvs. 2½–3 timer.

På Windows ligger Blender typisk i `C:\Program Files\Blender Foundation\Blender 5.0\blender.exe`;
brug den fulde sti i stedet for `blender`.

## Byggefilmen: "Start småt, byg videre"

En anden film (ca. 72 sekunder), hvor Garden Grid vokser fra ét modul til et stort anlæg med alle
modultyper og bliver lavet om undervejs (en lang række, en U om en gårdhave). Delene samler sig som et
byggesæt: skruer, bundramme, gulv, søjler, remme, tag, kabiner og til sidst møbler og planter, der
svæver blødt ned på plads. Dele, der skal et andet sted hen (fx teknikvæggen eller et møbelsæt), flytter
i en bue. Når anlægget lægges om, løfter alle dele sig i lag som en eksploderet tegning, glider samlet
til deres nye pladser og lægger sig på plads nedefra og op. Kameraet kredser langsomt og roligt rundt
og zoomer blødt ud, efterhånden som anlægget vokser. Korte tekster lægges på, når filmen samles, og
den slutter i aftenlys.

Alle trin følger tre regler, som `regler()` i `byg_scene.py` tjekker, hver gang scenen bygges:
man kan gå mellem alle åbne moduler uden at træde ned på græsset, Sanctuary (og Grow Core, Work
Core og Shelter) har døren ud til et soldæk eller et andet åbent modul, og hvor der er solceller,
er der også en Tech-Core.

```bash
blender -b -P film/render_film.py -- --scene byg_scene --kvalitet fuld
```

Billederne gemmes i `film/render_byggefilm_fuld/` og filmen som `film/byggefilm_fuld.mp4`.
Uden tekster: tilføj `--uden-tekst`. Trin, tekster, kamera og scener står øverst i `byg_scene.py`.

Storyboard til byggefilmen (menu 8 i `render_film_windows.bat`):

```bash
blender -b -P film/storyboard.py -- --scene byg_scene
```

… gemmes som `film/storyboard_byggefilm/storyboard.html`.

## Liv i haven: vind, sommerfugle og humlebier (test)

`gg_liv.py` lægger vind på græsplænen, træerne, buskene, staudebedene, lavendlen og prydgræsserne
(ikke planterne inde i Grow Core og Sanctuary). Den sætter også sommerfugle (kålsommerfugl, takvinge
og citronsommerfugl) og humlebier ved staudebedet mod øst. Vinden er en sum af sinusbølger, så
insekter, der sidder på en blomst, følger blomsten, når den svajer. Slå det til med `--liv`:

```bash
blender -b -P film/render_film.py -- --liv --kvalitet fuld --fra 1326 --til 1526 --ud film/render_liv_test_fuld --mp4 film/liv_test_fuld.mp4
```

På Windows: vælg **L** i `render_film_windows.bat`. Det er 8 sekunder af Grid 65-filmen (0:53–1:01),
hvor kameraet går ud på dækkanten og letter over staudebedet. Insekterne bliver kun sat ind i
det tidsrum, der renderes.

### Nærbillede: sommerfugl og humlebi på solhatten

Et roligt nærbillede (6 sekunder) i staudebedet foran loungen i fuld eftermiddagssol: en takvinge
sidder på en solhat og letter forbi kameraet, mens en humlebi samler nektar og hopper videre til
næste blomst. I baggrunden flyver en kålsommerfugl, en citronsommerfugl og flere humlebier, og
loungen ligger som blød bokeh bag bedet. Kameraet har et 85 mm objektiv og glider langsomt ind, og
fokus trækkes fra sommerfuglen over på humlebien. Stykket af bedet foran kameraet bygges om med
detaljerede blomster (solhat, rudbeckia og marguerit), og insekterne har malede vinger, pels,
følehorn og ben. Koden ligger i `gg_naerbillede.py`.

```bash
blender -b -P film/render_film.py -- --naerbillede --kvalitet fuld --ud film/render_naerbillede_fuld --mp4 film/naerbillede_fuld.mp4
```

På Windows: vælg **N** i `render_film_windows.bat`.

## Storyboard

Før en ny film renderes, kan du få et storyboard: ét billede pr. scene med tid og beskrivelse, en
tidslinje og et kort set oppefra med kameraets rute, nummererede scener og pile for kigge-retningen.

```bash
blender -b -P film/storyboard.py
```

På Windows: dobbeltklik på `render_film_windows.bat` og vælg 6. Resultatet er én side,
`film/storyboard/storyboard.html`, som åbner i browseren og kan sendes videre.

* **Scener og tekster:** `SCENER` i `gg_kamera.py` – (start, slut, titel, beskrivelse, sekund for billedet).
* **Brug billeder fra en færdig render** i stedet for skitser: `--fra-mappe film/render_preview`.
* **Skarpere skitser:** `--opl 1280x720 --spp 32` (standard 960×540, 24 samples).

## Åbn og redigér scenen i Blender

```bash
blender -b -P film/gg65_scene.py -- --gem film/gg65.blend
```

… og åbn `film/gg65.blend`. Eller åbn `gg65_scene.py` i Blenders *Scripting*-fane og tryk *Run Script*.
Kameraet hedder `Kamera` og kigger på `Kamera_maal`; begge er keyframet, så stien kan justeres direkte i
viewporten. Tider og punkter står også i `STI` i `gg_kamera.py`.

Ting der er lette at ændre:

* **Tidspunkt/sol:** `SOL_TID` i `gg65_scene.py` (fx 19.5 for gyldent aftenlys).
* **Anlægget:** `ANLAEG` i `gg65_scene.py` – samme moduler som i konfiguratoren.
* **Kamerastien:** `STI` i `gg_kamera.py` – (sekund, kameraposition, punkt der kigges på).
