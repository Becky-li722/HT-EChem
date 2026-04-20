import base64
import io
import os
import string
import zipfile
from datetime import datetime

import dash
import dash_bootstrap_components as dbc
import pandas as pd
from dash import Input, Output, State, ctx, dcc, html

from HTEChem.backend.intermediate import visit_intermediate_points
from HTEChem.backend.measure_ocp import run_OCP
from HTEChem.backend.measure_cv import sanitize_sample_id
from HTEChem.backend.printer_control import move_to_initial_position, printer_controller
from HTEChem.utils.coordinate import index_to_platform_coords
from HTEChem.utils.cv_analysis import process_cv_data
from HTEChem.utils.cv_plotter import plot_single_cv
from HTEChem.utils.run_cv_and_save_to_db import run_cv_and_save_to_db

state = {
    "sample_id_map": {},
    "cv_status": {},
    "measured_set": set(),
    "measure_index": 0,
    "emergency_stop": False,
    "current_point": None,
    "save_path": None,
    "grid_rows": 8,
    "grid_cols": 12,
    "selected_x": None,
    "selected_y": None,
    "manual_path": None,
    "busy": False,
    "auto_save_path": None,
    "log_messages": [],
    "auto_measuring": False,
    "points_to_measure": [],
}

DEFAULT_DATA_DIR = os.getenv("DASH_DATA_DIR", os.path.abspath("reviewer_data"))

def safe_run(func, *args, success_msg=None, error_msg=None, **kwargs):
    try:
        result = func(*args, **kwargs)
        if result is False:
            detailed_error = ""
            if func == printer_controller.safe_move_to:
                detailed_error = printer_controller.get_last_error()
            elif func == move_to_initial_position:
                detailed_error = printer_controller.get_last_error()
            if detailed_error:
                return False, f"{error_msg or 'Error'}: {detailed_error}"
            return False, error_msg or "Operation failed"
        return True, success_msg or result
    except Exception as exc:
        return False, f"{error_msg or 'Error'}: {exc}"


def get_save_path_current():
    return state.get("manual_path") or state.get("auto_save_path")


def ensure_auto_save_path():
    if state.get("manual_path"):
        return state["manual_path"]
    if state.get("auto_save_path"):
        return state["auto_save_path"]

    folder_name = datetime.now().strftime("Experiment_%Y%m%d_%H%M%S")
    full_path = os.path.join(DEFAULT_DATA_DIR, folder_name)
    state["auto_save_path"] = full_path
    state["save_path"] = full_path
    append_log(f"Reserved automatic save folder: {full_path}")
    return full_path


def format_coord_key(x, y):
    return f"{x}_{y}"


def parse_coord_key(key):
    return map(int, key.split("_")) if isinstance(key, str) and "_" in key else (None, None)


def update_state_from_store(stored_state):
    if not stored_state:
        return
    stored = stored_state.copy()
    stored["measured_set"] = set(stored.get("measured_set", []))
    state.update(stored)


def prepare_state_for_store():
    stored = state.copy()
    stored["measured_set"] = list(stored["measured_set"])
    return stored


def append_log(message, level="INFO"):
    timestamp = datetime.now().strftime("%H:%M:%S")
    state["log_messages"].append(f"[{timestamp}] {level}: {message}")


def render_log_messages():
    return [html.P(msg) for msg in state["log_messages"]]


def create_status_emoji(coord_str, sid):
    if not sid:
        return "", "light"
    if state["current_point"] == coord_str:
        return "RUN", "success"
    if coord_str in state["cv_status"]:
        status = state["cv_status"][coord_str]
        if status == "peak":
            return "PEAK", "danger"
        if status == "no_peak":
            return "NO PEAK", "warning"
        return "DATA", "info"
    if sid and get_save_path_current():
        safe_sid = sanitize_sample_id(sid)
        cv_file = os.path.join(get_save_path_current(), f"CV_{safe_sid}.csv") if safe_sid else ""
        if os.path.exists(cv_file):
            try:
                result = process_cv_data(cv_file)
                return ("PEAK", "danger") if result.get("peak_detected") else ("NO PEAK", "warning")
            except Exception:
                return "DATA", "info"
    return "Pending", "light"


def sample_card(coord, sid):
    x, y = coord
    coord_str = format_coord_key(x, y)
    emoji, color = create_status_emoji(coord_str, sid)
    selected_coord = format_coord_key(state["selected_x"], state["selected_y"]) if state["selected_x"] is not None else None
    border_style = "4px solid #0d6efd" if selected_coord == coord_str else "1px solid #ccc"
    status_style = {
        "fontSize": "13px",
        "fontWeight": "600",
        "lineHeight": "1.1",
        "minHeight": "16px",
        "marginBottom": "6px",
        "color": "#495057",
        "textTransform": "uppercase" if emoji else "none",
        "letterSpacing": "0.4px" if emoji else "normal",
    }
    card_content = html.Div([
        html.Div(emoji, style=status_style),
        html.Div(f"{sid or 'Empty'}", style={"fontSize": "12px", "color": "black"}),
        html.Div(f"({string.ascii_uppercase[y]}{x + 1})", style={"fontSize": "10px", "color": "#6c757d"}),
    ], style={"width": "100%"})
    return dbc.Button(
        card_content,
        id={"type": "sample-card-button", "index_x": x, "index_y": y},
        style={
            "width": "95px",
            "height": "100px",
            "margin": "5px",
            "border": border_style,
            "padding": "5px",
            "display": "flex",
            "flexDirection": "column",
            "alignItems": "center",
            "justifyContent": "center",
            "backgroundColor": "#f8f9fa",
            "overflow": "hidden",
            "textAlign": "center",
            "whiteSpace": "normal",
        },
        color=color,
    )


def run_auto_measurement_step():
    if not state.get("auto_measuring", False):
        return True, render_log_messages(), dash.no_update

    points_to_measure = state.get("points_to_measure", [])
    idx = state.get("measure_index", 0)
    if idx >= len(points_to_measure):
        state.update({"auto_measuring": False, "current_point": None, "points_to_measure": []})
        append_log("Automatic measurement workflow completed.")
        return True, render_log_messages(), prepare_state_for_store()

    key_str, sid = points_to_measure[idx]
    x, y = parse_coord_key(key_str)
    state["current_point"] = key_str
    append_log(f"Measuring point {sid} at ({x}, {y}).")
    try:
        save_path = ensure_auto_save_path()
        safe_sid = sanitize_sample_id(sid)
        cv_file = os.path.join(save_path, f"CV_{safe_sid}.csv") if safe_sid else ""
        if cv_file and os.path.exists(cv_file):
            result = process_cv_data(cv_file)
            state["cv_status"][key_str] = "peak" if result.get("peak_detected") else "no_peak"
            state["measured_set"].add(sid)
            state["measure_index"] += 1
            state["current_point"] = None
            return False, render_log_messages(), prepare_state_for_store()

        px, py = index_to_platform_coords(x, y)
        move_success = printer_controller.safe_move_to(x=px, y=py, z=27)
        if not move_success:
            state["cv_status"][key_str] = "move_fail"
            state["measure_index"] += 1
            state["current_point"] = None
            state["auto_measuring"] = False
            state["points_to_measure"] = []
            detailed_error = printer_controller.get_last_error()
            append_log(
                f"Printer move failed for {sid}: {detailed_error or 'Unknown OctoPrint/printer error.'}",
                "ERROR",
            )
            append_log("Automatic measurement stopped because printer motion failed.", "CRITICAL")
            return True, render_log_messages(), prepare_state_for_store()

        try:
            result_msg = run_cv_and_save_to_db(sid, x, y, save_path)
        except Exception as exc:
            result_msg = None
            append_log(f"CV measurement raised an exception for {sid}: {exc}", "ERROR")
        if not result_msg:
            state["cv_status"][key_str] = "measure_fail"
            state["measure_index"] += 1
            state["current_point"] = None
            state["auto_measuring"] = False
            state["points_to_measure"] = []
            append_log(f"CV measurement failed for {sid}.", "ERROR")
            append_log("Automatic measurement stopped because CV acquisition failed.", "CRITICAL")
            return True, render_log_messages(), prepare_state_for_store()

        result = process_cv_data(result_msg)
        state["measured_set"].add(sid)
        state["cv_status"][key_str] = "peak" if result.get("peak_detected") else "no_peak"
        clean_success, clean_msg = visit_intermediate_points(save_folder=save_path)
        clean_msg_text = " | ".join(clean_msg) if isinstance(clean_msg, list) else str(clean_msg)
        append_log(f"Cleaning workflow result: {clean_msg_text}", "INFO" if clean_success else "ERROR")
        if not clean_success:
            state["cv_status"][key_str] = "clean_fail"
        state["measure_index"] += 1
        state["current_point"] = None
        return False, render_log_messages(), prepare_state_for_store()
    except Exception as exc:
        state["cv_status"][key_str] = "exception_fail"
        state["measure_index"] += 1
        state["current_point"] = None
        state["auto_measuring"] = False
        state["points_to_measure"] = []
        append_log(f"Unhandled auto-measurement error: {exc}", "ERROR")
        append_log("Automatic measurement stopped because an unexpected error occurred.", "CRITICAL")
        return True, render_log_messages(), prepare_state_for_store()


def create_grid():
    grid_elements = []
    col_labels = [html.Div("", style={"width": "50px", "margin": "5px"})]
    col_labels.extend(
        html.Div(f"{x + 1}", style={"width": "95px", "textAlign": "center", "fontWeight": "bold", "margin": "5px"})
        for x in range(state["grid_cols"])
    )
    grid_elements.append(html.Div(col_labels, style={"display": "flex"}))
    for y in range(state["grid_rows"]):
        row_elements = [html.Div(string.ascii_uppercase[y], style={"width": "50px", "textAlign": "center", "fontWeight": "bold", "margin": "5px"})]
        row_elements.extend(sample_card((x, y), state["sample_id_map"].get(format_coord_key(x, y), "")) for x in range(state["grid_cols"]))
        grid_elements.append(html.Div(row_elements, style={"display": "flex"}))
    return grid_elements


layout = dbc.Container([
    html.H2("Automated Electrochemistry Dashboard", className="text-center my-3"),
    html.P(f"Current save path: {state['save_path'] or 'Not configured'}", className="text-muted"),
    dbc.Row([
        dbc.Col([
            dbc.Label("Use manual save folder"),
            dbc.Checklist(options=[{"label": "Enable", "value": True}], value=[], id="manual-save-checkbox", switch=True),
            dcc.Input(id="manual-path-input", type="text", placeholder="Enter a folder path for experimental output", style={"width": "100%"}, value=state.get("manual_path", ""), disabled=True),
            html.Div(id="save-path-status", className="my-2"),
            dcc.Upload(id="upload-excel", children=dbc.Button("Upload sample sheet (.xlsx)", color="info", className="mt-3"), multiple=False, className="mt-2"),
            html.Div(id="upload-status", className="my-2"),
        ], width=4),
        dbc.Col([
            dbc.ButtonGroup([
                dbc.Button("Auto Measure", id="btn-auto-measure", color="success", className="me-2"),
                dbc.Button("Emergency Stop", id="btn-emergency-stop", color="danger", className="me-2"),
                dbc.Button("Home", id="btn-home", color="secondary", className="me-2"),
                dbc.Button("Clean", id="btn-clean", color="warning", className="me-2"),
                dbc.Button("Export Data", id="btn-export-all", color="primary"),
            ], className="mb-3"),
            html.Div([
                dbc.Badge("Measuring", color="success", className="me-1"),
                dbc.Badge("Peak", color="danger", className="me-1"),
                dbc.Badge("No Peak", color="warning", className="me-1"),
                dbc.Badge("Has Data", color="info", className="me-1"),
                dbc.Badge("Pending", color="light", text_color="dark"),
            ], className="mb-3"),
            html.Hr(),
            html.H5("Measurement Log"),
            html.Div(id="measure-log", style={"backgroundColor": "#f8f9fa", "padding": "10px", "minHeight": "150px", "maxHeight": "300px", "overflowY": "auto"}),
            dbc.Button("Clear Log", id="clear-log-btn", color="light", size="sm", className="mt-2"),
            dbc.Button("Reset State", id="reset-app-state-btn", color="danger", size="sm", className="mt-2 ms-2"),
        ], width=8, className="d-flex flex-column align-items-end justify-content-start"),
    ]),
    html.Hr(),
    html.H4("Sample Grid"),
    html.Div(id="grid-map", children=create_grid(), className="d-flex flex-column align-items-center my-3"),
    html.Div(id="selected-point-controls", className="my-4"),
    dcc.Interval(id="interval-timer", interval=2000, n_intervals=0, disabled=True),
    dcc.Download(id="download-data-zip"),
    dcc.Store(id="global-state-store", data=prepare_state_for_store()),
], fluid=True)


@dash.callback(
    Output("manual-path-input", "disabled"),
    Output("manual-path-input", "value"),
    Output("save-path-status", "children"),
    Input("manual-save-checkbox", "value"),
    Input("manual-path-input", "value"),
    prevent_initial_call=False,
)
def toggle_manual_path(manual_checked, manual_path_value):
    if manual_checked:
        state["manual_path"] = manual_path_value
        state["save_path"] = manual_path_value
        if manual_path_value:
            return False, manual_path_value, dbc.Alert(
                f"Using folder: {manual_path_value} (will be created when data is first saved)",
                color="success",
            )
        return False, manual_path_value, dbc.Alert("Please provide a valid folder path.", color="warning")
    state["manual_path"] = None
    state["save_path"] = state["auto_save_path"]
    auto_path = state["auto_save_path"] or "Will be created when a measurement or export starts."
    return True, "", dbc.Alert(f"Automatic save path: {auto_path}", color="info")


@dash.callback(
    Output("upload-status", "children"),
    Output("global-state-store", "data"),
    Input("upload-excel", "contents"),
    State("upload-excel", "filename"),
    Input({"type": "sample-card-button", "index_x": dash.ALL, "index_y": dash.ALL}, "n_clicks"),
    Input("clear-log-btn", "n_clicks"),
    Input("reset-app-state-btn", "n_clicks"),
    State("global-state-store", "data"),
)
def unified_ui_callback(upload_contents, filename, card_clicks, clear_clicks, reset_clicks, stored_state):
    update_state_from_store(stored_state)
    triggered_id = ctx.triggered_id
    upload_status = dash.no_update
    if triggered_id == "reset-app-state-btn" and reset_clicks:
        state.update({
            "sample_id_map": {}, "cv_status": {}, "measured_set": set(), "measure_index": 0,
            "emergency_stop": False, "current_point": None, "save_path": state["auto_save_path"],
            "selected_x": None, "selected_y": None, "manual_path": None, "busy": False,
            "auto_measuring": False, "points_to_measure": [], "log_messages": ["Application state was reset."],
        })
        upload_status = dbc.Alert("Application state reset successfully.", color="success")
    elif triggered_id == "upload-excel" and upload_contents:
        _, content_string = upload_contents.split(",")
        decoded = base64.b64decode(content_string)
        try:
            df = pd.read_excel(io.BytesIO(decoded))
            required = {"x_index", "y_index", "sample_id"}
            missing = required - set(df.columns)
            if missing:
                upload_status = dbc.Alert(f"Missing required columns: {missing}", color="danger")
            else:
                state["sample_id_map"] = {
                    format_coord_key(int(row["x_index"]), int(row["y_index"])): "" if pd.isna(row["sample_id"]) else str(row["sample_id"]).strip()
                    for _, row in df.iterrows()
                }
                state["grid_rows"] = int(df["y_index"].max()) + 1
                state["grid_cols"] = int(df["x_index"].max()) + 1
                state["measured_set"] = set()
                state["cv_status"] = {}
                upload_status = dbc.Alert(f"Imported {len(df)} sample positions.", color="success")
                append_log("Imported sample sheet.")
        except Exception as exc:
            upload_status = dbc.Alert(f"Failed to read spreadsheet: {exc}", color="danger")
    elif isinstance(triggered_id, dict) and triggered_id.get("type") == "sample-card-button":
        state["selected_x"] = triggered_id["index_x"]
        state["selected_y"] = triggered_id["index_y"]
        append_log(f"Selected point ({state['selected_x']}, {state['selected_y']}).")
    elif triggered_id == "clear-log-btn" and clear_clicks:
        state["log_messages"] = ["Log cleared."]
    return upload_status, prepare_state_for_store()


@dash.callback(
    Output("grid-map", "children"),
    Input("global-state-store", "data"),
)
def render_grid_from_store(stored_state):
    update_state_from_store(stored_state)
    return create_grid()


@dash.callback(
    Output("selected-point-controls", "children"),
    Input("grid-map", "children"),
    Input("global-state-store", "data"),
    State("global-state-store", "data"),
)
def display_selected_point_controls(_, __, stored_state):
    update_state_from_store(stored_state)
    x, y = state["selected_x"], state["selected_y"]
    if x is None or y is None:
        return html.Div()
    coord_str = format_coord_key(x, y)
    sid = state["sample_id_map"].get(coord_str, "")
    safe_sid = sanitize_sample_id(sid)
    current_cv_file = os.path.join(get_save_path_current(), f"CV_{safe_sid}.csv") if safe_sid and get_save_path_current() else ""
    current_has_peak = False
    figure_data = {}
    if current_cv_file and os.path.exists(current_cv_file):
        try:
            result = process_cv_data(current_cv_file)
            current_has_peak = result.get("peak_detected", False)
            figure_data = plot_single_cv(current_cv_file, label=sid)
        except Exception as exc:
            print(f"Error processing CV data for {sid}: {exc}")
    disable_buttons = state["busy"] or state["auto_measuring"]
    return dbc.Card(dbc.CardBody([
        html.H4(f"Point ({string.ascii_uppercase[y]}{x + 1}) - {sid or 'Empty'}", className="card-title"),
        html.P(f"Current file path: {current_cv_file or 'N/A'}"),
        html.P(f"Peak detected: {'Yes' if current_has_peak else 'No'}"),
        dbc.InputGroup([
            dbc.InputGroupText("Sample ID"),
            dbc.Input(id="modify-sid-input", type="text", value=sid, debounce=True),
            dbc.Button("Update", id="btn-confirm-sid", color="primary", outline=True, disabled=disable_buttons),
        ], className="mb-3"),
        html.Div(id="modify-sid-status"),
        dbc.ButtonGroup([
            dbc.Button("Move to Point", id="btn-move-to-point", color="info", className="me-2", disabled=disable_buttons),
            dbc.Button("Run CV", id="btn-measure-cv", color="success", className="me-2", disabled=disable_buttons),
            dbc.Button("Run OCP", id="btn-measure-ocp", color="danger", disabled=disable_buttons),
        ], className="mb-3"),
        html.Div(id="selected-point-measure-status"),
        dcc.Graph(id="single-cv-plot", figure=figure_data),
    ]), className="my-3")


@dash.callback(
    Output("modify-sid-status", "children"),
    Output("global-state-store", "data", allow_duplicate=True),
    Input("btn-confirm-sid", "n_clicks"),
    State("modify-sid-input", "value"),
    State("global-state-store", "data"),
    prevent_initial_call=True,
)
def confirm_modify_sid(n_clicks, new_sid, stored_state):
    update_state_from_store(stored_state)
    if not n_clicks or state["selected_x"] is None or state["selected_y"] is None:
        return dash.no_update, dash.no_update
    x, y = state["selected_x"], state["selected_y"]
    coord_str = format_coord_key(x, y)
    cleaned_sid = (new_sid or "").strip()
    state["sample_id_map"][coord_str] = cleaned_sid
    append_log(f"Updated sample ID at {coord_str} to {cleaned_sid or '[empty]'}.")
    return dbc.Alert(f"Sample ID updated to {cleaned_sid or '[empty]'}", color="success"), prepare_state_for_store()


@dash.callback(
    Output("selected-point-measure-status", "children"),
    Output("single-cv-plot", "figure", allow_duplicate=True),
    Output("global-state-store", "data", allow_duplicate=True),
    Input("btn-move-to-point", "n_clicks"),
    Input("btn-measure-cv", "n_clicks"),
    Input("btn-measure-ocp", "n_clicks"),
    State("modify-sid-input", "value"),
    State("global-state-store", "data"),
    prevent_initial_call=True,
)
def point_actions(move_clicks, cv_clicks, ocp_clicks, sid_new, stored_state):
    update_state_from_store(stored_state)
    x, y = state["selected_x"], state["selected_y"]
    if x is None or y is None:
        return dash.no_update, dash.no_update, dash.no_update
    if not any([move_clicks, cv_clicks, ocp_clicks]):
        return dash.no_update, dash.no_update, dash.no_update
    if state["busy"] or state["auto_measuring"]:
        return dbc.Alert("System is busy with automatic measurement.", color="warning"), dash.no_update, dash.no_update

    coord_str = format_coord_key(x, y)
    sid = (sid_new or state["sample_id_map"].get(coord_str, "") or "").strip()
    status_msg = dash.no_update
    figure = dash.no_update
    triggered_id = ctx.triggered_id
    state["busy"] = True

    if triggered_id == "btn-move-to-point":
        px, py = index_to_platform_coords(x, y)
        success, msg = safe_run(printer_controller.safe_move_to, x=px, y=py, z=20, success_msg="Move completed", error_msg="Move failed")
        status_msg = dbc.Alert(msg, color="success" if success else "danger")
        append_log(f"Manual move to {coord_str}: {msg}", "INFO" if success else "ERROR")
    elif triggered_id == "btn-measure-cv":
        state["current_point"] = coord_str
        if not sid:
            state["busy"] = False
            state["current_point"] = None
            return dbc.Alert("Please set a sample ID before running CV.", color="warning"), dash.no_update, dash.no_update
        try:
            save_path = ensure_auto_save_path()
        except Exception as exc:
            save_path = None
            append_log(f"Failed to create automatic save folder: {exc}", "ERROR")
        if not save_path:
            status_msg = dbc.Alert("Save path is invalid.", color="danger")
            append_log("CV measurement failed because the save path is invalid.", "ERROR")
        else:
            try:
                result = run_cv_and_save_to_db(sid, x, y, save_path)
            except Exception as exc:
                result = None
                append_log(f"CV measurement raised an exception for {sid}: {exc}", "ERROR")
            if result:
                try:
                    result_data = process_cv_data(result)
                    state["cv_status"][coord_str] = "peak" if result_data.get("peak_detected") else "no_peak"
                    state["measured_set"].add(sid)
                    figure = plot_single_cv(result, label=sid)
                    status_msg = dbc.Alert(f"CV measurement completed for {sid}", color="success")
                    append_log(f"CV measurement completed for {sid}.")
                except Exception as exc:
                    status_msg = dbc.Alert(f"Failed to process CV data: {exc}", color="danger")
                    append_log(f"CV post-processing failed for {sid}: {exc}", "ERROR")
            else:
                state["cv_status"][coord_str] = "no_file"
                status_msg = dbc.Alert(f"CV measurement failed for {sid}", color="danger")
                append_log(f"CV measurement failed for {sid}.", "ERROR")
        state["current_point"] = None
    elif triggered_id == "btn-measure-ocp":
        state["current_point"] = coord_str
        if not sid:
            state["busy"] = False
            state["current_point"] = None
            return dbc.Alert("Please set a sample ID before running OCP.", color="warning"), dash.no_update, dash.no_update
        try:
            run_OCP()
            status_msg = dbc.Alert(f"OCP measurement completed for {sid}", color="success")
            append_log(f"OCP measurement completed for {sid}.")
        except Exception as exc:
            status_msg = dbc.Alert(f"OCP measurement failed for {sid}: {exc}", color="danger")
            append_log(f"OCP measurement failed for {sid}: {exc}", "ERROR")
        state["current_point"] = None

    state["busy"] = False
    return status_msg, figure, prepare_state_for_store()


@dash.callback(
    Output("interval-timer", "disabled"),
    Output("measure-log", "children", allow_duplicate=True),
    Output("global-state-store", "data", allow_duplicate=True),
    Input("btn-auto-measure", "n_clicks"),
    Input("btn-emergency-stop", "n_clicks"),
    Input("interval-timer", "n_intervals"),
    State("global-state-store", "data"),
    prevent_initial_call=True,
)
def auto_measure_control(start_clicks, stop_clicks, n_intervals, stored_state):
    update_state_from_store(stored_state)
    triggered_id = ctx.triggered_id
    if triggered_id == "btn-auto-measure" and start_clicks:
        measured_points = [(key, value) for key, value in state["sample_id_map"].items() if value]
        if not measured_points:
            append_log("No labelled sample positions are available for automatic measurement.")
            return True, render_log_messages(), prepare_state_for_store()
        state.update({"measure_index": 0, "emergency_stop": False, "current_point": None, "auto_measuring": True, "points_to_measure": measured_points, "measured_set": set(), "cv_status": {}})
        append_log(f"Automatic measurement started for {len(measured_points)} points.")
        return run_auto_measurement_step()
    if triggered_id == "btn-emergency-stop" and stop_clicks:
        state.update({"emergency_stop": True, "auto_measuring": False, "current_point": None, "points_to_measure": []})
        append_log("Emergency stop triggered.", "CRITICAL")
        return True, render_log_messages(), prepare_state_for_store()
    if triggered_id == "interval-timer" and not state.get("emergency_stop", False):
        return run_auto_measurement_step()
    return dash.no_update, render_log_messages(), dash.no_update


@dash.callback(
    Output("measure-log", "children", allow_duplicate=True),
    Output("global-state-store", "data", allow_duplicate=True),
    Input("btn-home", "n_clicks"),
    Input("btn-clean", "n_clicks"),
    State("global-state-store", "data"),
    prevent_initial_call=True,
)
def maintenance_actions(home_clicks, clean_clicks, stored_state):
    update_state_from_store(stored_state)
    triggered_id = ctx.triggered_id
    if state.get("auto_measuring", False):
        append_log("Maintenance action blocked during automatic measurement.", "WARNING")
        return [html.P(msg) for msg in state["log_messages"]], dash.no_update
    if triggered_id == "btn-home":
        success, msg = safe_run(move_to_initial_position, success_msg="Returned to home position", error_msg="Failed to home printer")
        append_log(msg, "INFO" if success else "ERROR")
    elif triggered_id == "btn-clean":
        try:
            save_path = ensure_auto_save_path()
            success, msg = visit_intermediate_points(save_folder=save_path)
            msg_text = " | ".join(msg) if isinstance(msg, list) else str(msg)
            append_log(msg_text, "INFO" if success else "ERROR")
        except Exception as exc:
            append_log(f"Cleaning workflow failed: {exc}", "ERROR")
    return [html.P(msg) for msg in state["log_messages"]], prepare_state_for_store()


@dash.callback(
    Output("download-data-zip", "data"),
    Output("measure-log", "children", allow_duplicate=True),
    Output("global-state-store", "data", allow_duplicate=True),
    Input("btn-export-all", "n_clicks"),
    State("global-state-store", "data"),
    prevent_initial_call=True,
)
def export_data(n_clicks, stored_state):
    update_state_from_store(stored_state)
    if not n_clicks:
        return dash.no_update, dash.no_update, dash.no_update
    save_path = get_save_path_current()
    if not save_path or not os.path.exists(save_path):
        append_log("Export skipped because no experiment data has been created yet.", "WARNING")
        return dash.no_update, [html.P(msg) for msg in state["log_messages"]], dash.no_update
    has_exportable_files = any(files for _, _, files in os.walk(save_path))
    if not has_exportable_files:
        append_log("Export skipped because the save folder does not contain any files yet.", "WARNING")
        return dash.no_update, [html.P(msg) for msg in state["log_messages"]], dash.no_update
    try:
        zip_filename = f"experiment_data_{datetime.now().strftime('%Y%m%d%H%M%S')}.zip"
        zip_path = os.path.join(save_path, zip_filename)
        with zipfile.ZipFile(zip_path, "w") as zf:
            for root, _, files in os.walk(save_path):
                for file in files:
                    if file != zip_filename:
                        abs_path = os.path.join(root, file)
                        zf.write(abs_path, arcname=os.path.relpath(abs_path, save_path))
        with open(zip_path, "rb") as handle:
            zip_data = dcc.send_bytes(handle.read(), "experiment_data.zip")
        os.remove(zip_path)
        append_log("Data export completed.")
        return zip_data, [html.P(msg) for msg in state["log_messages"]], prepare_state_for_store()
    except Exception as exc:
        append_log(f"Export failed: {exc}", "ERROR")
        return dash.no_update, [html.P(msg) for msg in state["log_messages"]], prepare_state_for_store()
