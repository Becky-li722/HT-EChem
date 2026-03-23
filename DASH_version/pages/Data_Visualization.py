import os

import dash
import dash_bootstrap_components as dbc
import pandas as pd
from dash import Input, Output, State, ctx, dash_table, dcc, html
from sqlalchemy import (
    Boolean,
    Column,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    and_,
    create_engine,
    select,
    text,
)
from sqlalchemy.exc import SQLAlchemyError

from DASH_version.config import get_database_url
from DASH_version.utils.cv_plotter import plot_single_cv


metadata = MetaData()
sample_measurement = Table(
    "sample_measurement",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("x_index", Integer),
    Column("y_index", Integer),
    Column("sample_id", String(100)),
    Column("cv_file_path", Text),
    Column("has_peak", Boolean),
)


def get_engine():
    return create_engine(get_database_url())


def load_all_records():
    try:
        engine = get_engine()
        query = """
        SELECT id, sample_id, x_index, y_index, cv_file_path, has_peak
        FROM sample_measurement
        ORDER BY id DESC
        """
        df = pd.read_sql(query, engine)
        df["has_cv"] = df["cv_file_path"].apply(lambda path: os.path.exists(path) if path else False)
        return df
    except Exception as exc:
        print(f"Error loading records: {exc}")
        return pd.DataFrame()


def delete_db_records(record_ids):
    if not record_ids:
        return

    engine = get_engine()
    try:
        with engine.connect() as conn:
            stmt = text("DELETE FROM sample_measurement WHERE id IN :record_ids")
            conn.execute(stmt, {"record_ids": tuple(int(i) for i in record_ids)})
            conn.commit()
    except SQLAlchemyError as exc:
        print(f"Error deleting records: {exc}")


def insert_db_record(sample_id, x_index, y_index, file_path, has_peak):
    engine = get_engine()
    with engine.connect() as conn:
        stmt = select(sample_measurement.c.id).where(
            and_(
                sample_measurement.c.sample_id == sample_id,
                sample_measurement.c.x_index == int(x_index),
                sample_measurement.c.y_index == int(y_index),
                sample_measurement.c.cv_file_path == file_path,
            )
        )
        if conn.execute(stmt).fetchone():
            return

        conn.execute(
            sample_measurement.insert().values(
                sample_id=sample_id,
                x_index=int(x_index),
                y_index=int(y_index),
                cv_file_path=file_path,
                has_peak=has_peak,
            )
        )
        conn.commit()


layout = html.Div(
    [
        html.H2("Measured Data Overview", className="my-3"),
        dcc.Store(id="stored-data"),
        dbc.Button("Refresh Data", id="refresh-button", className="mb-3"),
        html.Div(id="data-table-container"),
        html.Br(),
        html.Div(id="cv-plot-container"),
        html.H3("Add Record", className="my-3"),
        dbc.InputGroup(
            [dbc.InputGroupText("Sample ID"), dcc.Input(id="new-sid", type="text", placeholder="Sample ID")],
            className="mb-2",
        ),
        dbc.InputGroup(
            [dbc.InputGroupText("X Index"), dcc.Input(id="new-x", type="number", placeholder="X Index")],
            className="mb-2",
        ),
        dbc.InputGroup(
            [dbc.InputGroupText("Y Index"), dcc.Input(id="new-y", type="number", placeholder="Y Index")],
            className="mb-2",
        ),
        dbc.InputGroup(
            [dbc.InputGroupText("CV File Path"), dcc.Input(id="new-path", type="text", placeholder="CV file path")],
            className="mb-2",
        ),
        dbc.Checklist(
            options=[{"label": "Has Peak", "value": True}],
            id="new-peak",
            value=[],
            inline=True,
            className="mb-3",
        ),
        dbc.Button("Add Record", id="add-record-btn", color="success", className="mb-3"),
        html.Div(id="add-result", className="mb-3"),
        html.Br(),
        dbc.Button("Delete Selected", id="delete-selected", color="danger", className="mb-3"),
        html.Div(id="delete-status", className="mb-3"),
    ]
)


@dash.callback(
    Output("stored-data", "data"),
    Input("refresh-button", "n_clicks"),
    Input("add-record-btn", "n_clicks"),
    Input("delete-selected", "n_clicks"),
    prevent_initial_call=False,
)
def refresh_data(refresh_n, add_n, delete_n):
    if ctx.triggered_id is None:
        return load_all_records().to_dict("records")
    if ctx.triggered_id == "refresh-button" and refresh_n:
        return load_all_records().to_dict("records")
    if ctx.triggered_id == "add-record-btn" and add_n:
        return load_all_records().to_dict("records")
    if ctx.triggered_id == "delete-selected" and delete_n:
        return load_all_records().to_dict("records")
    return dash.no_update


@dash.callback(Output("data-table-container", "children"), Input("stored-data", "data"))
def update_table(data):
    if not data:
        return html.Div("No data available", className="alert alert-info")

    df = pd.DataFrame(data)
    return dash_table.DataTable(
        id="data-table",
        data=df.to_dict("records"),
        columns=[{"name": column, "id": column} for column in df.columns],
        row_selectable="multi",
        selected_rows=[],
        style_table={"overflowX": "auto"},
        page_size=10,
        page_action="native",
        sort_action="native",
        filter_action="native",
        export_format="csv",
        style_cell={"textAlign": "left", "padding": "5px"},
        style_header={"backgroundColor": "rgb(230, 230, 230)", "fontWeight": "bold"},
    )


@dash.callback(
    Output("cv-plot-container", "children"),
    Input("data-table", "derived_virtual_data"),
    Input("data-table", "derived_virtual_selected_rows"),
)
def show_cv_plot(rows, selected_rows_indices):
    if not rows or not selected_rows_indices:
        return html.Div("Select one record to preview its CV curve.", className="alert alert-info")
    if len(selected_rows_indices) > 1:
        return html.Div("Please select only one record.", className="alert alert-warning")

    selected_row_data = rows[selected_rows_indices[0]]
    path = selected_row_data.get("cv_file_path")
    sample_id = selected_row_data.get("sample_id", "Unknown Sample")

    if path and os.path.exists(path):
        try:
            fig = plot_single_cv(path, label=sample_id)
            return dcc.Graph(figure=fig)
        except Exception as exc:
            return html.Div(f"Plotting failed: {exc}", className="alert alert-danger")
    return html.Div("CV file does not exist or the path is invalid.", className="alert alert-warning")


@dash.callback(
    Output("add-result", "children"),
    Input("add-record-btn", "n_clicks"),
    State("new-sid", "value"),
    State("new-x", "value"),
    State("new-y", "value"),
    State("new-path", "value"),
    State("new-peak", "value"),
    prevent_initial_call=True,
)
def add_record(n, sid, x, y, path, peak_value):
    if n is None or n == 0:
        return dash.no_update
    if not (sid and x is not None and y is not None and path):
        return html.Div("Missing required fields.", className="alert alert-warning")

    has_peak = bool(peak_value and True in peak_value)
    try:
        insert_db_record(sid, x, y, path, has_peak)
        return html.Div("Record added successfully.", className="alert alert-success")
    except Exception as exc:
        return html.Div(f"Failed to add record: {exc}", className="alert alert-danger")


@dash.callback(
    Output("delete-status", "children"),
    Input("delete-selected", "n_clicks"),
    State("data-table", "derived_virtual_data"),
    State("data-table", "derived_virtual_selected_rows"),
    prevent_initial_call=True,
)
def delete_selected(n, all_data, selected_rows_indices):
    if n is None or n == 0:
        return dash.no_update
    if not selected_rows_indices:
        return html.Div("Select at least one record to delete.", className="alert alert-warning")

    selected_ids = [all_data[i]["id"] for i in selected_rows_indices]
    try:
        delete_db_records(selected_ids)
        return html.Div(f"Deleted {len(selected_ids)} record(s).", className="alert alert-success")
    except Exception as exc:
        return html.Div(f"Failed to delete records: {exc}", className="alert alert-danger")
