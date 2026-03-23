def index_to_platform_coords(x_index, y_index, base_x=18, base_y=128, step_x=9.1, step_y=8.8):
    """
    灏嗙偣闃典腑鐨勯€昏緫鍧愭爣 (x_index, y_index) 杞崲涓哄钩鍙扮墿鐞嗗潗鏍?(x, y)銆?

    鍙傛暟:
        x_index (int): 鐐归樀鐨勫垪鍙凤紙浠?寮€濮嬶級
        y_index (int): 鐐归樀鐨勮鍙凤紙浠?寮€濮嬶級
        base_x (float): A1 鐐圭殑瀹為檯 X 鍧愭爣
        base_y (float): A1 鐐圭殑瀹為檯 Y 鍧愭爣
        step_x (float): 鍒楅棿璺?
        step_y (float): 琛岄棿璺?

    杩斿洖:
        (float, float): 骞冲彴鐗╃悊鍧愭爣 (x, y)
    """
    return base_x + x_index * step_x, base_y - y_index * step_y
