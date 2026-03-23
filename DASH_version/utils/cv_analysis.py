import numpy as np
import pandas as pd
from scipy.signal import savgol_filter


def process_cv_data(file_path):
    try:
        df = pd.read_csv(file_path, encoding="latin1", sep=",", engine="python")
        if len(df.columns) == 1:
            df = df.iloc[:, 0].str.split(",", expand=True)
            df.columns = df.iloc[0]
            df = df[1:]

        df.columns = df.columns.astype(str).str.strip().str.replace('"', '').str.replace('\ufeff', '', regex=False)
        x_col = next((col for col in df.columns if col.startswith("x")), None)
        y_col = x_col.replace("x", "y", 1) if x_col else None
        if not x_col or not y_col or y_col not in df.columns:
            return {"error": "Potential or current columns were not found."}

        potential = pd.to_numeric(df[x_col], errors="coerce").dropna().values
        current = pd.to_numeric(df[y_col], errors="coerce").dropna().values
        if len(potential) != len(current) or len(potential) < 15:
            return {"error": "Insufficient or mismatched CV data length."}

        peak_found, num_peaks, *_ = detect_peaks(potential, current)
        return {"peak_detected": peak_found, "num_peaks": num_peaks}
    except Exception as exc:
        return {"error": str(exc)}


def detect_peaks(potential, current, threshold_ratio=0.03, exclude_turning_points=True):
    length = len(current)
    window_length = min(max(15, length // 15 * 2 + 1), length if length % 2 == 1 else length - 1)
    if window_length < 5:
        window_length = 5 if length >= 5 else length

    filtered_current = savgol_filter(current, window_length=window_length, polyorder=3)
    deriv = np.gradient(filtered_current)
    second_deriv = np.gradient(deriv)
    zero_crossings = np.where(np.diff(np.sign(deriv)))[0]

    edge_exclude = int(0.1 * len(potential))
    valid_range = range(edge_exclude, len(potential) - edge_exclude)

    exclude_zone = set()
    if exclude_turning_points:
        pot_diff = np.diff(potential)
        turning_points = np.where(np.diff(np.sign(pot_diff)))[0]
        for tp in turning_points:
            exclude_zone.update(range(max(0, tp - 10), min(len(current), tp + 11)))

    current_max = np.max(np.abs(filtered_current))
    dynamic_threshold = current_max * threshold_ratio

    ox_peaks, red_peaks = [], []
    for i in zero_crossings:
        if i not in valid_range or i in exclude_zone:
            continue
        if abs(filtered_current[i]) < dynamic_threshold:
            continue
        if second_deriv[i] < 0 and filtered_current[i] > 0:
            ox_peaks.append(i)
        elif second_deriv[i] > 0 and filtered_current[i] < 0:
            red_peaks.append(i)

    peak_found = len(ox_peaks) > 0 and len(red_peaks) > 0
    return peak_found, len(ox_peaks + red_peaks), filtered_current, ox_peaks + red_peaks
