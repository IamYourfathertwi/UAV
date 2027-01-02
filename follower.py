import config
import communication
import time
import socket
import status
import command
from coordinate import local_to_gps

def follower():# 跟隨機主程式，負責回報狀態、接收領頭機指令及執行搜尋任務

    last_command_id = None
    last_command_result = None  # 最後一次指令執行結果

    waypoint_index = 0  # 目前目標航點編號
    moving = False      # 是否已發送航點移動指令
    arrived_since = None # 開始符合航點抵達條件的時間
    
    while True:

        register()  # 向 Leader 註冊

        data = {
            "type": "HEARTBEAT",
            "uav_id": config.UAV_ID
        }#心跳資料

        communication.sock.settimeout(1)
        last_ack = time.monotonic()#紀錄最後一次回復的時間

        while True:

            start = time.monotonic()
            data["status"] = status.get_status()

            # 回報搜索進度
            if command.assigned_task is not None:
                data["status"]["completed_waypoints"] = waypoint_index
                data["status"]["total_waypoints"] = len(command.assigned_task["waypoints"])
            # 移動期間持續檢查是否抵達
            if (last_command_result
                    and last_command_result.get("arrived") is False
                    and command.has_arrived(command.move_target)):

                last_command_result["arrived"] = True
            data["command_result"] = last_command_result 
            communication.send(data, config.LEADER_IP)

            try:
                reply, ip = communication.receive()

                if (reply["type"] == "HEARTBEAT_ACK"
                    and ip == config.LEADER_IP
                    and reply["uav_id"] == config.LEADER_ID):

                    last_ack = time.monotonic()

                    cmd = reply.get("command")  # 取得 Leader 指令

                    if cmd is not None:
                        if cmd["command_id"] != last_command_id:

                            success = command.execute_command(cmd)
                            last_command_id = cmd["command_id"]

                            last_command_result = {
                                "command_id": last_command_id,
                                "success": success
                            }

                            if cmd["action"] == "MOVE" and success:
                                last_command_result["arrived"] = False

                            # 收到新任務或開始搜尋時重設進度
                            if success and cmd["action"] in ("ASSIGN_TASK", "START_SEARCH", "RESUME_SEARCH"):

                                waypoint_index = 0
                                moving = False
                                arrived_since = None

                    # 搜索期間持續更新航點
                    if status.task_state == "SEARCHING":

                        waypoint_index, moving, arrived_since = update_search(
                            waypoint_index, moving, arrived_since
                        )

            except socket.timeout:
                arrived_since = None
                arrived_since = None

           # 檢查 Leader 是否逾時
            if time.monotonic() - last_ack >= config.TIMEOUT:

                print("Leader 通訊逾時")

                # 備援機接任 Leader
                if config.UAV_ID == config.STANDBY_LEADER_ID:
                    config.set_leader(config.UAV_ID)
                    return

                # 其他 Follower 改向備援機註冊
                if config.LEADER_ID != config.STANDBY_LEADER_ID:
                    config.set_leader(config.STANDBY_LEADER_ID)
                    print(f"切換 Leader 至 UAV {config.LEADER_ID}")

                break

            # 維持心跳傳送間隔
            elapsed = time.monotonic() - start
            time.sleep(max(0, config.HEARTBEAT_INTERVAL - elapsed))

def register():# 向領頭機發送加入機群的請求，並等待註冊成功的回覆

    data = { #建立註冊的資料
        "type": "REGISTER", #類型
        "uav_id": config.UAV_ID # id
    } 
    

    communication.sock.settimeout(3) #超過3秒沒有收到Leader的回覆就會跳出例外

    while True:
        communication.send(data, config.LEADER_IP)#只要沒註冊成功會就繼續嘗試

        try:#嘗試執行
            reply, ip = communication.receive()

            if (reply["type"] == "REGISTER_ACK" #收到註冊確認
                and ip == config.LEADER_IP #確認是設定中的LEADER IP
                and reply["uav_id"] == config.LEADER_ID):#確認傳送者的ip是 leadr ip

                print("註冊成功")
                break

        except socket.timeout:
            print("等待 Leader，重新註冊...")


def update_search(waypoint_index, moving, arrived_since):# 依序飛往搜尋航點，抵達並停留指定時間後前往下一個航點

    task = command.assigned_task
    waypoints = task["waypoints"]

    # 取得目前掃及航點
    point = waypoints[waypoint_index]

    # 相對座標轉 GPS
    target = local_to_gps(task["origin"], point)

    # 尚未發送移動指令
    if not moving:

        if not command.move_to_gps(target):
            status.task_state = "IDLE"
            print("航點移動指令發送失敗")
            return waypoint_index, False, None

        return waypoint_index, True, None

    # 尚未抵達或失去穩定懸停
    if not command.has_arrived(target):
        return waypoint_index, True, None

    now = time.monotonic()

    # 第一次符合抵達條件
    if arrived_since is None:
        return waypoint_index, True, now

    # 持續確認懸停滿兩秒
    if now - arrived_since < 1:
        return waypoint_index, True, arrived_since

    # 前往下一個航點
    waypoint_index += 1

    # 所有掃描線執行完成
    if waypoint_index == len(waypoints):
        status.task_state = "IDLE"
        print("搜索完成")

    return waypoint_index, False, None


