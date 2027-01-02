import os


SIMULATION = True  # True：SITL，False：實機
UAV_ID = int(os.getenv("UAV_ID", "1"))

LEADER_ID = 1 #領頭的ID

# 最大掃描間距，單位為公尺
SCAN_SPACING = 2.0

# 跟隨機搜尋高度
FOLLOWER_ALT = 3.0 
# 固定共同 GPS 原點 (緯度, 經度)
GPS_ORIGIN = (-35.363261, 149.165230)


# 無人機之間的通訊
if SIMULATION:
    # 電腦本機模擬
    LOCAL_IP = f"127.0.0.{UAV_ID}"
    LEADER_IP = f"127.0.0.{LEADER_ID}"
else:

    # 實體 Mesh 網路
    LOCAL_IP = f"10.77.0.{UAV_ID}"#會變 #自己的ip
    LEADER_IP = f"10.77.0.{LEADER_ID}"#領頭的ip
PORT = 5000

# 樹莓派與飛控之間的通訊
if SIMULATION:

    # SITL 使用 UDP
    MAVLINK_PORT = 14550 + UAV_ID
    MAVLINK_CONNECTION = f"udpin:127.0.0.1:{MAVLINK_PORT}"

else:

    # Pixhawk 使用 UART
    MAVLINK_CONNECTION = "/dev/serial0"
BAUD_RATE = 57600  # UART 鮑率

# 機間心跳設定
HEARTBEAT_INTERVAL = 1.0
TIMEOUT = 5.0

IS_LEADER = (UAV_ID == LEADER_ID)#如果領頭機ID=自己的ID 自己是Leader

members = {
    UAV_ID: {#建立成員表
    "ip":LOCAL_IP,
    "Online":True ,#是否在線
    "last_seen":None,
    "status":None
    }

}#最後看到無人機的時間
