from pymavlink import mavutil
import math
import threading
import time
import config


task_state = "IDLE" # 目前任務狀態，由command.py修改
master = None       # 儲存飛控通訊物件
lock = threading.Lock()# 保護共用資料，避免讀寫時發生資料不一致

FC_TIMEOUT = 5.0     # 超過5秒未更新，視為資料失效

last_heartbeat = None  # 最後收到飛控心跳的時間
last_position = None   # 最後收到位置的時間
last_battery = None    # 最後收到電量的時間

stable_since = None  # 開始符合懸停條件的時間
# 設定各機預設懸停高度
target_alt = 5.0 if config.UAV_ID == config.LEADER_ID else config.FOLLOWER_ALT

data = {
        "lat": None,    #緯度
        "lon": None,    #經度
        "alt": None,    #相對home點高度
        "battery": None,#剩餘電量
        "speed": None,  #水平速度
        "armed": None,  #馬達解鎖狀態
        "flight_state": "UNKNOWN" # 飛行狀態
        }


def connect():
    global master #修改全域通訊物件

    if config.SIMULATION:
        # SITL 使用 UDP 通訊
        master = mavutil.mavlink_connection(
            config.MAVLINK_CONNECTION
        )
    else:
        # 實體 Pixhawk 使用 UART 通訊
        master = mavutil.mavlink_connection(
            config.MAVLINK_CONNECTION,
            baud=config.BAUD_RATE
        )#監聽本機UDP14551，接收MAVPORXY轉發的資料

    print("等待飛控連線...")

    #等待第一個心跳封包，最多等待5秒
    if master.wait_heartbeat(timeout=5) is None:
        master.close()#關閉通訊
        master = None#清除通訊物件
        print("飛控連線失敗")
        return False



    print("飛控連線成功")
    print("UAV ID:", master.target_system)
    return True


def get_flight_state(now, vz):

    global stable_since

    # 位置資料中斷，重新計算穩定時間
    if last_position is None or now - last_position > 1:
        stable_since = None

    # 飛控心跳逾時
    if last_heartbeat is None or now - last_heartbeat >= FC_TIMEOUT:
        stable_since = None
        return "UNKNOWN"

    alt = data["alt"]

    # 判斷水平及垂直速度是否足夠小
    slow = abs(vz) < 0.2 and data["speed"] < 0.3

    # 判斷是否符合懸停條件
    if (data["armed"] and master.flightmode == "GUIDED"
            and abs(alt - target_alt) <= 0.3 and slow):

        # 第一次符合條件，開始計時
        if stable_since is None:
            stable_since = now

        ##HOVERING
        # 持續穩定兩秒 
        if now - stable_since >= 2:
            return "HOVERING"

    else:
        stable_since = None

    ##GROUND
    # 接近地面且速度足夠小
    if abs(alt) <= 0.3 and slow:
        return "GROUND"

    # 其餘已解鎖的情況視為飛行中
    return "FLYING" if data["armed"] else "UNKNOWN"


def update_status():
    #更新全域的封包接收時間
    global last_heartbeat, last_position, last_battery

    while True:
        #等待指定種類的MAVLink封包
        msg = master.recv_match(
            type=["HEARTBEAT", "GLOBAL_POSITION_INT", "SYS_STATUS"],
            blocking=True,#等待封包到達
            timeout=1#每次最多等待1秒
        )

        #沒收到封包，重新進入下一次接收
        if msg is None:
            continue

        #收到資料才上鎖，避免等待封包時阻塞其他執行緒
        with lock:

            now = time.monotonic()#紀錄目前時間

             #---------- 飛控心跳 ----------
            if msg.get_type() == "HEARTBEAT":

            # 排除非飛控裝置
                if msg.autopilot != mavutil.mavlink.MAV_AUTOPILOT_INVALID:

                    # 確認是自己的飛控
                    if msg.get_srcSystem() != config.UAV_ID:
                        continue

                    last_heartbeat = now

                    # 取得馬達解鎖狀態
                    data["armed"] = bool(
                        msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                    )

            #---------- 位置、高度、速度 ----------
            elif msg.get_type() == "GLOBAL_POSITION_INT":

                 # 只接收自身飛控的位置
                if msg.get_srcSystem() != config.UAV_ID:
                    continue
                # 更新經緯度
                data["lat"] = msg.lat / 1e7
                data["lon"] = msg.lon / 1e7

                # 相對高度 m
                data["alt"] = msg.relative_alt / 1000

                # 水平速度 m/s
                data["speed"] = math.hypot(
                    msg.vx, msg.vy
                ) / 100

                # 垂直速度 m/s
                vz = msg.vz / 100

                # 更新飛行狀態
                data["flight_state"] = get_flight_state(now, vz)

                # 最後更新位置接收時間
                last_position = now


            # ---------- 電池資訊 ----------
            elif msg.get_type() == "SYS_STATUS":

                last_battery = now
                #電量為負值表示飛控沒有提供有效電量
                data["battery"] = (
                    msg.battery_remaining
                    if msg.battery_remaining >= 0 else None
                )

#4.提供其他程式取得無人機狀態

def get_status():

    #讀取資料時上鎖，避免背景執行緒同時修改
    with lock:

        now = time.monotonic()

        #複製目前資料，避免修改原始共用字典
        result = data.copy()

        # 判斷飛控是否在線
        fc_online = (
            last_heartbeat is not None
            and now - last_heartbeat < FC_TIMEOUT
        )

        # 判斷位置資料是否有效
        if (not fc_online or last_position is None
                or now - last_position >= FC_TIMEOUT):

            result["lat"] = None
            result["lon"] = None
            result["alt"] = None
            result["speed"] = None

        # 判斷電池資料是否有效
        if (not fc_online or last_battery is None
                or now - last_battery >= FC_TIMEOUT):

            result["battery"] = None

        result["task"] = task_state
        result["fc_online"] = fc_online
        result["target_alt"] = target_alt  # 目前目標高度

        # 取得目前飛控的飛行模式
        result["flight_mode"] = master.flightmode if fc_online else None

        # 飛控失聯時，解鎖狀態未知
        if not fc_online:
            result["armed"] = None

        # 高度資料過期，無法判斷飛行狀態
        if result["alt"] is None:
            result["flight_state"] = "UNKNOWN"

        return result

def get_gps():

    current = get_status()

    # 確認定位資料有效
    if current["lat"] is None or current["lon"] is None:
        return None

    return current["lat"], current["lon"]

