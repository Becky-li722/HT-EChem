import asyncio
import csv
import datetime
import os
import sys
import threading
import time
import traceback

import clr

from HTEChem.utils.cv_plotter import plot_single_cv
from HTEChem.utils.file_utils import safe_create_onedrive_dir


pspyinstruments = None
pspymethods = None


def sanitize_sample_id(sample_id):
    if sample_id is None:
        return None
    cleaned = "".join(
        "_" if char in '<>:"/\\|?*' else char for char in str(sample_id).strip()
    )
    cleaned = cleaned.rstrip(". ")
    return cleaned or None


def load_palmsens_dll():
    script_dir = os.path.dirname(os.path.realpath(__file__))
    sys.path.append(script_dir)
    dll_path = os.path.join(script_dir, "PalmSens.Core.dll")
    if not os.path.exists(dll_path):
        raise RuntimeError(
            "PalmSens.Core.dll is not included in the reviewer package. "
            "Add the vendor DLL locally to execute hardware measurements."
        )
    clr.AddReference(dll_path)


def ensure_palmsens_loaded():
    global pspyinstruments, pspymethods
    if pspyinstruments is not None and pspymethods is not None:
        return

    load_palmsens_dll()
    from HTEChem.pspython import pspyinstruments as _pspyinstruments
    from HTEChem.pspython import pspymethods as _pspymethods

    pspyinstruments = _pspyinstruments
    pspymethods = _pspymethods


def connect_instrument(callback=None):
    ensure_palmsens_loaded()
    manager = pspyinstruments.InstrumentManager(new_data_callback=callback)
    instruments = pspyinstruments.discover_instruments()
    if not instruments:
        print("[PalmSens ERROR] No instruments found.")
        return None
    if manager.connect(instruments[0]) != 1:
        print("[PalmSens ERROR] Connection failed.")
        return None
    return manager


def generate_filename(prefix, x=None, y=None, sample_id=None, folder="Data"):
    folder = os.path.abspath(folder)

    x_int = int(x) if x is not None else None
    y_int = int(y) if y is not None else None

    safe_sample_id = sanitize_sample_id(sample_id)

    if safe_sample_id:
        filename = f"{prefix}_{safe_sample_id}.csv"
    else:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        coord_str = f"_x{x_int}_y{y_int}" if x_int is not None and y_int is not None else ""
        filename = f"{prefix}{coord_str}_{timestamp}.csv"

    return os.path.join(folder, filename)


def save_csv(data_buffer, filepath, extra_column=None):
    if not data_buffer:
        print("[WARNING] No measurement data to save.")
        return

    if extra_column and len(extra_column[1]) != len(data_buffer):
        extra_column = None

    with open(filepath, "w", newline="", encoding="utf-8") as csvfile:
        writer = csv.writer(csvfile)
        headers = list(data_buffer[0].keys())
        if extra_column:
            headers.append(extra_column[0])
        writer.writerow(headers)

        for i, point in enumerate(data_buffer):
            row = list(point.values())
            if extra_column:
                row.append(extra_column[1][i])
            writer.writerow(row)


def run_CV(x=None, y=None, save_folder="CV_Data", zreal=0, sample_id=None, stop_event: threading.Event = None):
    x_int = int(x) if x is not None else None
    y_int = int(y) if y is not None else None

    manager = None

    try:
        data_buffer = []
        xdata, ydata = [], []
        data_lock = threading.Lock()

        def new_data_callback(new_data):
            if manager is None:
                return

            with data_lock:
                for point in new_data:
                    voltage = point.get("V") or point.get("Potential") or point.get("x")
                    current = point.get("uA") or point.get("Current") or point.get("y")
                    if voltage is not None and current is not None:
                        xdata.append(voltage)
                        ydata.append(current)
                        data_buffer.append(point)

        manager = connect_instrument(callback=new_data_callback)
        if not manager:
            raise RuntimeError("Instrument connection failed.")

        if stop_event and stop_event.is_set():
            manager.disconnect()
            return None

        method = pspymethods.cyclic_voltammetry(
            current_range_start=pspymethods.get_current_range(8),
            equilibration_time=2,
            begin_potential=-0.2,
            vertex1_potential=1.0,
            vertex2_potential=-0.6,
            step_potential=0.01,
            scanrate=0.05,
            auto_current_range=False,
            return_to_initial_potential=True,
        )
        method.nScans = 1

        measurement_done_event = threading.Event()
        measurement_error_flag = False

        def measurement_thread_target():
            nonlocal measurement_error_flag
            loop = None
            try:
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)

                manager.measure(method)
            except Exception:
                traceback.print_exc()
                measurement_error_flag = True
            finally:
                if loop and not loop.is_closed():
                    loop.close()
                measurement_done_event.set()

        worker = threading.Thread(target=measurement_thread_target, name="PS_MeasurementThread")
        worker.daemon = True
        worker.start()

        timeout = 3000
        start_time = time.time()

        while not measurement_done_event.is_set():
            if stop_event and stop_event.is_set():
                try:
                    manager.abort()
                except Exception:
                    traceback.print_exc()
                break

            if time.time() - start_time > timeout:
                try:
                    manager.abort()
                except Exception:
                    traceback.print_exc()
                measurement_error_flag = True
                break
            time.sleep(0.1)

        worker.join(timeout=5)
        if measurement_error_flag or not data_buffer:
            return None

        folder_abs = os.path.abspath(save_folder)
        safe_create_onedrive_dir(folder_abs)
        filepath = generate_filename("CV", x_int, y_int, sample_id, folder_abs)
        save_csv(data_buffer, filepath)

        try:
            if len(xdata) > 1 and len(ydata) > 1:
                fig = plot_single_cv(filepath, label=sample_id, smooth=True, show_corrected=False, mark_peaks=True)
                image_path = filepath.replace(".csv", ".png")
                fig.write_image(image_path, scale=3)
        except Exception:
            traceback.print_exc()

        return filepath

    except Exception as exc:
        print(f"[FATAL ERROR] CV measurement failed: {type(exc).__name__}: {exc}")
        traceback.print_exc()
        return None
    finally:
        try:
            if manager:
                manager.disconnect()
        except Exception:
            traceback.print_exc()
