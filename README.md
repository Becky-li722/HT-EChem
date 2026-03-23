# DASH Reviewer Package

This repository contains a cleaned reviewer-facing code package for the `DASH_version` electrochemistry platform used in the manuscript submission to *Device*.

The package preserves the main project structure while removing local secrets, machine-specific paths, and nonessential development artifacts. It is intended to let editors and reviewers inspect the software architecture, measurement workflow, and analysis pipeline without needing access to the full private working repository.

## What This Repository Includes

- `DASH_version/backend/`
  Measurement-control logic for CV, EIS, OCP, printer motion, and intermediate cleaning steps.
- `DASH_version/pages/`
  Dash application pages for measurement control, CV visualization, and database-backed data review.
- `DASH_version/utils/`
  Supporting utilities for CV analysis, plotting, coordinate mapping, file handling, and database writes.
- `DASH_version/pspython/`
  Python-side wrappers used by the PalmSens integration layer.
- `run_app.py`
  Minimal application entry point for launching the Dash interface.

## What Was Removed or Sanitized

- Hard-coded database credentials
- Hard-coded OctoPrint API credentials
- Machine-specific absolute save paths
- Local cache files and runtime artifacts
- Proprietary PalmSens DLL binaries

## Repository Scope

This repository is designed as a manuscript support package, not as a full commercial or production-ready software release.

Hardware-backed workflows still depend on local instrument software and infrastructure that are not redistributed here, including:

- PalmSens vendor DLLs such as `PalmSens.Core.dll`
- A reachable MySQL database with the expected schema
- An optional OctoPrint service for printer control

The codebase can still be inspected and the Dash app can be launched without bundling those private binaries, but hardware-triggered actions will only run in a properly configured local environment.

## Quick Start

1. Create or activate a Python environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the Dash application:

```bash
python run_app.py
```

4. Open the local app in your browser:

```text
http://127.0.0.1:8050/
```

## Optional Environment Variables

Set these only if you want database-backed or hardware-backed functionality:

- `DASH_DB_HOST`
- `DASH_DB_PORT`
- `DASH_DB_USER`
- `DASH_DB_PASSWORD`
- `DASH_DB_NAME`
- `DASH_OCTOPRINT_URL`
- `DASH_OCTOPRINT_API_KEY`
- `DASH_DATA_DIR`

## Suggested Citation / Availability Language

Example wording for a manuscript code availability statement:

`The reviewer version of the software used in this study is provided in a dedicated repository accompanying submission. A public archived version will be released upon acceptance.`

## Notes

- This package keeps the logic readable for peer review while avoiding exposure of private credentials and machine-specific configuration.
- Some legacy naming and module organization were preserved to match the experimental codebase used during the study.
