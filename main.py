import config

def main():
    print("UAV ID:", config.UAV_ID)
    print("Leader ID:", config.LEADER_ID)
    print("Local IP:", config.LOCAL_IP)

    if config.IS_LEADER:
        print("Role: Leader")
    else:
        print("Role: Follower")

if __name__ == "__main__":
    main()


    