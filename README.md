This directory contains a code package derived from the original `HT-EChem` workspace.

## Included content

- `HT-EChem/`
  - `backend/`: instrument-control and motion-control logic
  - `pages/`: Dash pages for measurement control, data visualization, and CV analysis
  - `utils/`: CV processing, plotting, coordinate mapping, and database helpers
  - `pspython/`: Python wrappers used to interface with PalmSens software libraries
- `run_app.py`: entry point for the Dash application
- `requirements.txt`: Python dependencies for the reviewer package

## External dependencies not bundled here

- PalmSens vendor DLLs such as `PalmSens.Core.dll`
- An optional MySQL database containing the `sample_measurement` table
- Optional OctoPrint instance for printer motion control

The code can be inspected without these components. Hardware-backed actions will raise a clear runtime error until the required local dependencies are installed, and CV files can still be saved locally even when the optional database is unavailable.

Sample IDs are also used to generate local filenames for saved CV data, so uploaded or manually entered IDs should avoid filesystem-reserved characters.

## Minimal local setup

1. Create and activate a Python environment.
2. Install dependencies from `requirements.txt`.
3. Set environment variables if optional database or printer access is needed:
   - `DASH_DB_HOST`
   - `DASH_DB_PORT`
   - `DASH_DB_USER`
   - `DASH_DB_PASSWORD`
   - `DASH_DB_NAME`
   - `DASH_OCTOPRINT_URL`
   - `DASH_OCTOPRINT_API_KEY`
   - `DASH_DATA_DIR`
4. Run:

```bash
python run_app.py
```

## Notes for reviewers

- The package preserves the main module structure of the working project so the measurement workflow can be traced directly.

