import status
import config
import time
from pymavlink import mavutil

def input_command(command_queue):

    while True:

        try:
            # 拆分 UAV ID、指令及額外參數
            uav_id, action, *args = input().split()

            uav_id = int(uav_id)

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
            print("格式：UAV_ID ACTION [ALTITUDE]")

        except EOFError:
            return

def set_guided():
    # 取得 status.py 已建立的飛控連線
    fc = status.master

    # 只允許在 SITL 模擬環境測試
    if not config.SIMULATION or fc is None:
        return False

    # 確認飛控 ID 正確且飛控在線
    if fc.target_system != config.UAV_ID or not status.get_status()["fc_online"]:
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

def arm_vehicle():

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
    
def sitl_flight(action, altitude):

    fc = status.master

    # 本次只測試第三台模擬機
    if not config.SIMULATION or config.UAV_ID != 3:
        return False

    # 確認使用第三台模擬通訊介面
    if config.MAVLINK_CONNECTION != "udpin:127.0.0.1:14553":
        return False

    # 確認飛控身分
    if fc is None or fc.target_system != 3:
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

def execute_command(command):

    action = command["action"]#取得指令內容
    current_status = status.task_state#取得目前狀態

    if action == "GUIDED":
        return set_guided()

    if action == "ARM":
        return arm_vehicle()
        # 執行模擬起降
    if action in ("TAKEOFF", "LAND"):

        # 取得 Leader 指定的高度
        altitude = command.get("target_alt", 5.0)

        return sitl_flight(action, altitude)
    
    if current_status=="IDLE":
        if action == "START_SEARCH":
            status.task_state = "SEARCHING"#修改自身的任務狀態
            print("開始搜尋")
            return True#指令成功處理
    elif current_status=="SEARCHING":
        if action == "STOP_SEARCH":
            status.task_state = "IDLE"
            print("停止搜尋")
            return True

    return False