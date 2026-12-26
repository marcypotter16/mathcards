# Mathcards — Basic distribution build with Nuitka

## Goal

Produce a standalone application folder that runs without Python or Typst installed on the player's machine. Bundle the Typst executable, fonts, templates and essential pre-rendered assets. Keep the existing renderer and game logic unchanged wherever possible.

## 1. Prepare the resources

Suggested layout (adapt paths to the existing repository):

```text
mathcards/
  main.py
  assets/
    ui/           # Title/logo and mathematical UI symbols
    cards/        # Pre-rendered operator, construction and Insight cards
    fonts/        # Required font files
  typst/
    typst.exe     # Windows; use typst on Linux/macOS
    templates/    # Existing dynamic rendering templates
  licenses/       # Third-party license notices
```

Generate the static assets using the existing Typst rendering pipeline before packaging. Include the title, card backs, fixed card faces and essential UI symbols. Keep dynamic elements and ring expressions rendered at runtime as they are now.

Use a pinned Typst release for the target operating system and CPU architecture. Include its license and the licenses of bundled fonts and any other redistributed resources. If templates import external Typst packages, bundle those dependencies too and configure their local lookup; otherwise keep templates self-contained.

## 2. Resolve bundled resources

Use paths relative to the application entry module, not the current working directory. In Nuitka standalone mode, bundled data is available relative to the compiled entry module's `__file__`.

```python
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
TYPST = ROOT / "typst" / (
    "typst.exe" if sys.platform == "win32" else "typst"
)
TEMPLATES = ROOT / "typst" / "templates"
```

Place this code in the entry module or adapt the root calculation if it lives in a nested module. Update the existing Typst invocation to use `TYPST` rather than searching the system PATH. Pass `--font-path` with the bundled fonts directory and `--ignore-system-fonts` for consistent rendering. Keep temporary sources and generated output in a writable temporary or user directory, not the installation folder. If templates are imported, ensure Typst's project root permits access to them.

## 3. Build with Nuitka

Install the game's existing dependencies in a clean virtual environment, then install Nuitka:

```sh
python -m pip install nuitka ordered-set zstandard
```

Build from the repository root:

```sh
python -m nuitka --mode=standalone --output-dir=build --include-data-dir=assets=assets --include-data-dir=typst/templates=typst/templates --include-data-dir=licenses=licenses main.py
```

Use the actual entry-point filename instead of `main.py` if different. Follow Nuitka's prompts for the platform compiler toolchain. Add any framework-specific Nuitka plugin only if the existing GUI framework requires it.

### Copy the Typst executable

Nuitka distinguishes executable binaries from ordinary data files. For this initial build, explicitly copy the native Typst executable into the finished distribution folder rather than relying on data-file inclusion flags to package it.

Windows (PowerShell):

```powershell
New-Item -ItemType Directory -Force build/main.dist/typst
Copy-Item typst/typst.exe build/main.dist/typst/typst.exe
```

Linux/macOS (shell):

```sh
mkdir -p build/main.dist/typst
cp typst/typst build/main.dist/typst/typst
chmod +x build/main.dist/typst/typst
```

Distribute the entire `build/main.dist/` folder, not just the main executable. Build separately on each target platform using its corresponding Typst binary. Start with standalone directory mode; do not introduce one-file packaging yet.

## 4. Verify the build

Test the distribution on a clean target machine or VM without Python or Typst installed, preferably offline.

- Launch the game from outside the repository and from a different working directory.
- Check the title, UI symbols, card faces and bundled fonts.
- Start a match and render a new element and a new ring expression using bundled Typst.
- Open an isomorphism explanation and verify dynamic rendering.
- Confirm that generated files can be written without modifying the installation folder.
- Confirm that the bundled Typst executable runs and that no network downloads are required.

If everything works, zip the complete distribution folder for the first portable release.

## Scope

No new caching architecture, background rendering workers, Rust bindings, installer or CI pipeline is required for this first build. The commands assume a Python entry point named `main.py` and the example resource layout; adapt them to the actual project. These instructions are a starting point, not a build tested against the Mathcards repository.

## Windows x64 build for this repository

Run from the repository root with uv, Visual Studio's x64 C++ tools, and a
Windows SDK installed:

```powershell
powershell -NoProfile -File .\build-windows.ps1
```

The script uses `build/.venv`, Nuitka 4.4.4, and the SHA-256-verified Typst 0.14.2
release. It prepares the existing Typst cache format under
`build/main.dist/assets/formula-cache`, bundles artwork, fonts and shaders, and
copies Typst and the redistribution notices into `build/main.dist`. The current
Typst sources are generated in Python. They have no external template or package
dependencies. Nuitka bundles SymPy and mpmath as bytecode to keep the native
compilation smaller.

Run `main.exe` from the finished directory. The compiled game stores generated
formulas and player preferences in `%LOCALAPPDATA%\Mathcards`. Set
`MATHCARDS_DATA_DIR` to an absolute path for an isolated test run. The same
executable supports `--capture <path> --exercise` for the preview smoke test.

After verifying the build, archive the entire directory:

```powershell
Compress-Archive -LiteralPath build/main.dist -DestinationPath build/Mathcards-win-x64.zip
```
