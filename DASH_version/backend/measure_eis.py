import csv
import datetime
import os
import sys

import clr


pspyinstruments = None
pspymethods = None


def ensure_palmsens_loaded():
    global pspyinstruments, pspymethods
    if pspyinstruments is not None and pspymethods is not None:
        return

    script_dir = os.path.dirname(os.path.realpath(__file__))
    sys.path.append(script_dir)
    dll_path = os.path.join(script_dir, "PalmSens.Core.dll")
    if not os.path.exists(dll_path):
        raise RuntimeError(
            "PalmSens.Core.dll is not included in the reviewer package. "
            "Add the vendor DLL locally to execute hardware measurements."
        )

    clr.AddReference(dll_path)
    from DASH_version.pspython import pspyinstruments as _pspyinstruments
    from DASH_version.pspython import pspymethods as _pspymethods

    pspyinstruments = _pspyinstruments
    pspymethods = _pspymethods


def connect_instrument(callback=None):
    ensure_palmsens_loaded()
    manager = pspyinstruments.InstrumentManager(new_data_callback=callback)
    instruments = pspyinstruments.discover_instruments()
    if not instruments:
        print("No instruments found.")
        return None
    if manager.connect(instruments[0]) != 1:
        print("Connection failed")
        return None
    return manager


def generate_filename(prefix, x=None, y=None, sample_id=None, folder="Data"):
    os.makedirs(folder, exist_ok=True)
    if sample_id:
        filename = f"{prefix}_{sample_id}.csv"
    else:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        coord_str = f"_x{x}_y{y}" if x is not None and y is not None else ""
        filename = f"{prefix}{coord_str}_{timestamp}.csv"
    return os.path.join(folder, filename)


def save_csv(data, filepath):
    if not data:
        print("No measurement data to save.")
        return

    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(data[0].keys())
        for row in data:
            writer.writerow(row.values())


def run_EIS(x=None, y=None, save_folder="EIS_Data", sample_id=None, stop_flag=None):
    data_buffer = []

    def new_data_callback(new_data):
        for point in new_data:
            data_buffer.append(point)

    manager = connect_instrument(callback=new_data_callback)
    if manager is None:
        raise RuntimeError("No instruments found. Please check hardware connection.")

    if stop_flag and stop_flag():
        manager.disconnect()
        return None

    method = pspymethods.electrochemical_impedance_spectroscopy(
        potential=0.5,
        amplitude=0.01,
        start_frequency=10000,
        stop_frequency=100,
        points_per_decade=10,
        open_circuit=False,
        return_to_init_potential=True,
        auto_current_range=False,
        current_range="10mA",
    )
    measurement = manager.measure(method)

    if stop_flag and stop_flag():
        try:
            manager.abort()
        except Exception as exc:
            print(f"Abort error: {exc}")
        manager.disconnect()
        return None

    if measurement is not None and data_buffer:
        filepath = (
            os.path.join(save_folder, f"EIS_{sample_id}.csv")
            if sample_id
            else generate_filename("EIS", x, y, sample_id, save_folder)
        )
        save_csv(data_buffer, filepath)
        manager.disconnect()
        first_point = data_buffer[0]
        return first_point.get("Zreal") or first_point.get("zre")

    manager.disconnect()
    return None
