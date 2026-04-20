import os
import time

import requests


API_KEY = os.getenv("DASH_OCTOPRINT_API_KEY", "")
OCTOPRINT_BASE_URL = os.getenv("DASH_OCTOPRINT_URL", "http://localhost:5000")
SAFE_RANGES = {"x": (0, 200), "y": (0, 200), "z": (0, 100)}
SAFE_Z_HEIGHT = 100
INITIAL_POSITION = {"x": 5, "y": 130, "z": SAFE_Z_HEIGHT}


def build_headers():
    return {"X-Api-Key": API_KEY, "Content-Type": "application/json"}


def validate_coordinates(**axes):
    for axis, value in axes.items():
        if axis not in SAFE_RANGES:
            raise ValueError(f"Invalid axis: {axis}")
        min_val, max_val = SAFE_RANGES[axis]
        if not (min_val <= value <= max_val):
            raise ValueError(
                f"{axis.upper()} axis out of bounds: {value} not in ({min_val}, {max_val})"
            )
    return True


def get_current_position():
    try:
        response = requests.get(
            f"{OCTOPRINT_BASE_URL}/api/printer/position",
            headers=build_headers(),
            timeout=5,
        )
        if response.status_code == 200:
            return response.json().get("position", {})
        print(f"Failed to get position, status code: {response.status_code}")
        return {}
    except requests.RequestException as exc:
        print(f"Exception during get_current_position: {exc}")
        return {}


def move_printer(x=None, y=None, z=None, absolute=True, speed=2000):
    data = {"command": "jog", "absolute": absolute, "speed": speed}
    axes = {}
    if x is not None:
        axes["x"] = x
    if y is not None:
        axes["y"] = y
    if z is not None:
        axes["z"] = z

    if absolute:
        validate_coordinates(**axes)

    try:
        response = requests.post(
            f"{OCTOPRINT_BASE_URL}/api/printer/printhead",
            headers=build_headers(),
            json={**data, **axes},
            timeout=10,
        )
        if response.status_code == 204:
            return True
        if response.status_code in [404, 409]:
            print(
                f"[PRINTER ERROR] Move failed: {response.status_code} - "
                f"{response.json().get('error')}"
            )
            return False
        print(f"[PRINTER ERROR] Move failed: {response.status_code} - {response.text}")
        return False
    except requests.RequestException as exc:
        print(f"[PRINTER EXCEPTION] Move printer error: {exc}")
        return False


class PrinterController:
    def __init__(self):
        self.current_z = 0
        self.last_error = ""

    def _set_error(self, message):
        self.last_error = message
        print(message)

    def get_last_error(self):
        return self.last_error

    def clear_last_error(self):
        self.last_error = ""

    def safe_move_to(self, x=None, y=None, z=None, speed=2000):
        try:
            self.clear_last_error()
            current_pos = get_current_position()
            current_z = current_pos.get("z", 0)

            if current_z < SAFE_Z_HEIGHT and (x is not None or y is not None):
                if not move_printer(z=SAFE_Z_HEIGHT, speed=speed):
                    self._set_error(
                        f"Failed to raise Z axis via OctoPrint at {OCTOPRINT_BASE_URL}. "
                        "Please check the OctoPrint URL, API key, printer state, and network connection."
                    )
                    return False
                time.sleep(1)
                self.current_z = SAFE_Z_HEIGHT

            if x is not None or y is not None:
                if not move_printer(x=x, y=y, speed=speed):
                    self._set_error(
                        f"Failed to move XY via OctoPrint at {OCTOPRINT_BASE_URL}. "
                        "Please check the OctoPrint URL, API key, printer state, and network connection."
                    )
                    return False
                time.sleep(1)

            if z is not None and z != SAFE_Z_HEIGHT:
                if not move_printer(z=z, speed=speed):
                    self._set_error(
                        f"Failed to lower Z axis via OctoPrint at {OCTOPRINT_BASE_URL}. "
                        "Please check the OctoPrint URL, API key, printer state, and network connection."
                    )
                    return False
                time.sleep(1)
                self.current_z = z
            else:
                self.current_z = SAFE_Z_HEIGHT

            time.sleep(1.5)
            return True
        except Exception as exc:
            self._set_error(f"Exception in safe_move_to: {exc}")
            return False

    def emergency_stop(self):
        try:
            response = requests.post(
                f"{OCTOPRINT_BASE_URL}/api/job",
                headers=build_headers(),
                json={"command": "cancel"},
                timeout=10,
            )
            return response.status_code in (204, 409)
        except requests.RequestException as exc:
            print(f"Emergency stop failed: {exc}")
            return False


printer_controller = PrinterController()


def move_to_initial_position(speed=2000):
    try:
        return printer_controller.safe_move_to(
            x=INITIAL_POSITION["x"],
            y=INITIAL_POSITION["y"],
            z=SAFE_Z_HEIGHT,
            speed=speed,
        )
    except Exception as exc:
        printer_controller._set_error(f"Failed to move to initial position: {exc}")
        return False


def move_to_point_with_z_down(x, y, z_down=80, speed=2000):
    try:
        if not printer_controller.safe_move_to(z=SAFE_Z_HEIGHT, speed=speed):
            return False
        if not printer_controller.safe_move_to(x=x, y=y, speed=speed):
            return False
        if not printer_controller.safe_move_to(z=z_down, speed=speed):
            return False
        return True
    except Exception as exc:
        print(f"Exception in move_to_point_with_z_down: {exc}")
        return False
