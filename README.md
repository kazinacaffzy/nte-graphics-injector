# NTE Graphics Injector

A desktop graphics configuration and display management utility for **Neverness to Everness (NTE)**, created by **Caffzy**.

NTE Graphics Injector brings graphics profiles, Engine.ini configuration, display controls and colour-management tools together in one convenient interface. It includes Linux and Windows platform support, with a shared source project and developer kit.

## Screenshots

Screenshots of the application interface, including its graphics, display and profile-management tools.

| Application | Application |
|:---:|:---:|
| ![Application screenshot 1](docs/screenshots/app1.png) | ![Application screenshot 2](docs/screenshots/app2.png) |
| ![Application screenshot 3](docs/screenshots/app3.png) | ![Application screenshot 4](docs/screenshots/app4.png) |
| ![Application screenshot 5](docs/screenshots/app5.png) | ![Application screenshot 6](docs/screenshots/app6.png) |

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
- **Windows:** Automated tests, native build and release packaging have succeeded in GitHub Actions. Real-world testing on a Windows PC is still pending.

Build each release natively on its target operating system using the same developer kit.

Windows support is still being validated. Some hardware-specific display and colour controls are unavailable on Windows.

## Getting started

### Downloads

- [GitHub Releases](https://github.com/kazinacaffzy/nte-graphics-injector/releases) — published application packages when available.
- [GitHub repository](https://github.com/kazinacaffzy/nte-graphics-injector) — source code and project files.
- [Windows build workflows](https://github.com/kazinacaffzy/nte-graphics-injector/actions) — Windows build results and temporary downloadable artifacts.

There is currently no permanent release package published on GitHub Releases. When a release is published, it will appear on that page.

Until then, Windows builds can be obtained from successful Windows build workflow runs. Open a successful run and download its artifact from the Artifacts section. You may need to sign in to GitHub. These downloads are temporary and expire after the workflow's artifact retention period.

### Which instructions should I follow?

- **Want to run the Linux application?** Follow the Linux installation or source instructions below.
- **Have a Windows release ZIP or workflow artifact?** Extract the complete download and run `run.bat` from the extracted folder. Keep the complete `NTEGraphicsInjector` directory together.
- **Want to modify the application or build a release?** Follow the developer setup and build instructions in this README.

## Project structure

- `nte_graphics_injector.py` — Main application source.
- `nte_platform/` — Shared platform-specific functionality.
- `developer_kit/` — Developer tools, patches, tests and build scripts.
- `developer_kit/patches/` — Application patch tooling.
- `developer_kit/tests/` — Automated tests.
- `developer_kit/assets/` — Developer kit assets.
- `docs/screenshots/` — README application screenshots.
- `VERSION` — Application version.
- `requirements.txt` — Runtime dependencies.
- `LICENSE` — MIT License.

The developer kit and source project are the canonical location for development and changes. Make changes here, then rebuild the packaged application. Do not edit packaged application files directly.

## Requirements

These requirements apply when running the application from source or building it. Packaged application users do not normally need to install Python or the development dependencies separately.

- Python 3.10 or newer.
- Linux or Windows, depending on the target build.
- Tkinter (on some Linux distributions, install it separately using your package manager).
- Dependencies listed in `requirements.txt`.

## Run from source on Linux

From the project directory:

    python3 -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt

Launch the application:

    .venv/bin/python nte_graphics_injector.py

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

    .venv/bin/python -m py_compile nte_graphics_injector.py nte_platform/*.py developer_kit/*.py developer_kit/patches/*.py

Run the automated tests:

    .venv/bin/python -m unittest discover -s developer_kit/tests -v

## Developer kit setup (Linux)

First complete the Linux source setup above to create the virtual environment and install the runtime dependencies. Then install the additional tools needed to build and package the application:

    .venv/bin/pip install -r developer_kit/requirements-build.txt

## Build the Linux application

Build the Linux application from the project directory:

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
