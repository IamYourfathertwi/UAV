##放置計算兩點距離的函式
from math import hypot, radians, degrees, cos

EARTH_RADIUS = 6371000.0  # 地球平均半徑，公尺

def distance(p1, p2):#計算兩點之間距離

    # 計算兩點之間的水平距離，單位為公尺
    return hypot(p2[0] - p1[0], p2[1] - p1[1])

def gps_to_local(origin, gps):#GPS 轉相對座標

    lat0, lon0 = origin
    lat, lon = gps

    # 經緯度差轉換為東向與北向距離
    east = EARTH_RADIUS * radians(lon - lon0) * cos(radians(lat0))
    north = EARTH_RADIUS * radians(lat - lat0)

    return east, north


def local_to_gps(origin, position):#相對座標轉 GPS

    lat0, lon0 = origin
    east, north = position

    # 東向與北向距離轉換為經緯度
    lat = lat0 + degrees(north / EARTH_RADIUS)
    lon = lon0 + degrees(east / (EARTH_RADIUS * cos(radians(lat0))))

    return lat, lon

