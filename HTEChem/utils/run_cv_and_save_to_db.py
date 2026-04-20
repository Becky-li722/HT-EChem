import os

from HTEChem.backend.measure_cv import run_CV
from HTEChem.utils.cv_analysis import process_cv_data
from HTEChem.utils.save_record_to_db import save_cv_record_to_db


def run_cv_and_save_to_db(sample_id, x_index, y_index, save_folder):
    x_index = int(x_index)
    y_index = int(y_index)
    save_folder = os.path.abspath(save_folder)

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
    except Exception as exc:
        print(f"[WARNING] Database write failed, but the CV file was saved locally: {exc}")
    return filepath
