
##分割區域的函式，依照權重將區域切割成多個子區域
from area import Area
from math import isfinite


def split_by_weight(area, weights):

    # 權重必須為有限正數
    if not weights or any(not isfinite(w) or w <= 0 for w in weights):
        raise ValueError("請提供至少一個權重，且每個權重都必須是有限正數")

    total = sum(weights)

    if not isfinite(total):
        raise ValueError("權重總和過大")

    left, top = area.top_left
    right, bottom = area.bottom_right

    start = left
    cumulative = 0  # 累積權重
    areas = []

    # 根據累積權重計算切割位置
    for weight in weights[:-1]:

        cumulative += weight
        end = left + area.width * (cumulative / total)

        areas.append(Area((start, top), (end, bottom)))#建立area子區域，存進list

        start = end

    # 最後一區使用原始右邊界，避免浮點誤差
    areas.append(Area((start, top), (right, bottom)))

    return areas

if __name__ == "__main__":

    area = Area((0, 100), (100, 0))

    weights = [10, 1]

    areas = split_by_weight(area, weights)

    for i, sub_area in enumerate(areas):

        print(f"區域 {i+1}")
        print("左上角:", sub_area.top_left)
        print("右下角:", sub_area.bottom_right)
        print("中心點:", sub_area.center)
        print("寬度:", sub_area.width)
        print("長度:", sub_area.height)
        print()