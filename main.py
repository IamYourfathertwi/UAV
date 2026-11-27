import config
import communication
import socket

members = {config.UAV_ID: config.LOCAL_IP}#建立成員表

def leader():

    print("等待無人機加入...")

    while True:
        data, ip = communication.receive() 

        if data["type"] == "REGISTER": #REGISTER 申請加入雞群

            uav_id = data["uav_id"]
            members[uav_id] = ip #將無人機加入成員表

            print("目前機群:", members)

            reply = {
                "type": "REGISTER_ACK",
                "uav_id": config.UAV_ID
            }

            communication.send(reply, ip)


def follower():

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

    if config.IS_LEADER:
        print("Role: Leader")
        leader()
    else:
        print("Role: Follower")
        follower()

if __name__ == "__main__":
    main()


    