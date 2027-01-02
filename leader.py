import config
import communication
import time
import socket
import status
import threading
import queue
import command
import rejoin
import reallocation
from area import Area
from coordinate import local_to_gps, gps_to_local
from allocation import allocate_tasks
from path import get_scan_start


FOLLOWERS = (2, 3)
FOLLOWER_ALT = config.FOLLOWER_ALT #跟隨機的高度

def leader():# 領頭機主程式，負責管理機群、收發訊息、分配任務及監控搜尋進度

    print("等待無人機加入...")

    communication.sock.settimeout(0.5)
    last_print = time.monotonic()

    commands = {}  # 指令管理表
    command_id = 0  # 指令編號

    #搜索區域
    area = Area((0, 20), (20, 0))
    stage = None  # Leader 目前執行階段
    phase = None  # Follower 自動起飛階段
    tasks = {}  # 儲存各機的搜索任務
    pending_tasks = {}  # 等待重新分配的任務

    command_queue = queue.Queue()#建立資料佇列

    threading.Thread(#建立新thread
        target=command.input_command,#執行input的函式
        args=(command_queue,),#傳入參數
        daemon=True#主程式不必等待thread結束
    ).start()#執行thread


    while True:

        if not command_queue.empty():
            target_id, action, value = command_queue.get()

            # 自動起飛期間保留手動降落功能
            if phase and action == "LAND":
                stop_launch(commands)
                phase = None

            elif phase:
                print("Follower 起飛中，僅接受 LAND")
                continue

            #Leader 自動前往中心
            if target_id == config.UAV_ID and action == "CENTER":

                fc, s = command.check_flight_controller()

                # 確認 Leader 可以開始任務
                if (stage or fc is None or config.UAV_ID != 1
                        or config.MAVLINK_CONNECTION != "udpin:127.0.0.1:14551"
                        or s["armed"] is not False
                        or s["flight_state"] != "GROUND"
                        or s["lat"] is None or s["lon"] is None
                        or (s["lat"], s["lon"]) == (0, 0)):

                    print("無法啟動，請確認 Leader 在地面、已上鎖且有定位")

                else:

                    # 紀錄共同原點
                    origin = config.GPS_ORIGIN

                    # 計算搜索區域中心 GPS
                    target = local_to_gps(origin, area.center)

                    print("共同原點", origin, "中心 GPS", target)

                    fc.set_mode("GUIDED")
                    stage = "GUIDED"

                    deadline = time.monotonic() + 60

            # Leader 降落
            elif target_id == config.UAV_ID and action == "LAND":

                stage = None

                if not command.sitl_flight("LAND", None):
                    print("未送出降落指令")

            # 原本的 Follower 指令判斷
            elif target_id == config.UAV_ID or target_id not in config.members:

                print("無效的目標 UAV")

            elif not config.members[target_id]["Online"]:#目標是否在線
                print("目標 UAV 離線")

            elif (target_id in commands
                and commands[target_id]["command_result"] is None):
                print("上一筆指令尚未確認")

            else:
                command_id += 1#產生新的指令編號

                commands[target_id] = {#儲存無人機的新指令
                    "command": {
                        "command_id": command_id,
                        "action": action,
                        ("offset" if action == "MOVE" else "target_alt"): value
                    },
                    "command_result": None
                }
        try:
            data, ip = communication.receive() 
            uav_id = data["uav_id"]

            if data["type"] == "REGISTER": #REGISTER 申請加入雞群

                old_member = config.members.get(uav_id, {})

                config.members[uav_id] = {
                    "ip": ip,
                    "Online": True,
                    "last_seen": time.monotonic(),
                    "status": None
                } #將無人機加入成員表

                # 重新註冊時保留失聯恢復機制
                if "rejoin_ready" in old_member:

                    rejoin.mark_disconnected(config.members[uav_id])

                    print(f"UAV {uav_id} 重新連線，等待通訊穩定")

                print(f"UAV {uav_id} 已加入")
                
                reply = {
                    "type": "REGISTER_ACK",
                    "uav_id": config.UAV_ID
                }

                communication.send(reply, ip)
            elif data["type"] == "HEARTBEAT": #每次收到心跳訊號
                if uav_id in config.members: 
                    now = time.monotonic()

                    config.members[uav_id]["last_seen"] = now
                    config.members[uav_id]["Online"] = True

                    # 確認通訊穩定後，判斷任務交還方式
                    if rejoin.check_rejoin(uav_id, config.members[uav_id], now):

                        rejoin.handle_rejoin(uav_id, pending_tasks)
                    # 取得前一次及最新的狀態
                    old_status = config.members[uav_id]["status"]
                    new_status = data.get("status")

                    # 判斷解鎖狀態是否改變
                    if old_status and new_status:
                        if old_status.get("armed") != new_status.get("armed"):
                            print(f"UAV {uav_id} armed: {new_status.get('armed')}")

                    config.members[uav_id]["status"] = data.get("status")#更新無人機狀態

                    result = data.get("command_result")

                    # 更新原始搜尋及補搜任務的進度
                    reallocation.update_progress(
                        tasks, pending_tasks, uav_id, new_status, result
                    )

                    # 處理重新加入後的補搜停止流程
                    command_id = rejoin.update_stop(
                        uav_id, new_status, result,
                        pending_tasks, commands, command_id
                    )

                    if uav_id in commands and result is not None:#如果指令在指令表中且有回傳結果

                        if (commands[uav_id]["command_result"] is None
                            and result["command_id"] == commands[uav_id]["command"]["command_id"]):

                            commands[uav_id]["command_result"] = result["success"]

                            # 確認所有 Follower 都已接收任務
                            if commands[uav_id]["command"]["action"] == "ASSIGN_TASK":

                                if all(
                                    uid in commands
                                    and commands[uid]["command"]["action"] == "ASSIGN_TASK"
                                    and commands[uid]["command_result"] is True
                                    for uid in FOLLOWERS
                                ):

                                    print("所有 Follower 已接收任務，準備啟動搜索")
                                    
                                    # 自動通知所有 Follower 開始搜索
                                    for uid in FOLLOWERS:

                                        command_id += 1
                                        tasks[uid]["search_id"] = command_id

                                        commands[uid] = {
                                            "command": {
                                                "command_id": command_id,
                                                "action": "START_SEARCH"
                                            },
                                            "command_result": None
                                        }
                        
                            print(f"UAV {uav_id} 指令結果: {result['success']}")

                    # 確認無人機是否已抵達
                    if uav_id in commands and result and result.get("arrived"):
    
                        entry = commands[uav_id]
    
                        if (result["command_id"] == entry["command"]["command_id"]
                                and not entry.get("arrived")):
    
                            entry["arrived"] = True
    
                            print(f"UAV {uav_id} 已抵達目標")


                    # 接手機停止補搜後返回原搜尋區域中心
                    command_id = rejoin.return_to_center(
                        uav_id, new_status, result,
                        tasks, pending_tasks, commands, command_id
                    )

                    # 將剩餘搜尋任務交還原負責機
                    command_id = rejoin.hand_back(
                        uav_id, new_status,
                        pending_tasks, commands, command_id
                    )


                    reply = {
                            "type": "HEARTBEAT_ACK",
                            "uav_id": config.UAV_ID
                        }
                    
                    if uav_id in commands:
                        if commands[uav_id]["command_result"] is None:
                            reply["command"] = commands[uav_id]["command"]
                        
                    communication.send(reply, ip)

        except socket.timeout:
            pass

        config.members[config.UAV_ID]["status"] = status.get_status()
        check_timeout(tasks, pending_tasks)
        # 檢查是否有任務需要重新分配
        command_id = reallocation.update_reallocation(
            tasks, pending_tasks, commands, command_id
        )

        # 更新 Leader 中心任務
        if stage:
            stage = update_center(stage, target, deadline)

        # Leader 抵達中心後開始通知 Follower
        if stage == "READY":

            stage = None
            phase = "READY"

            launch_deadline = time.monotonic() + 45

        # 更新 Follower 起飛流程
        if phase:
            phase, command_id = update_launch(
                phase, commands, command_id, launch_deadline, target
            )

            # 所有 Follower 已穩定懸停
            if phase == "HOVERING":

                followers = get_follower_positions(origin)

                if followers is not None:

                    # 執行任務分配演算法
                    tasks = allocate_tasks(area, followers)
                    pending_tasks.clear()  # 新搜尋任務清除舊的待分配資料

                    # 保存各機的完整搜尋任務
                    reallocation.save_tasks(tasks, origin, config.SCAN_SPACING)

                    print("\n===== 任務分配結果 =====")

                    for uid, task in tasks.items():

                        sub_area = task["area"]
                        corner = task["start"]

                        # 計算實際掃描起點
                        start = get_scan_start(
                            sub_area, corner, config.SCAN_SPACING
                        )

                        print(f"UAV {uid}")
                        print("目前位置:", followers[uid])
                        print("左上角:", sub_area.top_left)
                        print("右下角:", sub_area.bottom_right)
                        print("參考角落:", corner)
                        print("掃描起點:", start)
                        print(f"進場距離: {task['distance']:.2f} m")
                        print()

                        # 建立任務分配指令
                        command_id += 1

                        commands[uid] = {
                            "command": {
                                "command_id": command_id,
                                "action": "ASSIGN_TASK",
                                "origin": origin,
                                "top_left": sub_area.top_left,
                                "bottom_right": sub_area.bottom_right,
                                "corner": corner,
                                "spacing": config.SCAN_SPACING
                            },
                            "command_result": None
                        }
                phase = None

            if phase is None:
                stop_launch(commands)

        # 每兩秒顯示一次成員表
        if time.monotonic() - last_print >= 10:

            print_members()
            last_print = time.monotonic()

def get_follower_positions(origin):# 取得各跟隨機的 GPS 位置，並轉換成相對於共同原點的座標

    positions = {}

    for uid in FOLLOWERS:

        # 取得心跳封包中的飛控狀態
        s = config.members[uid]["status"]

        lat = s.get("lat")
        lon = s.get("lon")

        # 檢查定位資料
        if (lat is None or lon is None
                or (lat, lon) == (0, 0)
                or not (-90 <= lat <= 90 and -180 <= lon <= 180)):

            print(f"UAV {uid} 定位資料無效")
            return None

        # GPS 轉換為共同相對座標
        positions[uid] = gps_to_local(origin, (lat, lon))

    return positions

def update_center(stage, target, deadline): # 依序控制領頭機切換模式、解鎖、起飛及飛往搜尋區域中心

    fc, s = command.check_flight_controller()

    # 飛控失聯、定位失效或任務逾時
    if (fc is None or time.monotonic() >= deadline
            or s["lat"] is None or s["lon"] is None):

        print("中心任務中止，請確認飛控狀態")
        return None

    # 等待 GUIDED 模式
    if stage == "GUIDED":

        if s["flight_mode"] != "GUIDED":
            return stage

        if s["armed"] is False and s["flight_state"] == "GROUND":

            fc.arducopter_arm()
            return "ARM"

    elif s["flight_mode"] == "GUIDED":

        # 等待解鎖
        if stage == "ARM":

            if not s["armed"]:
                return stage

            if command.sitl_flight("TAKEOFF", 5.0):
                return "TAKEOFF"

        # 等待起飛並穩定懸停
        elif s["armed"] and stage == "TAKEOFF":

            if s["flight_state"] != "HOVERING":
                return stage

            if command.move_to_gps(target):

                print("前往搜索區域中心")
                return "MOVE"

        # 等待抵達中心
        elif s["armed"] and stage == "MOVE":

            if not command.has_arrived(target):
                return stage

            print("Leader 已抵達中心並懸停")
            return "READY"
        
    print("中心任務中止，請確認飛行狀態")
    return None



def check_timeout(tasks, pending_tasks):# 檢查各跟隨機是否超過指定時間未傳送訊息，並將失聯的無人機標記為離線
    
    current_time = time.monotonic() #取得目前時間

    for uav_id, info in config.members.items():#逐一取出成員表的無人機ID和資訊
        if uav_id == config.UAV_ID: #如果是自己就跳過
            continue

        if info["Online"]:
            elapsed_time = current_time - info["last_seen"] #經過時間 = 目前時間 - 最後看到無人機的時間
            if elapsed_time >= config.TIMEOUT: #如果經過時間大於設定的超時時間
                info["Online"] = False #將無人機設為離線
                print(f"UAV {uav_id} 離線")

                 # 初始化重新加入狀態
                rejoin.mark_disconnected(info)

                reallocation.handle_disconnection(tasks, pending_tasks, uav_id)

def update_launch(phase, commands, command_id, deadline, target): # 依序控制跟隨機切換模式、解鎖、起飛，並確認是否穩定懸停

    states = []
    now = time.monotonic()

    # 確認 Leader 仍在中心且任務未逾時
    if now >= deadline or not command.has_arrived(target):
        print("起飛流程逾時或 Leader 已離開中心")
        return None, command_id

    # 取得所有 Follower 狀態
    for uid in FOLLOWERS:

        member = config.members.get(uid)
        s = member and member["status"]

        if (not s or not member["Online"] or not s["fc_online"]
                or now - member["last_seen"] >= config.TIMEOUT
                or s["alt"] is None):

            print(f"UAV {uid} 狀態失效，停止派發")
            return None, command_id

        states.append(s)

    # 準備切換 GUIDED
    if phase == "READY":

        if any(uid in commands and commands[uid]["command_result"] is None
               for uid in FOLLOWERS):

            print("仍有指令尚未確認")
            return None, command_id

        if not all(s["armed"] is False and s["flight_state"] == "GROUND"
                   for s in states):

            print("兩台 Follower 必須都在地面且上鎖")
            return None, command_id

        action = "GUIDED"

    else:

        # 取得上一階段的指令結果
        results = [commands[i]["command_result"] for i in FOLLOWERS]

        if False in results:
            print(f"{phase} 失敗，停止派發")
            return None, command_id

        # 尚未全部回覆
        if None in results:
            return phase, command_id

        if not all(s["flight_mode"] == "GUIDED" for s in states):
            return None, command_id

        # GUIDED 成功後解鎖
        if phase == "GUIDED":

            if not all(s["armed"] is False and s["flight_state"] == "GROUND"
                       for s in states):
                return None, command_id

            action = "ARM"

        # 解鎖成功後起飛
        elif phase == "ARM":

            if not all(s["armed"] and s["flight_state"] == "GROUND"
                       for s in states):
                return None, command_id

            action = "TAKEOFF"

        # 等待兩台皆穩定懸停
        else:

            if not all(s["armed"] for s in states):
                return None, command_id

            if not all(s["flight_state"] == "HOVERING"
                       and abs(s["alt"] - FOLLOWER_ALT) <= 0.3
                       for s in states):

                return phase, command_id

            print("UAV 2、3 均已穩定懸停")

            return "HOVERING", command_id

    # 建立下一階段的指令
    for uid in FOLLOWERS:

        command_id += 1

        commands[uid] = {
            "auto": True,
            "command": {
                "command_id": command_id,
                "action": action,
                "target_alt": FOLLOWER_ALT if action == "TAKEOFF" else None
            },
            "command_result": None
        }

    print("Follower", action)

    return action, command_id


def print_members():# 顯示機群成員的連線狀態、飛控資訊及搜尋進度

    print("\n===== Global State Table =====")

    for uav_id, info in config.members.items():

        print(f"UAV {uav_id}")
        print(f"IP: {info['ip']}")
        print(f"Online: {info['Online']}")
        print(f"Status: {info['status']}")
         # 顯示搜索進度
        s = info["status"]

        if s and s.get("total_waypoints", 0) > 0:

            completed = s["completed_waypoints"]
            total = s["total_waypoints"]

            progress = completed / total * 100

            print(f"Progress: {completed}/{total} ({progress:.1f}%)")
        print("-----------------------------")

def stop_launch(commands):# 移除跟隨機尚未完成的自動起飛流程指令

    # 移除自動起飛流程的指令
    for uid in FOLLOWERS:

        if commands.get(uid, {}).get("auto"):
            commands.pop(uid)