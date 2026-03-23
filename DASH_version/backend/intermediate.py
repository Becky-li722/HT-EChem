import os
import time

from DASH_version.backend.measure_cv import run_CV
from DASH_version.backend.printer_control import printer_controller
from DASH_version.utils.cv_analysis import process_cv_data


INTERMEDIATE_POINTS = [
    {"x": 165, "y": 20, "z": 80},
    {"x": 165, "y": 38, "z": 80},
    {"x": 165, "y": 73, "z": 80},
]


def visit_intermediate_points(points=None, descend=15, pause=10, save_folder="intermediate_cv_data"):
    logs = []
    try:
        if points is None:
            points = INTERMEDIATE_POINTS
        if not isinstance(points, list):
            raise TypeError("points must be a list")

        os.makedirs(save_folder, exist_ok=True)

        for i, point in enumerate(points[:2]):
            logs.append(f"Moving to intermediate point {i + 1} at {point}")
            printer_controller.safe_move_to(z=100)
            printer_controller.safe_move_to(x=point["x"], y=point["y"])
            printer_controller.safe_move_to(z=point["z"])

            for j in range(3):
                logs.append(f"Descend-lift cycle {j + 1} at point {i + 1}")
                printer_controller.safe_move_to(z=point["z"] - descend)
                printer_controller.safe_move_to(z=point["z"])
                time.sleep(min(pause, 1))

        point = points[2]
        logs.append("Moving to final intermediate point for CV measurement.")
        printer_controller.safe_move_to(z=100)
        printer_controller.safe_move_to(x=point["x"], y=point["y"])
        printer_controller.safe_move_to(z=point["z"])
        time.sleep(1)

        printer_controller.safe_move_to(z=point["z"] - descend)
        time.sleep(5)

        cv_file = run_CV(
            x=point["x"],
            y=point["y"],
            zreal=point["z"] - descend,
            save_folder=save_folder,
            sample_id="intermediate_cv",
        )

        if not cv_file:
            logs.append("Intermediate-point CV measurement failed.")
            return False, logs

        result = process_cv_data(cv_file)
        if "error" in result:
            logs.append(f"CV processing error: {result['error']}")
            return False, logs

        if result["peak_detected"]:
            logs.append(
                f"Peak detected at the intermediate check point. "
                f"Detected peak count: {result['num_peaks']}"
            )
            return False, logs

        logs.append(
            f"No peak detected at the intermediate check point. "
            f"Detected peak count: {result['num_peaks']}"
        )
        return True, logs
    except Exception as exc:
        logs.append(f"Error during intermediate-point visit: {exc}")
        return False, logs
