import config
import communication
import socket
import time
import status
import threading
import queue
import follower
import leader




def main():
   
    if not status.connect():#初次連線失敗則結束程式
        return

    #背景持續接收MAVLink封包
    status_thread = threading.Thread(
        target=status.update_status,
        daemon=True
    )

    #啟動背景資料更新
    status_thread.start()

    communication.init()

    if config.IS_LEADER:
        print(f"UAV {config.UAV_ID} | Leader")
        leader.leader()
    else:
        print(f"UAV {config.UAV_ID} | Follower")
        follower.follower()

if __name__ == "__main__":
    main()


    