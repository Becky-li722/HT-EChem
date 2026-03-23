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


def run_OCP(stop_flag=None):
    def new_data_callback(new_data):
        return new_data

    manager = connect_instrument(callback=new_data_callback)
    if manager is None:
        raise RuntimeError("No instruments found. Please check hardware connection.")

    if stop_flag and stop_flag():
        manager.disconnect()
        return None

    method = pspymethods.open_circuit_potentiometry(run_time=10.0, interval_time=1.0)
    measurement = manager.measure(method)

    if stop_flag and stop_flag():
        try:
            manager.abort()
        except Exception as exc:
            print(f"Abort error: {exc}")
        manager.disconnect()
        return None

    if measurement is None:
        print("Failed to start OCP measurement")

    manager.disconnect()
    return None
