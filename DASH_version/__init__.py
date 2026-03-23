import dash
import dash_bootstrap_components as dbc
from dash import dcc, html
from dash.dependencies import Input, Output

from DASH_version.pages import Data_Visualization, cv_analysis, measurement_control


app = dash.Dash(
    __name__,
    suppress_callback_exceptions=True,
    external_stylesheets=[dbc.themes.FLATLY],
)
server = app.server

app.layout = html.Div(
    [
        dcc.Location(id="url", refresh=False),
        dbc.NavbarSimple(
            children=[
                dbc.NavItem(
                    dbc.NavLink("Measurement Control", href="/measurement-control")
                ),
                dbc.NavItem(
                    dbc.NavLink("Data Visualization", href="/data-visualization")
                ),
                dbc.NavItem(dbc.NavLink("CV Analysis", href="/cv-analysis")),
            ],
            brand="DASH Electrochemistry Platform",
            brand_href="/",
            color="primary",
            dark=True,
            className="mb-4",
        ),
        html.Div(id="page-content", className="container-fluid"),
    ]
)


@app.callback(Output("page-content", "children"), Input("url", "pathname"))
def display_page(pathname):
    if pathname == "/measurement-control":
        return measurement_control.layout
    if pathname == "/data-visualization":
        return Data_Visualization.layout
    if pathname == "/cv-analysis":
        return cv_analysis.layout
    if pathname == "/":
        return html.Div(
            [
                html.Div(
                    [
                        html.H1(
                            "Reviewer Supplemental Code Package",
                            className="display-6",
                        ),
                        html.P(
                            "This package contains the core Dash interface, "
                            "measurement control logic, and CV analysis utilities "
                            "used in the manuscript.",
                            className="lead",
                        ),
                        html.Hr(className="my-2"),
                        dbc.Button(
                            "Open Measurement Control",
                            color="primary",
                            href="/measurement-control",
                            className="me-2",
                        ),
                        dbc.Button(
                            "Open Data Visualization",
                            color="secondary",
                            href="/data-visualization",
                            className="me-2",
                        ),
                        dbc.Button(
                            "Open CV Analysis",
                            color="info",
                            href="/cv-analysis",
                        ),
                    ],
                    className="p-4 bg-light rounded-3",
                )
            ],
            className="text-center mt-5",
        )
    return html.Div(
        [
            html.H1("404 - Page not found"),
            html.P(f"The path '{pathname}' does not exist."),
            dcc.Link("Return to home", href="/"),
        ],
        className="text-center mt-5",
    )

