
###分配任務的函式，將區域切割成多個子區域，並分配給不同的無人機
import config
from path import get_scan_start
from coordinate import distance
from area import Area
from itertools import permutations
from partition import split_by_weight

def find_nearest_start(position, area):

    nearest = None
    min_distance = float("inf")

    for corner in area.corners:

        start = get_scan_start(area, corner, config.SCAN_SPACING)

        d = distance(position, start)

        if d < min_distance:

            nearest = corner
            min_distance = d

    return nearest, min_distance

def calculate_weights(followers):

    # 目前所有跟隨機使用相同權重
    return [1] * len(followers)

#使用窮舉法計算最佳分配方案
def allocate_tasks(area, followers):

    if not followers:
        return {}

    # 將無人機 ID 與權重配對
    weights = dict(zip(followers, calculate_weights(followers)))

    best_tasks = {}
    best_cost = float("inf")

    # 嘗試所有無人機排列組合
    for order in permutations(followers):

        #根據無人機排列順序切割區域
        areas = split_by_weight(area, [weights[i] for i in order])

        tasks = {}
        cost = 0

        for uav_id, sub_area in zip(order, areas):

            corner, d = find_nearest_start(followers[uav_id], sub_area)

            tasks[uav_id] = {
                "area": sub_area,
                "start": corner,
                "distance": d
            }

            # 紀錄此組合的最大進場距離
            cost = max(cost, d)

        # 保留最大進場距離最小的組合
        if cost < best_cost:
            best_cost = cost
            best_tasks = tasks

    return best_tasks




if __name__ == "__main__":

    from area import Area

    area = Area((0, 100), (100, 0))

    followers = {
        2: (90, 80),
        3: (10, 20)
    }

    tasks = allocate_tasks(area, followers)

    for uav_id, task in tasks.items():

        print(f"UAV {uav_id}")
        print("左上角:", task["area"].top_left)
        print("右下角:", task["area"].bottom_right)
        print("掃描起點:", task["start"])
        print(f"進場距離: {task['distance']:.2f} m")
        print()