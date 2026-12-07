import config
import communication
import time
import socket
import status



def leader():

    print("等待無人機加入...")

    communication.sock.settimeout(0.5)
    last_print = time.monotonic()

    commands = {
    2: {#目標無人機ID
        "command": {#要下達的指令
            "command_id": 1,#指令編號
            "action": "START_SEARCH"#指令內容
        },
        "command_result": None#指令結果
    }
}

    command_result = None#是否已經取得這筆指令的執行結果

    while True:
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