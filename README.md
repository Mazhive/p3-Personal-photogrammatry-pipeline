# P3 Personal Photogrammatry Pipeline

P3 is a cross-platform photogrammetry pipeline for Linux and Windows. It
provides a PyQt6 graphical interface, uses Docker for the OpenMVS processing
steps, and supports AliceVision/Meshroom cache data as input.

The pipeline can generate:

- sparse COLMAP data;
- a dense point cloud;
- a reconstructed mesh;
- an optional refined mesh;
- a textured OBJ model.

> **Important:** The spelling `Photogrammatry` is part of the current project
> name and file structure.

## Features

- Linux and Windows support;
- Windows/WSL support for AliceVision COLMAP export;
- Docker-based OpenMVS execution;
- PyQt6 GUI with hardware profiles;
- CPU, RAM and swap monitoring;
- configurable densification, reconstruction, refinement and texturing;
- built-in PLY preview;
- checksum verification and automatic restoration of compressed runtime assets;
- English launcher and decompression messages.

## Requirements

### Operating system

One of the following is required:

- Linux with a working graphical desktop and Docker;
- Windows 10/11 with Docker Desktop and WSL enabled.

### Software

- Python 3.10 or newer;
- Docker Engine on Linux, or Docker Desktop on Windows;
- WSL 2 on Windows;
- a working OpenGL 3.3-compatible graphics driver;
- enough disk space for AliceVision, CUDA libraries, Docker images and project
  output.

Photogrammetry jobs can require substantial RAM, disk space and processing
time. Dense reconstruction may need significantly more memory than the GUI
itself.

## Installation

Open a terminal in the project directory:

```bash
cd /path/to/P3.Personal.photogrammatry.pipeline
```

On Windows, use the Windows path in PowerShell or Git Bash, for example:

```powershell
cd C:\path\to\P3.Personal.photogrammatry.pipeline
```

### Linux

Install the Python dependencies and check Docker:

```bash
python3 install.deps.py
```

The installer uses `dep.lin.txt`. If Docker is missing, install and start it
before running the pipeline. For example, on Ubuntu:

```bash
sudo apt update
sudo apt install docker.io
sudo systemctl enable --now docker
```

If your user is not allowed to access Docker, add the user to the Docker
group and log in again:

```bash
sudo usermod -aG docker "$USER"
```

### Windows

Install and start Docker Desktop with the WSL 2 backend. Then install WSL if
it is not already available:

```powershell
wsl --install
wsl --update
```

Install the Python dependencies from PowerShell:

```powershell
py install.deps.py
```

The installer uses `dep.win.txt`. AliceVision export on Windows uses WSL, so
WSL must be available even when the GUI itself runs as a native Windows
application.

## Runtime assets

The compressed runtime assets are hosted separately on the project's ownCloud
server:

```text
https://bit.ly/4BjW9mF
```

The launcher downloads missing asset archives automatically from the ownCloud
source configured in `config.ini`. Existing local archives are reused and are
not downloaded again. The small `.md5` checksum pointer files are included in
the repository:

```text
P3.Personal.photogrammatry.pipeline/
└── assets_compressed/
    ├── asset chunks
    └── checksum pointer files (*.md5)  # stored in the repository
```

At startup, every downloaded archive is checked using its MD5 pointer before
the normal restoration process continues. After all required archives are
available, the launcher restores the runtime files automatically.

Each archive normally needs to be downloaded only once. It remains cached in
`assets_compressed/` and is reused on later runs. If an extracted runtime file
is removed, the launcher restores it from the cached archive without downloading
it again. An archive is downloaded again only when its cached copy is also
removed.

On a second run, the launcher checks the restored files first. When all runtime
files are already present, it skips archive checks, downloads and decompression
and starts much faster. If `removebigfiles.sh` removed the restored files, the
launcher uses the cached archives and only restores them; it downloads again
only when the corresponding archive is missing.

The asset cache and fast-start checks are compatible with both Linux and
Windows. The `removebigfiles.sh` cleanup script is intended for Linux and
macOS; use `removebigfiles.py` on Windows instead.

The complete runtime download is approximately 986 MB across 22 files. The
download time depends on the connection speed: approximately 3–4 minutes at
5 MB/s, 5–6 minutes at 3 MB/s, 8–9 minutes at 2 MB/s, or 16–17 minutes at
1 MB/s. At the observed speed of about 4 MB/s, expect roughly 4 minutes for
downloads only.

To use another ownCloud share, change this setting:

```ini
[ASSET_SOURCE]
base_url = https://your-server.example/owncloud/index.php/s/YOUR_TOKEN/download
auto_download = True
```

The launcher expects the following runtime directories when they are used by
the current installation:

```text
alicevision_bin/
openmvs_bin/
lib/
share/aliceVision/
assets_compressed/
```

Large runtime files may be stored as compressed chunks in
`assets_compressed/`. At startup, `start.py`:

1. checks the MD5 pointer files;
2. merges chunks when necessary;
3. decompresses the assets;
4. creates the required library links;
5. starts the application.

The CUDA runtime compiler library `libnvrtc.so.12.1.105` is also stored as
`libnvrtc.so.12.1.105.xz` in ownCloud because the uncompressed library is too
large for normal GitHub distribution. Its compressed and restored MD5 pointer
files are kept in `assets_compressed/`. The launcher downloads and verifies the
archive, restores the library into `lib/`, verifies the restored library, and
recreates the `libnvrtc.so.12` symlink.

Do not rename or remove the compressed chunks or their `.md5` files unless you
also update the asset setup in `start.py`.

The premade OpenMVS Docker image is distributed separately through the Google
Drive link referenced in:

```text
premade.dockercontainer/p3-personal-photogrammatry-pipeline-openmvs1.3G.tar.txt
```

## First start

Always start the application from the project directory:

### Linux

```bash
python3 start.py
```

### Windows

```powershell
py start.py
```

The launcher restores missing assets and then opens the P3 GUI. The first run
may take time if large assets must be decompressed.

## Configure the GUI

In the **Setup** tab, select or enter:

| Field | Description |
|---|---|
| Project Name | Name of the output project directory under `projects/` |
| Photos | Directory containing the source photographs |
| Cache | Meshroom cache directory containing `.sfm` or `.abc` files |
| MVS Bin | OpenMVS directory, normally `./openmvs_bin` |
| AV Bin | AliceVision binary directory, normally `./alicevision_bin` |
| AV Lib | AliceVision library directory, normally `./lib` |

The GUI stores these paths and the last-used settings in `config.ini`.

The included `config.ini` uses example paths. In the GUI, normally only these
two fields need to be changed for your computer:

- **Photos**: directory containing the source photographs;
- **Cache**: Meshroom cache directory containing the `.sfm` or `.abc` files.

The GUI stores these two fields in `config.ini` using the following keys:

```ini
p = ./example_data/meshroom_project  # Cache
ph = ./example_data/photos           # Photos
```

The `mvs`, `av_b` and `av_l` paths point to the application files included in
this project and normally should not be changed:

```ini
mvs = ./openmvs_bin
av_b = ./alicevision_bin
av_l = ./lib
```

Only change **Photos** and **Cache** in the GUI. Keep the application paths
unchanged unless the complete installation layout has been moved or replaced.
Do not publish personal absolute paths or project data in a public repository.

## Select and run a project

1. Start Docker or Docker Desktop.
2. Start P3 with `start.py`.
3. Select or enter the project paths in **Setup**.
4. Click **Scan Cache**.
5. Select the desired `.sfm` or `.abc` file.
6. Select an available Docker image.
7. Adjust the tuning and mesh settings if needed.
8. Click **RUN**.

The normal processing order is:

```text
AliceVision export
    ↓
Camera normalization
    ↓
InterfaceCOLMAP
    ↓
DensifyPointCloud
    ↓
ReconstructMesh
    ↓
RefineMesh (optional)
    ↓
TextureMesh
```

The GUI can build the Docker image from `Dockerfile` or import a premade
Docker archive. The default image tag created by the GUI is:

```text
p3-personal-photogrammatry-pipeline:latest
```

## Output files

For a project named `my_scan`, output is stored under:

```text
projects/my_scan/
├── images/
├── sparse/
├── model.mvs
├── model_dense.mvs
├── model_dense_mesh.ply
├── model_refined.ply       # when refinement is enabled
├── model_final.obj
├── profile.my_scan.json
└── pipeline_debug.log
```

The generated PLY file can be previewed in the GUI. The final OBJ may also
have associated material and texture files depending on the OpenMVS output.

## Configuration files

| File | Purpose |
|---|---|
| `config.ini` | Local paths and last-used GUI settings |
| `dep.lin.txt` | Linux Python dependencies |
| `dep.win.txt` | Windows Python dependencies |
| `requirments.txt` | Legacy/general dependency list; use the platform-specific files when possible |
| `help.json` | GUI help text |
| `profiles/*.json` | Saved hardware and processing profiles |
| `inventory.md` | Script-by-script source inventory |

## Docker notes

The GUI checks the Docker daemon before running a job. If Docker is not
available:

1. start Docker Engine or Docker Desktop;
2. wait until the daemon reports that it is running;
3. restart or retry the Docker check in the GUI.

On Linux, the container is normally started with the current user ID. On
Windows, Docker Desktop and WSL handle the platform path translation.

## Troubleshooting

### `docker: command not found`

Install Docker and make sure it is available in `PATH`. On Linux, restart the
terminal after changing Docker group membership.

### Docker daemon is not running

Start Docker Desktop on Windows or start the Docker service on Linux. The GUI
cannot run OpenMVS steps without a working Docker daemon.

### WSL is not available on Windows

Run the following from an elevated PowerShell window and reboot if requested:

```powershell
wsl --install
wsl --update
```

### Missing asset or failed MD5 verification

Check that all expected files in `assets_compressed/` and their `.md5` pointer
files are present. Do not rename chunk files. Run `start.py` again after
restoring the missing files.

### Out-of-memory or exit code 137/139

Reduce the densification resolution, reduce the number of fusion views, lower
the thread count, enable more swap, or close other applications. Dense
photogrammetry workloads can require a large amount of RAM.

### No cache file is found

Check that the Cache path points to the correct Meshroom project or cache
directory and that it contains `.sfm` or `.abc` files. Click **Scan Cache**
again.

### OpenGL or Qt display errors on Linux

Use a graphical desktop session, update the graphics driver and verify that
OpenGL 3.3 is supported. The launcher sets the Linux Qt platform to `xcb`.

## Related documentation

- [`inventory.md`](inventory.md) — detailed script inventory;
- [`config.ini`](config.ini) — current local configuration;
- [`Dockerfile`](Dockerfile) — Docker build definition;
- [`start.py`](start.py) — launcher and runtime asset restoration.

## Development collaboration

This project is developed in collaboration with AI-assisted software
development. AI is used to help inspect the codebase, document the pipeline,
improve the implementation and prepare user-facing documentation. All changes
are reviewed and tested by the project maintainer.

## License and third-party components

This repository contains or references third-party components such as
AliceVision, OpenMVS, CUDA libraries, Docker and Python packages. Check the
licenses of those components before redistributing binaries or runtime assets.
