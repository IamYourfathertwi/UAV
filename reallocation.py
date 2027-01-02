import config
from path import generate_scan_lines



# 取得失聯機尚未完成的航點，從最後完成的航點開始補搜
def get_remaining_waypoints(task, completed):#計算剩下的航點
    # 將搜尋線展開成航點列表
    waypoints = []

    for line in task["lines"]:
        waypoints.extend(line)

    # 任務已經完成
    if completed >= len(waypoints):
        return []

    # 從最後完成的航點重新搜尋
    start = max(0, completed - 1)

    return waypoints[start:]


# 保存各機的搜尋路徑、GPS 原點，並初始化搜尋進度
def save_tasks(tasks, origin, spacing):

    for uid, task in tasks.items():

        # 保存搜尋區域的 GPS 原點
        task["origin"] = origin

        # 產生並保存完整搜尋路徑
        task["lines"] = generate_scan_lines(
            task["area"], task["start"], spacing
        )

        # 初始化搜尋進度
        task["completed"] = 0


# 根據指令編號更新原始搜尋或補搜任務的進度
def update_progress(tasks, pending_tasks, uav_id, s, result):

    # 確認有收到狀態及指令結果
    if not s or not result or uav_id not in tasks:
        return

    cid = result.get("command_id")

    if cid is None:
        return


    ##判斷目前是哪一份任務
    # 預設為原始搜尋任務
    task = tasks[uav_id]
    total = len(task["lines"]) * 2
    resume = False

    # 檢查是否正在執行補搜任務
    for lost_id, job in pending_tasks.items():

        if job.get("assigned_to") != uav_id or job.get("command_id") != cid:
            continue

        # 已結束的任務不再處理
        if job.get("state") in ("SENT", "RUNNING"):
            return

        # 補搜指令接收失敗
        if result.get("success") is False:
            job["state"] = "FAILED"
            print(f"UAV {uav_id} 拒絕補搜，保留任務")
            return

        if result.get("success") is not True:
            return

        # 確認補搜指令接收成功
        if job["state"] == "SENT":
            job["state"] = "RUNNING"
            print(f"UAV {uav_id} 已接受補搜任務")

        ##切換要更新的字典
        # 切換至補搜任務
        task = job
        total = len(job["waypoints"])
        resume = True
        break

    # 確認原始搜尋指令編號
    if not resume and task.get("search_id") != cid:
        return

    # 確認指令成功及航點數量正確
    if result.get("success") is not True or s.get("total_waypoints") != total:
        return

    completed = s.get("completed_waypoints")

    # 避免錯誤或延遲封包造成進度異常
    if type(completed) is not int or not task["completed"] < completed <= total:
        return

    task["completed"] = completed

    # 顯示補搜進度
    if resume:

        print(f"UAV {uav_id} 補搜進度 {completed}/{total}")

        if completed == total:
            task["state"] = "DONE"
            print(f"UAV {lost_id} 的剩餘任務已完成")



# 無人機失聯時，將剩餘航點放入待分配任務表
def handle_disconnection(tasks, pending_tasks, uav_id):

    # 沒有搜尋任務就不處理
    if uav_id not in tasks:
        return

    # 避免重複建立待分配任務
    if uav_id in pending_tasks:
        return

    task = tasks[uav_id]

    # 取得剩餘搜尋航點
    remaining = get_remaining_waypoints(
        task, task["completed"]
    )

    # 已經完成搜尋
    if not remaining:
        return

    # 保存待分配任務及補搜進度
    pending_tasks[uav_id] = {
        "origin": task["origin"],
        "waypoints": remaining,
        "completed": 0,#已完成的補搜航點數
        "assigned_to": None,#哪台無人機接手
        "command_id": None,#補搜指令編號
        "state": "WAITING"#補搜任務目前狀態
    }

    print(f"UAV {uav_id} 尚有 {len(remaining)} 個航點需要重新分配")



# 尋找在線且已完成原本搜尋任務的無人機
def find_available_uav(tasks, commands, lost_id):

    for uid, task in tasks.items():

        # 跳過失聯機
        if uid == lost_id:
            continue

        member = config.members.get(uid)

        # 確認無人機在線
        if not member or not member["Online"]:
            continue

        s = member.get("status")

        # 確認飛控在線且已解鎖
        if not s or not s.get("fc_online") or not s.get("armed"):
            continue

        # 確認無人機處於待命及引導模式
        if s.get("task") != "IDLE" or s.get("flight_mode") != "GUIDED":
            continue

        # 確認已穩定懸停才分配補搜任務
        if s.get("flight_state") != "HOVERING":
            continue

        # 確認沒有尚未完成的指令
        if uid in commands:
            if commands[uid]["command_result"] is None:
                continue

        # 計算總航點數
        total = len(task["lines"]) * 2

        # 確認原本的搜尋任務已完成
        if total > 0 and task["completed"] == total:
            return uid

    return None


# 檢查待分配任務，並選擇可以接手的無人機
def update_reallocation(tasks, pending_tasks, commands, command_id):

    for lost_id, task in pending_tasks.items():

        # 只處理等待分配的任務
        if task["state"] != "WAITING":
            continue

        # 失聯機已重新連線，暫停分配
        member = config.members.get(lost_id)

        if member and member["Online"]:
            continue

        # 尋找可以接手的無人機
        available_id = find_available_uav(
            tasks, commands, lost_id
        )

        # 尚無可接手的無人機
        if available_id is None:
            continue

        # 建立新的指令編號
        command_id += 1

        # 建立補搜指令
        commands[available_id] = {
            "command": {
                "command_id": command_id,
                "action": "RESUME_SEARCH",
                "origin": task["origin"],
                "waypoints": task["waypoints"]
            },
            "command_result": None
        }

        # 記錄接手機及補搜指令編號
        task["assigned_to"] = available_id
        task["command_id"] = command_id
        task["state"] = "SENT"

        print(f"UAV {available_id} 準備接手 UAV {lost_id} 的剩餘任務")
        print(f"補搜航點數量: {len(task['waypoints'])}")

    return command_id

# 建立可透過 JSON 傳送的任務備份
def build_backup(tasks, command_id):

    backup_tasks = {}

    for uid, task in tasks.items():

        backup_tasks[uid] = {
            "top_left": task["area"].top_left,
            "bottom_right": task["area"].bottom_right,
            "origin": task["origin"],
            "start": task["start"],
            "completed": task["completed"],
            "search_id": task.get("search_id")
        }

    return {
        "command_id": command_id,
        "spacing": config.SCAN_SPACING,
        "tasks": backup_tasks
    }