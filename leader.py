import config
import communication
import time
import socket
import status
import threading
import queue
import command



def leader():

    print("等待無人機加入...")

    communication.sock.settimeout(0.5)
    last_print = time.monotonic()

    commands = {}  # 指令管理表
    command_id = 0  # 指令編號


    command_queue = queue.Queue()#建立資料佇列
    threading.Thread(#建立新thread
        target=command.input_command,#執行input的函式
        args=(command_queue,),#傳入參數
        daemon=True#主程式不必等待thread結束
    ).start()#執行thread


    while True:

        if not command_queue.empty():
            target_id, action, altitude = command_queue.get()
            if target_id == config.UAV_ID or target_id not in config.members:#目標ID是否是自己或不在成員表中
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
                        "target_alt": altitude
                    },
                    "command_result": None
                }
        try:
            data, ip = communication.receive() 
            uav_id = data["uav_id"]

            if data["type"] == "REGISTER": #REGISTER 申請加入雞群

            
                config.members[uav_id] = {
                    "ip": ip,
                    "Online": True,
                    "last_seen": time.monotonic(),
                    "status": None
                } #將無人機加入成員表

                print(f"UAV {uav_id} 已加入")

                reply = {
                    "type": "REGISTER_ACK",
                    "uav_id": config.UAV_ID
                }

                communication.send(reply, ip)
            elif data["type"] == "HEARTBEAT": #每次收到心跳訊號
                if uav_id in config.members: 
                    config.members[uav_id]["last_seen"] = time.monotonic() #更新最後看到無人機的時間
                    config.members[uav_id]["Online"] = True #更新在線狀態
                    # 取得前一次及最新的狀態
                    old_status = config.members[uav_id]["status"]
                    new_status = data.get("status")

                    # 判斷解鎖狀態是否改變
                    if old_status and new_status:
                        if old_status.get("armed") != new_status.get("armed"):
                            print(f"UAV {uav_id} armed: {new_status.get('armed')}")

                    config.members[uav_id]["status"] = data.get("status")#更新無人機狀態

                    result = data.get("command_result")

                    if uav_id in commands and result is not None:#如果指令在指令表中且有回傳結果

                        if (commands[uav_id]["command_result"] is None
                            and result["command_id"] == commands[uav_id]["command"]["command_id"]):

                            commands[uav_id]["command_result"] = result["success"]

                            print(f"UAV {uav_id} 指令結果: {result['success']}")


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
        check_timeout()

        # 每兩秒顯示一次成員表
        if time.monotonic() - last_print >= 10:

            print_members()
            last_print = time.monotonic()


def check_timeout():
    
    current_time = time.monotonic() #取得目前時間

    for uav_id, info in config.members.items():#逐一取出成員表的無人機ID和資訊
        if uav_id == config.UAV_ID: #如果是自己就跳過
            continue

        if info["Online"]:
            elapsed_time = current_time - info["last_seen"] #經過時間 = 目前時間 - 最後看到無人機的時間
            if elapsed_time >= config.TIMEOUT: #如果經過時間大於設定的超時時間
                info["Online"] = False #將無人機設為離線
                print(f"UAV {uav_id} 離線")


def print_members():

    print("\n===== Global State Table =====")

    for uav_id, info in config.members.items():

        print(f"UAV {uav_id}")
        print(f"IP: {info['ip']}")
        print(f"Online: {info['Online']}")
        print(f"Status: {info['status']}")
        print("-----------------------------")