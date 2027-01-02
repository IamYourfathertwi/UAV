import config
import communication
import status
import threading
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

    while True:

        if config.IS_LEADER:
            print(f"UAV {config.UAV_ID} | Leader")
            leader.leader()
            return

        else:
            print(f"UAV {config.UAV_ID} | Follower")
            follower.follower()

            # 未切換角色則結束程式
            if not config.IS_LEADER:
                return

if __name__ == "__main__":
    main()


    