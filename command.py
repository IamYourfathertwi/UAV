
import status
import config
import time
from pymavlink import mavutil
from coordinate import gps_to_local, distance
from math import isfinite
from coordinate import local_to_gps
from area import Area
from path import generate_scan_lines

move_target = None  # 目前移動目標 GPS
assigned_task = None  # 儲存 Leader 分配的搜索任務

def input_command(command_queue): #讀取使用者 輸入的指令 檢查格式後放入佇列

    while True:

        try:
            line = input().strip()

            # 啟動完整搜索任務
            if line.upper() == "CENTER":
                command_queue.put((config.LEADER_ID, "CENTER", None))
                continue

            # 拆分 UAV ID、指令及額外參數
            uav_id, action, *args = line.split()

            uav_id = int(uav_id)

            # Leader 自動前往搜索區域中心
            if action == "CENTER":

                if uav_id != config.LEADER_ID or args:
                    raise ValueError

                command_queue.put((uav_id, action, None))

                continue


            # 水平移動指令
            if action == "MOVE":

                if uav_id != 3 or len(args) != 2:
                    raise ValueError

                east, north = map(float, args)

                if not all(map(isfinite, (east, north))):
                    raise ValueError

                command_queue.put((uav_id, action, (east, north)))

                continue

            # 檢查指令是否有效
            if action not in ("START_SEARCH", "STOP_SEARCH",
                              "GUIDED", "ARM", "TAKEOFF", "LAND"):
                print("無效指令")
                continue

            altitude = None

            # 起飛指令可以額外指定高度
            if action == "TAKEOFF":

                if len(args) > 1:
                    raise ValueError

                # 未指定高度時預設為 5 公尺
                altitude = float(args[0]) if args else 5.0

                # 目前 SITL 實驗高度限制
                if not 1 <= altitude <= 10:
                    print("高度請輸入 1～10 公尺")
                    continue

            # 其他指令不接受額外參數
            elif args:
                raise ValueError

            # 將指令及高度放入佇列
            command_queue.put((uav_id, action, altitude))

        except ValueError:
            print("格式：UAV_ID ACTION [ALTITUDE] 或 3 MOVE EAST NORTH")

        except EOFError:
            return

def check_flight_controller():#檢查飛控連線和無人機id 是否正確 並取得飛空狀態

    fc = status.master

    # 確認模擬環境及飛控連線
    if not config.SIMULATION or fc is None:
        return None, None

    # 確認飛控 ID 正確
    if fc.target_system != config.UAV_ID:
        return None, None

    current = status.get_status()

    # 確認飛控在線
    if not current["fc_online"]:
        return None, None

    return fc, current


def set_guided():#將飛控切成guided 並確認是否切換成工
    fc, _ = check_flight_controller()

    if fc is None:
        return False
    
    fc.set_mode("GUIDED")

    sent = time.monotonic()

    #等待飛控透過新心跳確認模式
    while time.monotonic() - sent < 1.5:
        with status.lock:

            if (status.last_heartbeat is not None
                    and status.last_heartbeat > sent
                    and fc.flightmode == "GUIDED"):
                return True

        time.sleep(0.05)

    # 超時仍未確認
    return False

def arm_vehicle():# 檢查無人機狀態，執行馬達解鎖並確認是否成功

    # 取得已建立的飛控連線
    fc = status.master

    # 僅允許 SITL 模擬環境
    if not config.SIMULATION or fc is None:
        return False

    # 確認使用本機模擬通訊介面
    if config.MAVLINK_CONNECTION != f"udpin:127.0.0.1:{14550 + config.UAV_ID}":
        return False

    # 確認飛控身分
    if fc.target_system != config.UAV_ID:
        return False

    current = status.get_status()

    # 確認飛控在線
    if not current["fc_online"]:
        return False

    # 確認處於 GUIDED 模式
    if current["flight_mode"] != "GUIDED":
        print("請先切換 GUIDED 模式")
        return False

    # 確認目前處於上鎖狀態
    if current["armed"] is not False:
        return False

    # 發送解鎖指令
    sent = time.monotonic()
    fc.arducopter_arm()

    # 等待新心跳確認解鎖狀態
    while time.monotonic() - sent < 1.5:

        with status.lock:

            if (status.last_heartbeat is not None
                    and status.last_heartbeat > sent
                    and status.data["armed"] is True):

                print("模擬飛控解鎖成功")
                return True

        time.sleep(0.05)

    print("解鎖尚未確認")
    return False
    
def sitl_flight(action, altitude):# 控制模擬無人機起飛至指定高度或降落

    fc = status.master

    # 目前允許 UAV 1、2、3 進行 SITL 測試
    if not config.SIMULATION or config.UAV_ID not in (1, 2, 3):
        return False

    if config.MAVLINK_CONNECTION != f"udpin:127.0.0.1:{14550 + config.UAV_ID}":
        return False

    if fc is None or fc.target_system != config.UAV_ID:
        return False

    current = status.get_status()

    # 確認飛控在線且已解鎖
    if not current["fc_online"] or current["armed"] is not True:
        return False

    # ---------- 模擬起飛 ----------
    if action == "TAKEOFF":
     # 確認收到有效的模擬高度
        if type(altitude) not in (int, float) or not 1 <= altitude <= 10:
            return False

        # 確認處於 GUIDED 模式
        if current["flight_mode"] != "GUIDED":
            return False

        # 確認高度資料有效且接近地面
        if current["alt"] is None or abs(current["alt"]) > 0.5:
            return False

        # 發送起飛指令，目標高度 5 公尺
        fc.mav.command_long_send(
            fc.target_system,
            fc.target_component,
            mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
            0,
            0, 0, 0, 0, 0, 0,
            altitude
        )

        with status.lock:
            status.target_alt = altitude
            status.stable_since = None

    # ---------- 模擬降落 ----------
    elif action == "LAND":

        fc.set_mode("LAND")

    else:
        return False

    print(f"{action} 已送出，請確認飛控狀態")
    return True

def execute_command(command):# 根據收到的指令，呼叫對應函式或切換任務狀態

    action = command["action"]#取得指令內容
    current_status = status.task_state#取得目前狀態

    # 接收搜索任務
    if action == "ASSIGN_TASK":
        return save_task(command)

    if action == "MOVE":
        global move_target

        offset = command.get("offset")
        # 檢查位移座標
        if not isinstance(offset, (list, tuple)) or len(offset) != 2:
            return False

        if not all(type(v) in (int, float) and isfinite(v) for v in offset):
            return False

        gps = status.get_gps()

        if gps is None:
            return False

        # 以目前位置計算目標 GPS
        target = local_to_gps(gps, offset)

        if not move_to_gps(target):
            return False

        move_target = target

        return True


    if action == "GUIDED":
        return set_guided()

    if action == "ARM":
        return arm_vehicle()
        # 執行模擬起降
    if action in ("TAKEOFF", "LAND"):

        # 取得 Leader 指定的高度
        altitude = command.get("target_alt", 5.0)

        return sitl_flight(action, altitude)
    
    # 開始原本的搜尋任務或接手補搜任務
    if current_status == "IDLE" and action in ("START_SEARCH", "RESUME_SEARCH"):

        # 限制 Follower 在 SITL 執行
        if not config.SIMULATION or config.UAV_ID not in (2, 3):
            return False

        s = status.get_status()

        # 確認飛控在線、已解鎖且穩定懸停
        if not (s["fc_online"] and s["armed"]
                and s["flight_mode"] == "GUIDED"
                and s["flight_state"] == "HOVERING"):

            print("飛控未就緒或尚未穩定懸停")
            return False

        # 接收新的補搜任務
        if action == "RESUME_SEARCH":

            if not save_resume_task(command):
                print("補搜任務接收失敗")
                return False

        # 確認已取得搜尋航點
        if not assigned_task or not assigned_task.get("waypoints"):
            print("尚未取得有效搜尋路徑")
            return False

        status.task_state = "SEARCHING"

        print("開始搜尋")
        return True

    elif current_status == "SEARCHING":

        if action == "STOP_SEARCH":
            status.task_state = "IDLE"
            print("停止搜尋")
            return True

    return False

def save_task(cmd):# 檢查領頭機分配的任務，產生弓字形搜尋路徑並儲存

    global assigned_task

    try:
        lat, lon = cmd["origin"]

        # 重建搜索區域
        area = Area(
            tuple(cmd["top_left"]),
            tuple(cmd["bottom_right"])
        )

        corner = tuple(cmd["corner"])
        spacing = cmd["spacing"]

        # 檢查 GPS、角落及掃描間距
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return False

        if corner not in area.corners or not isfinite(spacing) or spacing <= 0:
            return False

        # 生成弓字形掃描線
        lines = generate_scan_lines(area, corner, spacing)

    except (KeyError, TypeError, ValueError, OverflowError):
        return False

    # 將掃描線展開成航點列表
    waypoints = []

    for line in lines:
        waypoints.extend(line)

    # 儲存搜索任務
    assigned_task = {
        "origin": (lat, lon),
        "area": area,
        "corner": corner,
        "spacing": spacing,
        "lines": lines,
        "waypoints": waypoints
    }

    # 顯示掃描路徑
    print("\n===== 搜索任務 =====")
    print("掃描線數量:", len(lines))

    for i, (start, end) in enumerate(lines, 1):

        print(f"掃描線 {i}: {start} -> {end}")

    return True


def move_to_gps(target):#移動到指定gps座標

    fc = status.master

    # 目前允許 UAV 1、3 進行 SITL 測試
    if not config.SIMULATION or config.UAV_ID not in (1, 2,3):
        return False

    if config.MAVLINK_CONNECTION != f"udpin:127.0.0.1:{14550 + config.UAV_ID}":
        return False

    if fc is None or fc.target_system != config.UAV_ID:
        return False

    s = status.get_status()

    # 確認飛控在線、已解鎖且正在懸停
    if not (s["fc_online"] and s["armed"]
            and s["flight_mode"] == "GUIDED"
            and s["flight_state"] == "HOVERING"):
        return False

    lat, lon = target

    # 維持原本目標高度
    alt = s["target_alt"]

    if not (-90 <= lat <= 90 and -180 <= lon <= 180
            and 1 <= alt <= 10):
        return False

    # 發送目標位置
    fc.mav.set_position_target_global_int_send(
        0,
        fc.target_system,
        fc.target_component,
        mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
        3576,
        round(lat * 1e7),
        round(lon * 1e7),
        alt,
        0, 0, 0,
        0, 0, 0,
        0, 0
    )

    return True


def has_arrived(target):#抵達判斷程式

    s = status.get_status()

    # 確認已穩定懸停
    if (s["flight_state"] != "HOVERING"
            or s["flight_mode"] != "GUIDED"):
        return False

    gps = (s["lat"], s["lon"])

    # 計算目前位置相對目標的距離
    position = gps_to_local(target, gps)

    return distance((0, 0), position) <= 1.0



# 接收並保存 Leader 分配的剩餘搜尋航點
def save_resume_task(cmd):

    global assigned_task

    try:
        lat, lon = cmd["origin"]
        waypoints = cmd["waypoints"]

        # 檢查 GPS 原點
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return False

        # 確認有剩餘航點
        if not isinstance(waypoints, list) or not waypoints:
            return False

        # 檢查每個航點的座標格式
        for point in waypoints:

            if not isinstance(point, (list, tuple)) or len(point) != 2:
                return False

            if not all(type(v) in (int, float) and isfinite(v) for v in point):
                return False

    except (KeyError, TypeError, ValueError, OverflowError):
        return False

    # 保存補搜任務
    assigned_task = {
        "origin": (lat, lon),
        "waypoints": waypoints
    }

    print(f"收到補搜任務，共 {len(waypoints)} 個航點")

    return True