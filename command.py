import status

def input_command(command_queue):

    while True:

        try:
            uav_id, action = input().split()
            uav_id = int(uav_id)

            if action not in ("START_SEARCH", "STOP_SEARCH"):
                print("無效指令")
                continue

            command_queue.put((uav_id, action))

        except ValueError:
            print("格式：UAV_ID ACTION")

        except EOFError:
            return


def execute_command(command):

    action = command["action"]#取得指令內容
    current_status = status.task_state#取得目前狀態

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