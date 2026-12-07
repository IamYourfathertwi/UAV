task_state = "IDLE"

def get_status():

    data = {#假資料
        "lat": 24.000000,
        "lon": 121.000000,
        "alt": 5.0,
        "battery": 85,
        "speed": 0.0,
        "task": task_state
    }

    return data