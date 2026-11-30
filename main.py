
from time import time

import config
import communication
import socket
import time

members = {config.UAV_ID: {#建立成員表
    "ip":config.LOCAL_IP,
    "Online":True ,#是否在線
    "last_seen":None} }#最後看到無人機的時間

def check_timeout():
    
    current_time = time.monotonic() #取得目前時間

    for uav_id, info in members.items():#逐一取出成員表的無人機ID和資訊
        if uav_id == config.UAV_ID: #如果是自己就跳過
            continue

    if info["Online"]:
        elapsed_time = current_time - info["last_seen"] #經過時間 = 目前時間 - 最後看到無人機的時間
        if elapsed_time > config.TIMEOUT: #如果經過時間大於設定的超時時間
            info["Online"] = False #將無人機設為離線
            print(f"UAV {uav_id} 離線，IP: {info['ip']}")

def leader():

    print("等待無人機加入...")

    communication.sock.settimeout(0.5)

    while True:
        try:
            data, ip = communication.receive() 
            uav_id = data["uav_id"]

            if data["type"] == "REGISTER": #REGISTER 申請加入雞群

            
                members[uav_id] = {
                    "ip": ip,
                    "Online": True,
                    "last_seen": time.monotonic()
                } #將無人機加入成員表

                print("目前機群:", members)

                reply = {
                    "type": "REGISTER_ACK",
                    "uav_id": config.UAV_ID
                }
                communication.send(reply, ip)
            elif data["type"] == "HEARTBEAT": #每次收到心跳訊號
                if uav_id in members: 
                    members[uav_id]["last_seen"] = time.monotonic() #更新最後看到無人機的時間
                    members[uav_id]["Online"] = True #更新在線狀態

                    reply = {
                            "type": "HEARTBEAT_ACK",
                            "uav_id": config.UAV_ID
                        }

                    communication.send(reply, ip)

        except socket.timeout:
            pass

        check_timeout()


def follower():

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

            communication.send(data, config.LEADER_IP)

            try:
                reply, ip = communication.receive()

                if (reply["type"] == "HEARTBEAT_ACK"
                    and ip == config.LEADER_IP
                    and reply["uav_id"] == config.LEADER_ID):

                    last_ack = time.monotonic()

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


def main():
    print("UAV ID:", config.UAV_ID)
    print("Leader ID:", config.LEADER_ID)
    print("Local IP:", config.LOCAL_IP)

    communication.init()

    if config.IS_LEADER:
        print("Role: Leader")
        leader()
    else:
        print("Role: Follower")
        register()

if __name__ == "__main__":
    main()


    