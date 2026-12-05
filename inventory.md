# P3 Personal Photogrammetry Pipeline — scriptinventaris

Deze inventaris beschrijft wat elk Python- en shellscript in deze map doet.
De beschrijving is gebaseerd op de huidige broncode. Dit document wijzigt niets aan de werking van de scripts.

## 1. Startvolgorde

De normale opstartvolgorde is:

```text
start.py
  ├─ md5sum.py       controleert assetbestanden
  ├─ xz.py           pakt gecomprimeerde assets uit
  └─ main.py         start de grafische toepassing
       ├─ gui.py
       ├─ core.py
       ├─ paths.py
       ├─ profiles.py
       ├─ utils.py
       ├─ steps.py
       ├─ worker.py
       └─ viewer.py
```

De optionele installatie- en opruimscripts staan los van deze normale GUI-flow.

---

## 2. Pythonbestanden

### `start.py` — launcher en runtime-herstel

Herstelt meegeleverde runtime-assets en start daarna `main.py`.

- bepaalt de mappen `assets_compressed/`, `lib/` en `share/aliceVision/`;
- controleert assets met `md5sum.py`;
- voegt gecomprimeerde chunks samen tot tijdelijke `.xz`-bestanden;
- pakt assets uit via `xz.py`;
- maakt benodigde library-symlinks aan;
- gebruikt op Windows WSL om library-symlinks eventueel te vervangen door echte bestanden;
- zet `QT_QPA_PLATFORM` op `windows` of `xcb`;
- start `main.py` als subprocess.

**Bijwerkingen:** kan libraries, symlinks en uitgepakte assets aanmaken of verwijderen.

### `main.py` — GUI-entrypoint

Initialiseert de PyQt6-applicatie.

- configureert op Linux/WSL Qt/OpenGL-omgevingsvariabelen;
- stelt een OpenGL 3.3-context in;
- maakt een `QApplication` aan;
- opent `PhotogrammetryApp` uit `gui.py`;
- houdt de GUI-eventloop actief.

### `gui.py` — hoofdinterface en pipeline-aansturing

Beheert de gebruikersinterface en de koppeling tussen GUI, Docker en de pipeline.

- bouwt Setup-, Tuning- en Mesh-tabbladen;
- beheert projectnaam, foto-map, Meshroom-cache, OpenMVS- en AliceVision-paden;
- laadt en bewaart `config.ini`;
- laadt en bewaart hardwareprofielen via `profiles.py`;
- controleert Docker en kan een image importeren of bouwen;
- vertaalt Windows-paden naar Docker/WSL-paden;
- berekent Docker-mounts, CPU-limiet en shared memory-grootte;
- scant Meshroom-cachebestanden via `utils.py`;
- maakt de pipelinevolgorde aan: export, camera-fix, InterfaceCOLMAP,
  DensifyPointCloud, ReconstructMesh, optioneel RefineMesh en TextureMesh;
- start en stopt `PipelineWorker`;
- toont pipeline- en Docker-output en systeemgebruik;
- toont een PLY-preview via `viewer.py`;
- ruimt na een run Docker-containers op.

**Bijwerkingen:** schrijft configuratie, projectprofielen en
`projects/<naam>/pipeline_debug.log`; start Docker-processen.

### `worker.py` — achtergronduitvoering

Voert pipeline-stappen buiten de GUI-thread uit.

- definieert `PipelineWorker` als PyQt6 `QThread`;
- voert Python-taken of shellcommando's uit;
- stelt platformafhankelijke environment-variabelen in;
- voegt de lokale library-map toe aan `LD_LIBRARY_PATH` of `PATH`;
- streamt uitvoer naar de GUI en het debuglog;
- controleert inputbestanden vóór en outputbestanden na een stap;
- vertaalt exitcodes via `steps.py`;
- kan Docker-container `vv_engine` en lokale processen geforceerd stoppen.

**Kan processen beëindigen:** ja, via Docker, `taskkill` of een Linux-procesgroep.

### `steps.py` — OpenMVS-command builders

Maakt de concrete OpenMVS-commando's en input/outputmetadata.

- `interface_step`: COLMAP sparse-data naar `model.mvs`;
- `densify_step`: dense point cloud naar `model_dense.mvs`;
- `reconstruct_step`: mesh naar `model_dense_mesh.ply`;
- `refine_step`: optionele verfijning naar `model_refined.ply`;
- `texture_step`: textured eindmodel naar `model_final.obj`;
- `analyze_code`: vertaalt exitcodes zoals 127, 137 en 139.

Dit bestand voert de commando's niet zelf uit; `worker.py` doet dat.

### `utils.py` — data-export en hulpfuncties

- normaliseert `cameras.txt` naar het `PINHOLE`-model en maakt een `.bak`-kopie;
- maakt paden in `images.txt` geschikt voor Docker;
- start `aliceVision_exportColmap` via WSL op Windows of rechtstreeks op Linux;
- kopieert geëxporteerde sparse-data en foto’s naar het project;
- verwijdert daarna de tijdelijke `temp_av`-map;
- scant recursief naar `.sfm`- en `.abc`-bestanden;
- leest vertices uit een PLY-header en formatteert aantallen als `V24K` of `V1.2M`.

**Wijzigt projectdata:** ja, onder andere `cameras.txt`, `images.txt` en tijdelijke exportmappen.

### `core.py` — centrale instellingen en systeeminformatie

- definieert instellingen, standaardwaarden en slidergrenzen;
- beheert project- en profielpaden via `PathManager`;
- maakt `profiles/` en `projects/` aan;
- leest CPU-, RAM- en swapinformatie via `psutil`;
- berekent aanbevolen threads en geheugenbelasting;
- maakt de compacte `SerPro`-instellingstag;
- levert standaardinstellingen en UI-metadata.

### `profiles.py` — hardwareprofielen en snapshots

- maakt de globale map `profiles/` aan;
- leest JSON-profielen, met `default.json` als eerste profiel;
- slaat globale hardwareprofielen op;
- slaat per project `projects/<naam>/profile.<naam>.json` op;
- neemt instellingen, SerPro-tag en eventueel vertex-aantal op.

### `paths.py` — runtimepaden

Definieert centrale paden naar `alicevision_bin/`, `lib/`,
`share/aliceVision/config.ocio` en `openmvs_bin/` relatief aan de applicatieroot.

### `viewer.py` — OpenGL PLY-viewer

- leest binaire PLY-vertices en driehoeksindices;
- berekent vertexnormalen;
- initialiseert OpenGL shaders, VAO, VBO en EBO;
- centreert en schaalt de mesh;
- rendert met eenvoudige belichting en toont vertex/face-aantallen;
- ondersteunt muisrotatie en scrollen voor zoom;
- kan zelfstandig worden gestart met een PLY-pad als argument.

### `install.deps.py` — dependency- en Docker-installer

- detecteert Windows of Linux;
- installeert `dep.win.txt` op Windows of `dep.lin.txt` op Linux;
- controleert Docker;
- geeft een tekstuele of Tkinter-melding als Docker ontbreekt;
- laat Docker handmatig installeren en controleert daarna opnieuw.

**Installeert software:** ja, via `python -m pip install -r ...`.

### `md5sum.py` — checksum-pointercontrole

Berekent de MD5-hash van een bestand en zoekt in dezelfde map naar
`<berekende_hash>.md5`. Geeft `True` terug als die pointer bestaat, anders `False`.
Het script maakt zelf geen checksum-bestand en downloadt niets.

### `xz.py` — native XZ decompression

Pakt één `.xz`-bestand uit met Python `lzma`, schrijft het doelbestand en geeft
`True` of `False` terug. Wordt door `start.py` gebruikt.

### `removebigfiles.py` — platformwrapper voor opruimen

- detecteert Windows of Linux;
- leest `removebigfiles.sh` in de huidige werkmap;
- verwerkt alleen regels die met `rm ` beginnen;
- vertaalt deze naar `del /f /q` op Windows of `rm -f` op Linux;
- voert de verwijderopdrachten uit vanuit de huidige projectroot.

**Destructief:** ja. Het verwijdert de paden die uit `removebigfiles.sh` worden gelezen.

---

## 3. Shellscript

### `removebigfiles.sh` — verwijderen van grote runtime-assets

Verwijdert vóór een push of archivering de volgende herstelbare runtime-assets:

- `lib/libgraphblas.so.8.2.1`;
- `lib/libcublasLt.so.12.1.3.1`;
- `lib/libcublas.so.12.1.3.1`;
- `lib/libcusolver.so.11.4.5.107`;
- `lib/libcusparse.so.12.1.0.106`;
- `share/aliceVision/fcn_resnet50.onnx`;
- `share/aliceVision/sphereDetection_Mask-RCNN.onnx`;
- `share/aliceVision/vlfeat_K80L3.SIFT.tree`.

These files can be restored by `start.py` on the next launch from
`assets_compressed/`, mits chunks en `.md5`-pointerbestanden aanwezig zijn.

**Destructief:** ja. De bestanden worden permanent verwijderd met `rm`.

`removebigfiles.py` is de platformvriendelijke aanroepvariant, maar leest wel
hetzelfde shellscript.

---

## 4. Gegenereerde bestanden en mappen

De scripts kunnen onder andere het volgende aanmaken of wijzigen:

```text
profiles/*.json
projects/<naam>/profile.<naam>.json
projects/<naam>/pipeline_debug.log
projects/<naam>/sparse/
projects/<naam>/images/
projects/<naam>/model.mvs
projects/<naam>/model_dense.mvs
projects/<naam>/model_dense_mesh.ply
projects/<naam>/model_refined.ply
projects/<naam>/model_final.obj
projects/<naam>/temp_av/
lib/*
share/aliceVision/*
config.ini
```

Dit zijn runtime- of projectgegevens en geen broncode.

## 5. Veiligheidsnotities voor GitHub

- Voer `removebigfiles.sh` alleen uit vanuit de bedoelde pipeline-map.
- Controleer vóór uitvoeren welke bestanden aanwezig zijn.
- `config.ini` kan lokale absolute paden bevatten.
- `pipeline_debug.log` kan lokale paden en Docker-commando’s bevatten.
- `projects/` kan grote modellen, cachebestanden en persoonlijke fotodata bevatten.
- Runtime-libraries en model-assets horen vóór een normale GitHub-push te worden verwijderd of apart via releases/Git LFS te worden beheerd.
