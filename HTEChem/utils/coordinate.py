def index_to_platform_coords(
    x_index,
    y_index,
    base_x=18,
    base_y=128,
    step_x=9.1,
    step_y=8.8,
):
    """
    Convert logical grid indices into physical platform coordinates.

    Parameters:
        x_index (int): Zero-based column index in the sample grid.
        y_index (int): Zero-based row index in the sample grid.
        base_x (float): Physical X coordinate of position A1.
        base_y (float): Physical Y coordinate of position A1.
        step_x (float): Horizontal spacing between neighboring columns.
        step_y (float): Vertical spacing between neighboring rows.

    Returns:
        tuple[float, float]: Physical platform coordinates (x, y).
    """
    return base_x + x_index * step_x, base_y - y_index * step_y
