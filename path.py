from math import ceil, isfinite

#ceil() 代表無條件進位。
def get_scan_positions(start, end, spacing):#決定掃描的間距 (spacing) 與掃描的範圍 (start, end)，回傳掃描線位置的列表

    if not all(isfinite(v) for v in (start, end, spacing)):
        raise ValueError("座標與間距必須是有限數值")

    if spacing <= 0 or end <= start:
        raise ValueError("間距與區域長度必須大於零")

    length = end - start

    # 計算掃描線數量
    count = ceil(length / spacing)

    # 重新平均分配間距
    step = length / count

    # 每條掃描線位於各自區塊的中心
    return [start + (i + 0.5) * step for i in range(count)]


def generate_scan_lines(area, start, spacing):

    if start not in area.corners:
        raise ValueError("起點必須是區域的四個角落之一")

    left, top = area.top_left
    right, bottom = area.bottom_right

    x, y = start
    lines = []

    # 垂直掃描
    if area.height >= area.width:

        positions = get_scan_positions(left, right, spacing)

        # 從右側開始則反轉順序
        if x == right:
            positions.reverse()

        end_y = bottom if y == top else top

        for px in positions:

            lines.append(((px, y), (px, end_y)))

            # 交換起終點，使下一條反向掃描
            y, end_y = end_y, y

    # 水平掃描
    else:

        positions = get_scan_positions(bottom, top, spacing)

        # 從上方開始則反轉順序
        if y == top:
            positions.reverse()

        end_x = right if x == left else left

        for py in positions:

            lines.append(((x, py), (end_x, py)))

            x, end_x = end_x, x

    return lines



def get_scan_start(area, corner, spacing):

    if corner not in area.corners:
        raise ValueError("無效的起始角落")

    left, top = area.top_left
    right, bottom = area.bottom_right

    x, y = corner

    if area.height >= area.width:

        positions = get_scan_positions(left, right, spacing)

        x = positions[0] if x == left else positions[-1]

    else:

        positions = get_scan_positions(bottom, top, spacing)

        y = positions[0] if y == bottom else positions[-1]

    return (x, y)


if __name__ == "__main__":

    from area import Area

    area = Area((0, 100), (50, 0))

    start = (0, 0)

    lines = generate_scan_lines(area, start, 10)

    print("掃描線數量:", len(lines))

    for i, line in enumerate(lines):

        print(f"掃描線 {i+1}: {line[0]} -> {line[1]}")