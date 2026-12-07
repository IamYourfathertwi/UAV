
UAV_ID = 1#會變 #自己的ID
LEADER_ID = 1 #領頭的ID

LOCAL_IP = "10.77.0.1"#會變 #自己的ip
LEADER_IP = "10.77.0.1"#領頭的ip

PORT = 5000

HEARTBEAT_INTERVAL = 1.0
TIMEOUT = 3.0

IS_LEADER = (UAV_ID == LEADER_ID)#如果領頭機ID=自己的ID 自己是Leader

members = {
    UAV_ID: {#建立成員表
    "ip":LOCAL_IP,
    "Online":True ,#是否在線
    "last_seen":None,
    "status":None
    }

}#最後看到無人機的時間