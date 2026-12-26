# VTK Manipulator

Trame/Vuetify mesh visualizer and editor for VTK/deal.II-style meshes, built
on the ParaView library. Supports pipeline construction, filters, edit sessions,
selection, saving, and advanced display/color controls.

## Installation

The recommended way to run the app is a dedicated conda environment from
`conda-forge`.

### Prerequisites: install conda

`setup_pv_env.sh` requires `conda` on your PATH. If you do not have it yet,
install **Miniforge** — a minimal, open-source installer that defaults to
`conda-forge` and includes `mamba` for faster environment solving:

```bash
wget "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh"
bash Miniforge3-Linux-x86_64.sh
# follow the prompts; answer yes to "initialize conda"
# restart your shell or: source ~/.bashrc
```

> **Micromamba alternative:** if you prefer a single-binary install with no base
> environment, run `"${SHELL}" <(curl -L micro.mamba.pm/install.sh)` and set
> `CONDA_BIN=micromamba` when calling `setup_pv_env.sh`. Replace `conda activate`
> with `micromamba activate` throughout this README.

### Create the environment

```bash
./tools/setup_pv_env.sh
```

### Usage

Activate the environment once for your session, then all commands work without a prefix:

```bash
conda activate coral-paraview
python app.py
```

As a one-liner without activating:

```bash
conda run -n coral-paraview python app.py
```

You can override the environment name or Python version:

```bash
ENV_NAME=my-pv-env PYTHON_VERSION=3.10 ./tools/setup_pv_env.sh
```

Use `--data-directory` to scan a custom folder instead of the default `./data` (also used as the save destination for exported `.vtu` files):

```bash
python app.py --data-directory /path/to/meshes
```

Developer diagnostics are enabled by default through `--devtools`, which also
enables Trame hot reload and ParaView view/selection debug logs. Use
`--no-devtools` for a quieter production-like local run.

> All examples in this README assume `conda activate coral-paraview` is in effect.

For the desktop integration, see [Coral Visualizer in the Coral documentation](https://2listic.github.io/coral/components/coral-visualizer/). The [Coral desktop and workflow platform](https://github.com/2listic/coral) connects to the viewer through its configured URL.

## Dependency Matrix

Verified on this development machine and in the Docker image on 2026-04-25.

| Component | Local `coral-paraview` env | Docker `coral` env |
| --- | ---: | ---: |
| Python | 3.10.20 | 3.10.20 |
| ParaView | 6.1.0 | 6.1.0 |
| VTK | 9.6.1 | 9.6.1 |
| trame | 3.12.0 | 3.12.0 |
| trame-vuetify | 3.2.1 | 3.2.1 |
| pytest | 9.0.3 | 9.0.3 |
| Playwright | 1.58.0 | 1.58.0 |
| pytest-playwright | 0.7.2 (used by e2e tests in conda env) | 0.7.2 |
| Pillow | pinned in dev requirements; not required by local runtime | 12.2.0 |

Local version probe:

```bash
python - <<'PY'
import importlib.metadata as md
import sys
print("python", sys.version.split()[0])
for name in ["trame", "trame-vuetify", "playwright", "pytest"]:
    print(name, md.version(name))
import paraview.simple as ps
print("paraview", ps.GetParaViewVersion())
PY
```

Docker version probe:

```bash
docker run --rm coral-visualizer-standalone \
  micromamba run -n coral python -c "import sys, importlib.metadata as md; \
print('python', sys.version.split()[0]); \
[print(n, md.version(n)) for n in ['trame','trame-vuetify','playwright','pytest','pytest-playwright','Pillow']]; \
import paraview.simple as ps; print('paraview', ps.GetParaViewVersion())"
```

## Usage with Docker

Original example at the official [Trame repo](https://github.com/Kitware/trame/tree/master/examples/deploy/docker/SingleFile).

The Docker image uses `micromamba` and a dedicated conda environment from
`conda-forge` so ParaView is available on Linux/arm64 as well. Python and
ParaView are constrained in `setup/environment-docker.yml`; runtime and dev
Python packages are installed from the pinned requirements files. The container starts the app with `--server` by default.

The Docker path does not install ParaView from `setup/requirements.txt`.
Instead, it provisions a dedicated conda environment from
`setup/environment-docker.yml`.

#### Pull the published image

Every push to the default branch, `main`, publishes a tested development
image to the GitHub Container Registry. The registry package is public:

```bash
docker pull ghcr.io/2listic/coral-visualizer:main
```

New images include `linux/amd64` and `linux/arm64`. A stable Git tag
(`vX.Y.Z`) on `main` publishes the same explicit container tag. The
`latest` alias follows the highest published stable version. Use an explicit
tag to keep a deployment on a particular release.

#### Build the image

```bash
docker build -t coral-visualizer-standalone .
```

#### Run the image on port 8008

```bash
docker run -it --rm -p 8008:8080 \
  --user "$(id -u):$(id -g)" \
  -v "$(pwd)/data:/deploy/data" \
  coral-visualizer-standalone
```

Then open at `http://127.0.0.1:8008/`.

Mount a data directory. `--data-directory` defaults to `/deploy/data`, which is
both what the file selector lists and where saves are written. The image ships it
empty, so without a mount there is nothing to open and saved work is discarded
when `--rm` removes the container.

`--user` runs the container as your own user. Without it the app runs as the
image's `mambauser` (UID 57439), which on Linux cannot write into a mounted
directory owned by you, so opening files works but saving fails with a permission
error.

Or if you need some prefix

```bash
docker run -it --rm -p 8008:8080 \
  --user "$(id -u):$(id -g)" \
  -v "$(pwd)/data:/deploy/data" \
  -e TRAME_URL_PREFIX=/my-app/sub/path \
  coral-visualizer-standalone
```

#### Verify the container serves HTTP

```bash
docker run -d --rm --name coral-visualizer-readme-verify -p 18080:8080 coral-visualizer-standalone
python - <<'PY'
import urllib.request
with urllib.request.urlopen("http://127.0.0.1:18080", timeout=5) as response:
    print(response.status)
PY
docker stop coral-visualizer-readme-verify
```

The ParaView backend starts correctly in the container and can render
offscreen, but on hosts without a full EGL/X stack you may still see startup
warnings such as `bad X server connection` or `Could not initialize a device`.
In the current setup those warnings are non-fatal: the app still starts and
ParaView can produce screenshots offscreen.

## Usage with Apptainer/Singularity

On HPC systems, where no Docker daemon is available, the published image can be
converted to a `.sif` and run unprivileged:

```bash
apptainer pull coral-visualizer.sif docker://ghcr.io/2listic/coral-visualizer:main
apptainer run --bind /path/to/meshes:/deploy/data coral-visualizer.sif
```

The app then listens on port 8080 of the host directly — Apptainer does not use a
network namespace, so no port mapping is needed.

Two details matter here:

- The container filesystem is read-only, so `--data-directory` has to point at a
  bind-mounted directory. The command above binds the host mesh directory over
  `/deploy/data`, which is where the image's default `--data-directory` points.
- Apptainer ignores the image `WORKDIR` and starts in the host's current
  directory. The image's startup command uses absolute paths for this reason; keep
  them absolute when editing the `CMD` in the `Dockerfile`.
- Apptainer runs the container as your own user, not the image's `mambauser`. The
  startup command therefore calls the environment's Python directly instead of
  `micromamba run`, which fails for any user other than `mambauser`.

Because the network is shared with the host, two people running the image on the
same node both try to use port 8080. To pick another port, pass the full command:

```bash
apptainer exec --bind /path/to/meshes:/deploy/data coral-visualizer.sif \
  /opt/conda/envs/coral/bin/python /deploy/app.py --server \
  --host 127.0.0.1 --port 8123 --data-directory /deploy/data
```

Binding to `127.0.0.1` keeps the app off the node's public interfaces; reach it
from your machine through an SSH tunnel (`ssh -L 8123:localhost:8123 <node>`).

## Tests

### Unit tests

```bash
pytest -q tests/ --ignore-glob=tests/test_e2e*.py
pytest -v tests/ --ignore-glob=tests/test_e2e*.py  # verbose
```

Run a single test file:

```bash
pytest -q tests/test_paraview_backend.py
```

### E2E tests

Run all tests (unit + e2e):

```bash
pytest -q
```

By default, E2E tests run in headless mode. To run them with a visible browser:

```bash
pytest tests/test_e2e_edit_selection_playwright.py --show-browser
```

Add `--slow-mo <ms>` to insert a delay between Playwright actions — useful for following along visually:

```bash
pytest tests/test_e2e_edit_selection_playwright.py --show-browser --slow-mo 500
```

To stream app logs to the terminal while e2e tests run:

```bash
E2E_STREAM_APP_LOGS=1 pytest -q tests/test_e2e_edit_selection_playwright.py
```

Run a single test function:

```bash
pytest -q tests/test_e2e_edit_selection_playwright.py::test_paraview_point_field_replace_box_selection_does_not_toggle_overlap
```

Test meshes live in `test_data/` so tests do not depend on the `data/` directory.

## CI/CD

### Pre-commit hooks

After installing dev dependencies, install the git hooks once:

```bash
pre-commit install
```

After that, formatting (`black`), linting (`ruff`), and unit tests (`pytest`) run automatically on every `git commit`.  
**NOTE:**  
E2E tests are excluded from the pre-commit hook — run them manually with the
conda environment when needed.  
The `coral-paraview` conda environment must be active so that `pytest` is on the path.

To run hooks manually against all files:

```bash
pre-commit run --all-files
```

Pin hook versions to latest with `pre-commit autoupdate`.

### Format and lint manually

```bash
black .             # auto-format
ruff check .        # lint
ruff check --fix .  # lint + auto-fix
```

### GitHub Actions

Two workflows run on push and pull requests to `main`:

- **CI** (`.github/workflows/test.yml`): builds the Docker image and runs the full
  test suite inside it via `micromamba run -n coral pytest -v tests/`.
- **Publish** (`.github/workflows/docker-publish.yml`): builds and pushes the Docker
  image for both architectures. Pull requests run the native unit and HTTP
  checks. Pushes to `main` and stable tag pushes publish only after both
  architectures pass.

## Architecture

[docs/logic_flows/](docs/logic_flows/) documents the main execution paths:
startup, file load, UI state sync, the controller → backend pattern, edit session
lifecycle, filter system, and a breakpoint guide for debugging with VS Code.

[docs/ui_structure.md](docs/ui_structure.md) has the full UI component tree.

## Troubleshooting

- `ModuleNotFoundError: No module named 'trame'` or `'paraview'`: use the conda
  `coral-paraview` environment or rebuild the Docker image.
- `ImportError: libhdf5.so.*` on `import paraview.simple`: the environment
  resolved a ParaView build linked against a different hdf5. Keep the patch pins
  in `setup/environment-docker.yml` and `tools/setup_pv_env.sh`, then recreate it.
- **ParaView unavailable even with `conda run`**: if a stale virtualenv is
  active in your shell, `conda run` inherits its `PATH` and `python` may
  resolve to the wrong interpreter. Run `deactivate` first, then retry.
- `Page.wait_for_selector` failures in e2e: verify the app starts cleanly, then
  rerun with `--show-browser` or `E2E_STREAM_APP_LOGS=1`.
- ParaView startup warnings about X/EGL/OSMesa can be non-fatal in Docker. The
  HTTP verification above is the quick check that the app still starts.
- If a local Docker HTTP check fails with permission errors, rerun the check
  outside a restricted sandbox or with permission to access localhost/Docker.

## Tools 

### Inspecting VTU files

`inspect_vtu.py` decodes and prints all cell types and data arrays from a `.vtu` file (binary/compressed and not human-readable).

```bash
python tools/inspect_vtu.py data/output.vtu            # print to console
python tools/inspect_vtu.py data/output.vtu -o out.txt # write to file
```

### Exploring the ParaView Python API

#### Jump-to-source lookup

`tools/pv_lookup.py` resolves a dotted ParaView symbol and prints the exact file and line number you can open in an editor:

```bash
python tools/pv_lookup.py simple.Show
python tools/pv_lookup.py servermanager.Proxy
```

#### Quick docstring lookup

```bash
python -c "from paraview import simple; help(simple.Show)"
```

Replace `simple.Show` with any other symbol (`simple.OpenDataFile`, `simple.ColorBy`, etc.).

### Opening ParaView scenes from Coral

The Visualizer opens VTK datasets through `/api/open?file=results/mesh.vtu`.
Opening a ParaView state (`.pvsm`) is disabled by default. To enable it,
mount a directory of reviewed scenes read-only under the data directory
and explicitly select it when starting the Visualizer.

```sh
python app.py --data-directory /deploy/data --trusted-pvsm-directory scenes
```

With this configuration, `/api/open?file=scenes/organ.pvsm` loads the state
through ParaView's `LoadState`. The path is relative to the data directory.
A scene outside `/deploy/data/scenes` is refused even when reached through a
symbolic link. The directory option accepts either a path relative to the
data directory or an absolute path within it.

**Only authorize curated states.** A state can contain programmable filters
that execute on the Visualizer server. Keep uploads and writable workflow
outputs outside the trusted directory. Use an isolated viewer session.

The state must contain one render view. ParaView restores the camera,
displays, filters and animation. Place reader datasets under the data
directory. Relative filenames resolve from the scene's directory. If an
archived absolute path is unavailable, the Visualizer looks for a file
with the same basename next to the scene.
