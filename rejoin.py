import config
import time
from coordinate import gps_to_local, distance


REJOIN_TIME = 3.0  # 重新加入需要的穩定通訊時間
MAX_GAP = config.HEARTBEAT_INTERVAL * 1.5  # 允許的心跳間隔


# 將失聯機標記為等待重新加入
def mark_disconnected(member):

    member["rejoin_ready"] = False
    member["stable_since"] = None
    member["last_hb"] = None


# 判斷失聯機是否已恢復穩定通訊
def check_rejoin(uav_id, member, now):

    # 跳過沒有失聯過的無人機
    if "rejoin_ready" not in member:
        return False

    last_hb = member.get("last_hb")

    # 第一次收到心跳或心跳間隔過長，重新計時
    if last_hb is None or now - last_hb > MAX_GAP:

        member["stable_since"] = now
        member["rejoin_ready"] = False

    # 更新最後收到心跳的時間
    member["last_hb"] = now

    # 已確認連線穩定
    if member["rejoin_ready"]:
        return False

    # 判斷是否已穩定通訊三秒
    if now - member["stable_since"] >= REJOIN_TIME:

        member["rejoin_ready"] = True

        print(f"UAV {uav_id} 通訊已穩定，可以重新加入")

        return True

    return False


# 根據補搜任務狀態，判斷重新加入後的處理方式
def handle_rejoin(uav_id, pending_tasks):

    # 沒有需要交還的任務
    if uav_id not in pending_tasks:
        print(f"UAV {uav_id} 沒有待交還任務")
        return

    task = pending_tasks[uav_id]
    state = task["state"]

    # 尚未被接手或接手失敗
    if state in ("WAITING", "FAILED"):

        print(f"UAV {uav_id} 準備接回剩餘任務")

    # 等待補搜指令確認
    elif state == "SENT":

        print("等待補搜指令確認")

    # 其他無人機正在補搜
    elif state == "RUNNING":

        helper_id = task["assigned_to"]

        print(f"UAV {helper_id} 正在補搜，準備停止補搜")

    # 補搜已經完成
    elif state == "DONE":

        print(f"UAV {uav_id} 的任務已完成，維持待命")


# 失聯機恢復連線後，停止接手機的補搜任務
def update_stop(uid, s, result, jobs, commands, command_id):

    # 僅限 SITL，確認有收到狀態及指令結果
    if not config.SIMULATION or not s or not result:
        return command_id

    for owner, job in jobs.items():

        # 確認目前回報的是接手機
        if job.get("assigned_to") != uid:
            continue

        # 接手機正在補搜
        if job["state"] == "RUNNING":

            member = config.members.get(owner, {})

            # 確認原失聯機已恢復穩定通訊
            if not member.get("Online") or not member.get("rejoin_ready"):
                continue

            if time.monotonic() - member["last_hb"] > MAX_GAP:
                continue

            entry = commands.get(uid, {})

            # 確認目前執行的是這份補搜任務
            if (entry.get("command_result") is not True
                    or entry["command"]["command_id"] != job["command_id"]
                    or result.get("command_id") != job["command_id"]
                    or s.get("task") != "SEARCHING"):
                continue

            # 建立停止搜尋指令
            command_id += 1

            commands[uid] = {
                "command": {
                    "command_id": command_id,
                    "action": "STOP_SEARCH"
                },
                "command_result": None
            }

            # 保存停止指令編號
            job["stop_id"] = command_id
            job["state"] = "STOPPING"

            print(f"等待 UAV {uid} 停止補搜")
            break

        # 確認收到的是停止搜尋指令的結果
        if job["state"] != "STOPPING" or result.get("command_id") != job["stop_id"]:
            continue

        # 停止指令失敗
        if result.get("success") is False:

            job["state"] = "STOP_FAILED"
            print(f"UAV {uid} 停止失敗，暫停交還")
            break

        # 確認搜尋停止且飛機穩定懸停
        if not (result.get("success") is True
                and s.get("task") == "IDLE"
                and s.get("fc_online")
                and s.get("armed")
                and s.get("flight_mode") == "GUIDED"
                and s.get("flight_state") == "HOVERING"):
            continue

        # 取得停止當下的補搜進度
        n = s.get("completed_waypoints")
        total = len(job["waypoints"])

        # 檢查回報進度是否正確
        if (s.get("total_waypoints") != total
                or type(n) is not int
                or not job["completed"] <= n <= total):
            continue

        # 保存最後完成的航點數量
        job["completed"] = n
        job["state"] = "DONE" if n == total else "STOPPED"

        print(f"UAV {uid} 已停止補搜，進度 {n}/{total}")
        break

    return command_id



# 接手機停止補搜後，返回原本搜尋區域的中心
def return_to_center(uid, s, result, tasks, jobs, commands, command_id):

    # 僅限 SITL，確認有收到狀態
    if not config.SIMULATION or not s or not result:
        return command_id

    for owner, job in jobs.items():

        # 任務已交還原負責機
        if owner == uid:
            continue
        
        # 確認目前回報的是接手機
        if job.get("assigned_to") != uid:
            continue

        # 確認已停止補搜或正在返回中心
        if job["state"] not in ("STOPPED", "RETURNING"):
            continue

        # 確認移動指令是否失敗
        if job["state"] == "RETURNING":

            if result.get("command_id") != job["return_id"]:
                continue

            if result.get("success") is False:
                job["state"] = "RETURN_FAILED"
                print(f"UAV {uid} 返回中心失敗")
                break

        # 確認飛控狀態
        if not (s.get("fc_online") and s.get("armed")
                and s.get("flight_mode") == "GUIDED"
                and s.get("task") == "IDLE"):
            continue

        # 取得目前 GPS
        lat = s.get("lat")
        lon = s.get("lon")

        if (lat is None or lon is None
                or (lat, lon) == (0, 0)
                or not (-90 <= lat <= 90 and -180 <= lon <= 180)):
            continue

        # 取得接手機原本的搜尋任務
        task = tasks[uid]

        # 原搜尋區域中心
        center = task["area"].center

        # 將目前 GPS 轉換為共同相對座標
        position = gps_to_local(task["origin"], (lat, lon))

        # 已停止補搜，準備返回中心
        if job["state"] == "STOPPED":

            if s.get("flight_state") != "HOVERING":
                continue

            entry = commands.get(uid, {})

            # 避免覆蓋其他指令
            if (entry.get("command_result") is not True
                    or entry["command"]["command_id"] != job["stop_id"]):
                continue

            # 已經在中心附近
            if distance(position, center) <= 1.0:
                job["state"] = "RETURNED"
                print(f"UAV {uid} 已在原搜尋區域中心")
                break

            # 計算前往中心的位移量
            east = center[0] - position[0]
            north = center[1] - position[1]

            command_id += 1

            # 發送移動指令
            commands[uid] = {
                "command": {
                    "command_id": command_id,
                    "action": "MOVE",
                    "offset": [east, north]
                },
                "command_result": None
            }

            # 保存返回中心的指令編號
            job["return_id"] = command_id
            job["state"] = "RETURNING"

            print(f"UAV {uid} 返回原搜尋區域中心")
            print(f"目標座標: {center}")

            break

        # 確認已抵達中心並穩定懸停
        if (result.get("success") is True
                and result.get("arrived") is True
                and s.get("flight_state") == "HOVERING"
                and distance(position, center) <= 1.0):

            job["state"] = "RETURNED"

            print(f"UAV {uid} 已返回原搜尋區域中心並懸停")

            break

    return command_id


# 將剩餘搜尋任務交還給恢復連線的無人機
def hand_back(uid, s, jobs, commands, command_id):

    job = jobs.get(uid)

    # 僅限 SITL，確認有待交還任務
    if not config.SIMULATION or not job or not s:
        return command_id

    # 尚未接手、接手失敗或接手機已返回中心
    if job["state"] not in ("WAITING", "FAILED", "RETURNED"):
        return command_id

    # 避免重複交還
    if job.get("assigned_to") == uid:
        return command_id

    member = config.members[uid]

    # 確認通訊穩定及飛控狀態正常
    if not (member["Online"]
            and member.get("rejoin_ready")
            and time.monotonic() - member["last_hb"] <= MAX_GAP
            and s.get("fc_online")
            and s.get("armed")
            and s.get("flight_mode") == "GUIDED"
            and s.get("flight_state") == "HOVERING"
            and s.get("task") == "IDLE"):
        return command_id

    # 避免覆蓋尚未確認的指令
    if uid in commands and commands[uid]["command_result"] is None:
        return command_id

    # 從最後完成的補搜航點重新開始
    start = max(0, job["completed"] - 1)
    points = job["waypoints"][start:]

    # 建立交還任務指令
    command_id += 1

    commands[uid] = {
        "command": {
            "command_id": command_id,
            "action": "RESUME_SEARCH",
            "origin": job["origin"],
            "waypoints": points
        },
        "command_result": None
    }

    # 更新任務負責機及剩餘航點
    job.update(
        assigned_to=uid,
        command_id=command_id,
        state="SENT",
        waypoints=points,
        completed=0
    )

    print(f"準備將搜尋任務交還 UAV {uid}")
    print(f"剩餘航點數量: {len(points)}")

    return command_id