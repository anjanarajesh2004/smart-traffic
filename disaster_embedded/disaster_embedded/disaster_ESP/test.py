import socket

# Configuration
UDP_IP = "0.0.0.0" # Listen on all available interfaces
UDP_PORT = 5005

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((UDP_IP, UDP_PORT))

print(f"Server started. Listening on port {UDP_PORT}...")

while True:
    data, addr = sock.recvfrom(1024) # buffer size is 1024 bytes
    print(f"Received from {addr}: {data.decode('utf-8')}")