# NTE Graphics Injector

A graphics configuration utility for Neverness to Everness (NTE).

NTE Graphics Injector helps manage graphics settings, display controls, profiles and visual adjustments through a desktop interface.

## Features

- Graphics profile management.
- `Engine.ini` configuration management.
- Display detection and supported display controls.
- ICC profile assignment and preview tools.
- Profile screenshots and gallery.
- Linux desktop integration.
- Shared source and developer kit for building releases.

## Platform support

- **Linux:** Built, packaged and tested on Linux.
- **Windows:** Windows platform code and native build support are included, but a Windows release has not yet been verified.

Build each release natively on its target operating system using the same developer kit.

## Project structure

- `nte_graphics_injector.py` — Main application source.
- `nte_platform/` — Shared platform-specific functionality.
- `developer_kit/` — Developer tools, patches, tests and build scripts.
- `developer_kit/patches/` — Application patch tooling.
- `developer_kit/tests/` — Automated tests.
- `developer_kit/assets/` — Developer kit assets.
- `VERSION` — Application version.
- `requirements.txt` — Runtime dependencies.
- `LICENSE` — MIT License.

The developer kit and source project are the canonical place for changes. Packaged applications should be built from this source rather than edited directly.

## Requirements

- Python 3.10 or newer.
- Linux or Windows, depending on the target build.
- Tkinter.
- Dependencies listed in `requirements.txt`.

## Run from source on Linux

From the project directory:

    python3 -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt

Launch the application:

    .venv/bin/python nte_graphics_injector.py

## Developer kit setup

Install the build dependencies:

    .venv/bin/pip install -r developer_kit/requirements-build.txt

## Native Windows setup

Run these commands in PowerShell from the project directory.

Create and prepare the virtual environment:

    py -3 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m pip install -r developer_kit/requirements-build.txt

Run tests:

    .\.venv\Scripts\python.exe -m unittest discover -s developer_kit/tests -v

Build the Windows application:

    .\.venv\Scripts\python.exe developer_kit/build.py

For diagnostic console output:

    .\.venv\Scripts\python.exe developer_kit/build.py --console

Package the Windows release:

    .\.venv\Scripts\python.exe developer_kit/release_windows.py

The Windows application is built under `dist/windows/`.
The ZIP release is created under `releases/`.

Build and package Windows releases on native Windows.
A Linux build is not a substitute for a Windows build.
Extract the ZIP before running `run.bat`, and keep the
complete `NTEGraphicsInjector` directory together.

## Run tests

Compile the Python source:

    python3 -m py_compile nte_graphics_injector.py nte_platform/*.py developer_kit/*.py developer_kit/patches/*.py

Run the automated tests:

    python3 -m unittest discover -s developer_kit/tests -v

## Build the application

Build on the target operating system:

    .venv/bin/python developer_kit/build.py

For a console-enabled build:

    .venv/bin/python developer_kit/build.py --console

Build output is placed under `dist/`.

## Package a Linux release

After successfully building on Linux:

    .venv/bin/python developer_kit/release.py

The release archive is created under `releases/`.

## Install a Linux release

Install:

    .venv/bin/python developer_kit/install_linux.py

Update an existing installation:

    .venv/bin/python developer_kit/install_linux.py --update

## Important notes

- Back up configuration files before making changes.
- Only `Engine.ini` is intended to be modified by the injector.
- Graphics results depend on hardware, drivers, game updates and display configuration.
- ICC previews are approximations, not guaranteed representations of in-game colour output.
- Do not edit packaged application files directly. Make changes in the source project and rebuild.

## Disclaimer

This is an independent community project. It is not affiliated with, endorsed by, or sponsored by the developers or publishers of Neverness to Everness.

Use at your own discretion.

## License

Released under the MIT License. See [LICENSE](LICENSE).
