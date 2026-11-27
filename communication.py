import socket
import json
import config

#建立socket
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

def init():
    sock.bind((config.LOCAL_IP, config.PORT)) #將socket綁訂在本地IP和PORT上

def send(data, ip):#data 要傳的資料 ， ip 要傳給誰
    message = json.dumps(data).encode() #轉換資料格式成json然後編碼
    sock.sendto(message, (ip, config.PORT)) #將資料送出去

def receive():
    message, addr = sock.recvfrom(4096) #收資料
    data = json.loads(message.decode()) #解碼

    return data, addr[0] #data 收到的資料 ， addr[0] 收到的IP
