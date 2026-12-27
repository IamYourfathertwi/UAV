import config
import communication
import time
import socket
import status
import command


def follower():

    last_command_id = None
    last_command_result = None  # 最後一次指令執行結果
    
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
            data["command_result"] = last_command_result 
            communication.send(data, config.LEADER_IP)

            try:
                reply, ip = communication.receive()

                if (reply["type"] == "HEARTBEAT_ACK"
                    and ip == config.LEADER_IP
                    and reply["uav_id"] == config.LEADER_ID):
                    
                    last_ack = time.monotonic()

                    cmd = reply.get("command")#看leadr傳來的指令是甚麼，存入command
                    if cmd is not None:#沒有指令就不做任何事
                        if cmd["command_id"] != last_command_id:

                            success = command.execute_command(cmd)
                            last_command_id = cmd["command_id"]
                            last_command_result = {
                            "command_id": last_command_id,
                            "success": success
                            }  # 更新最後一次指令執行結果


            except socket.timeout:
                pass

            # 檢查 Leader 是否逾時
            if time.monotonic() - last_ack >= config.TIMEOUT:

                print("Leader 通訊逾時")
                break

            # 維持心跳傳送間隔
            elapsed = time.monotonic() - start
            time.sleep(max(0, config.HEARTBEAT_INTERVAL - elapsed))

def register():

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


