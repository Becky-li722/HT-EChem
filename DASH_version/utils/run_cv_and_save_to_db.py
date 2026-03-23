import os

from DASH_version.backend.measure_cv import run_CV
from DASH_version.utils.cv_analysis import process_cv_data
from DASH_version.utils.file_utils import safe_create_onedrive_dir
from DASH_version.utils.save_record_to_db import save_cv_record_to_db


def run_cv_and_save_to_db(sample_id, x_index, y_index, save_folder):
    x_index = int(x_index)
    y_index = int(y_index)
    save_folder = os.path.abspath(save_folder)

    try:
        safe_create_onedrive_dir(save_folder)
    except Exception as exc:
        print(f"[ERROR] Failed to prepare save directory: {exc}")
        return None

    try:
        filepath = run_CV(x=x_index, y=y_index, save_folder=save_folder, sample_id=sample_id)
        if not filepath or not os.path.exists(filepath):
            print(f"[ERROR] Measurement did not produce a CSV file: {filepath}")
            return None
    except Exception as exc:
        print(f"[ERROR] CV measurement failed: {exc}")
        return None

    try:
        result = process_cv_data(filepath)
        has_peak = result.get("peak_detected", False) if isinstance(result, dict) else False
    except Exception as exc:
        print(f"[ERROR] CV processing failed: {exc}")
        has_peak = False

    try:
        save_cv_record_to_db(sample_id, x_index, y_index, filepath, has_peak)
        return filepath
    except Exception as exc:
        print(f"[ERROR] Database write failed: {exc}")
        return None
