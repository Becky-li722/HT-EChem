import base64
import os
import tempfile

import dash
import dash_bootstrap_components as dbc
from dash import Input, Output, State, dcc, html

from DASH_version.utils.cv_plotter import plot_multi_cv, plot_single_cv

temp_dir = tempfile.mkdtemp()

layout = dbc.Container([
    html.H2("CV Curve Analysis", className="my-3"),
    dbc.Card(dbc.CardBody([
        dcc.Upload(
            id="upload-data",
            children=html.Div(["Drag and drop files or ", html.A("select CSV files")]),
            style={
                "width": "100%",
                "height": "60px",
                "lineHeight": "60px",
                "borderWidth": "1px",
                "borderStyle": "dashed",
                "borderRadius": "5px",
                "textAlign": "center",
                "backgroundColor": "#f8f9fa",
                "cursor": "pointer",
            },
            multiple=True,
        ),
        html.Div(id="file-list-container", className="mt-3 alert alert-info"),
    ])),
    html.Hr(className="my-4"),
    dbc.Row([
        dbc.Col([
            dbc.Checklist(
                id="plot-options",
                options=[
                    {"label": "Smooth curve", "value": "smooth"},
                    {"label": "Use corrected potential", "value": "corrected"},
                    {"label": "Mark oxidation/reduction peaks", "value": "peaks"},
                ],
                value=["smooth"],
                inline=False,
            ),
        ], width=4),
        dbc.Col([
            dbc.Button("Plot raw CVs", id="plot-raw-btn", color="secondary", className="me-2"),
            dbc.Button("Plot selected CVs", id="plot-selected-btn", color="primary"),
        ], width=8, className="d-flex justify-content-end align-items-center"),
    ], className="mb-4"),
    dcc.Graph(id="cv-plot", style={"height": "600px"}),
    dcc.Store(id="uploaded-files-store", data=[]),
])


@dash.callback(
    Output("file-list-container", "children"),
    Output("uploaded-files-store", "data"),
    Input("upload-data", "contents"),
    State("upload-data", "filename"),
)
def save_uploaded_files(contents, filenames):
    if contents and filenames:
        current_uploaded_files = []
        for content, name in zip(contents, filenames):
            _, content_string = content.split(",")
            decoded = base64.b64decode(content_string)
            path = os.path.join(temp_dir, name)
            with open(path, "wb") as handle:
                handle.write(decoded)
            current_uploaded_files.append(name)

        file_checklist = dcc.Checklist(
            id="selected-files",
            options=[{"label": filename, "value": filename} for filename in current_uploaded_files],
            value=current_uploaded_files,
            inline=False,
            className="mt-2",
        )
        return file_checklist, current_uploaded_files

    return html.Div("Please upload at least one CV CSV file.", className="alert alert-info"), []


@dash.callback(
    Output("cv-plot", "figure"),
    Input("plot-raw-btn", "n_clicks"),
    Input("plot-selected-btn", "n_clicks"),
    State("selected-files", "value"),
    State("plot-options", "value"),
    State("uploaded-files-store", "data"),
    prevent_initial_call=True,
)
def plot_cv(n1, n2, selected_filenames, options, all_uploaded_files):
    trigger = dash.callback_context.triggered_id
    if not selected_filenames:
        return {}

    paths_to_plot = [os.path.join(temp_dir, filename) for filename in selected_filenames if filename in all_uploaded_files]
    if not paths_to_plot:
        return {}

    if trigger == "plot-raw-btn":
        fig = plot_multi_cv(paths_to_plot, smooth=False, show_corrected=False)
    else:
        smooth = "smooth" in options
        corrected = "corrected" in options
        mark_peaks = "peaks" in options
        if len(paths_to_plot) == 1:
            fig = plot_single_cv(paths_to_plot[0], smooth=smooth, show_corrected=corrected, mark_peaks=mark_peaks, return_fig=True)
        else:
            fig = plot_multi_cv(paths_to_plot, smooth=smooth, show_corrected=corrected)

    return fig.to_dict() if hasattr(fig, "to_dict") else fig
