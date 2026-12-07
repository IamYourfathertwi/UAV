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
   
    communication.init()

    if config.IS_LEADER:
        print(f"UAV {config.UAV_ID} | Leader")
        leader()
    else:
        print(f"UAV {config.UAV_ID} | Follower")
        follower()

if __name__ == "__main__":
    main()


    