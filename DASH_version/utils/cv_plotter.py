import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy.signal import savgol_filter


def read_cv_data(csv_path):
    df = pd.read_csv(csv_path, encoding="latin1")
    potential = df.get("x", None)
    current = df.get("y", None)
    if potential is None or current is None:
        raise ValueError(f"CSV file '{os.path.basename(csv_path)}' is missing 'x' or 'y' columns.")

    potential = pd.to_numeric(potential, errors="coerce").dropna()
    current = pd.to_numeric(current, errors="coerce").dropna()

    x_unit = "V"
    y_unit = "A"
    if "x_unit" in df.columns:
        first_x = df["x_unit"].dropna()
        if not first_x.empty:
            x_unit = str(first_x.iloc[0])
    if "y_unit" in df.columns:
        first_y = df["y_unit"].dropna()
        if not first_y.empty:
            y_unit = str(first_y.iloc[0])

    min_len = min(len(potential), len(current))
    return potential.iloc[:min_len], current.iloc[:min_len], x_unit, y_unit


def plot_single_cv(csv_path, label=None, smooth=False, show_corrected=False, mark_peaks=False, return_fig=True):
    potential, current, x_unit, y_unit = read_cv_data(csv_path)
    fig = go.Figure()
    display_label = label or os.path.basename(csv_path).replace('.csv', '')

    if smooth:
        window_length = min(11, len(potential) - 1 if len(potential) % 2 == 0 else len(potential))
        if window_length < 3:
            window_length = 3
        polyorder = min(3, window_length - 1)

        x_smooth = savgol_filter(potential, window_length, polyorder)
        y_smooth = savgol_filter(current, window_length, polyorder)

        fig.add_trace(go.Scatter(x=potential, y=current, mode='lines', name=f"{display_label} (raw)", line=dict(color='blue', width=1), opacity=0.6))
        fig.add_trace(go.Scatter(x=x_smooth, y=y_smooth, mode='lines', name=f"{display_label} (smoothed)", line=dict(color='red', width=2)))

        if mark_peaks:
            ox_idx = int(np.argmax(y_smooth))
            red_idx = int(np.argmin(y_smooth))
            fig.add_trace(go.Scatter(x=[x_smooth[ox_idx]], y=[y_smooth[ox_idx]], mode='markers', name='Oxidation peak', marker=dict(color='red', size=10, symbol='circle')))
            fig.add_trace(go.Scatter(x=[x_smooth[red_idx]], y=[y_smooth[red_idx]], mode='markers', name='Reduction peak', marker=dict(color='blue', size=10, symbol='circle')))
    else:
        fig.add_trace(go.Scatter(x=potential, y=current, mode='lines', name=display_label, line=dict(color='blue', width=2)))
        if mark_peaks:
            ox_idx = int(np.argmax(current))
            red_idx = int(np.argmin(current))
            fig.add_trace(go.Scatter(x=[potential.iloc[ox_idx]], y=[current.iloc[ox_idx]], mode='markers', name='Oxidation peak', marker=dict(color='red', size=10, symbol='circle')))
            fig.add_trace(go.Scatter(x=[potential.iloc[red_idx]], y=[current.iloc[red_idx]], mode='markers', name='Reduction peak', marker=dict(color='blue', size=10, symbol='circle')))

    fig.update_layout(
        title=f"CV Curve: {display_label}",
        xaxis_title=f"Potential ({x_unit})",
        yaxis_title=f"Current ({y_unit})",
        hovermode="x unified",
        template="plotly_white",
        legend=dict(x=1.02, y=1, xanchor='left', yanchor='top'),
        margin=dict(l=40, r=40, t=40, b=40),
    )
    return fig


def plot_multi_cv(csv_paths, smooth=False, show_corrected=False):
    fig = go.Figure()
    x_unit, y_unit = 'V', 'A'

    for i, path in enumerate(csv_paths):
        try:
            potential, current, current_x_unit, current_y_unit = read_cv_data(path)
            if i == 0:
                x_unit, y_unit = current_x_unit, current_y_unit
            display_label = os.path.basename(path).replace('.csv', '')

            if smooth:
                window_length = min(11, len(potential) - 1 if len(potential) % 2 == 0 else len(potential))
                if window_length < 3:
                    window_length = 3
                polyorder = min(3, window_length - 1)
                x_smooth = savgol_filter(potential, window_length, polyorder)
                y_smooth = savgol_filter(current, window_length, polyorder)
                fig.add_trace(go.Scatter(x=potential, y=current, mode='lines', name=f"{display_label} (raw)", line=dict(width=1), opacity=0.6, legendgroup=display_label, showlegend=False))
                fig.add_trace(go.Scatter(x=x_smooth, y=y_smooth, mode='lines', name=f"{display_label} (smoothed)", line=dict(width=2), legendgroup=display_label))
            else:
                fig.add_trace(go.Scatter(x=potential, y=current, mode='lines', name=display_label, line=dict(width=2)))
        except Exception as exc:
            print(f"Skipping file '{os.path.basename(path)}': {exc}")
            continue

    fig.update_layout(
        title='Multiple CV Curves',
        xaxis_title=f"Potential ({x_unit})",
        yaxis_title=f"Current ({y_unit})",
        hovermode='x unified',
        template='plotly_white',
        legend=dict(x=1.02, y=1, xanchor='left', yanchor='top'),
        margin=dict(l=40, r=40, t=40, b=40),
    )
    return fig
