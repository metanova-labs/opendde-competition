import json
import os
import sys
import time

mode = sys.argv[1]
if mode == "setup":
    time.sleep(0.15)
if mode == "setup-hang":
    time.sleep(10)
if mode == "ready-exit":
    print('{"type":"ready","schema":1}', flush=True)
    sys.exit(1)
if mode == "oversize":
    print("x" * 5000, flush=True)
    sys.exit(0)
print('{"type":"ready","schema":1}', flush=True)
payload = json.loads(sys.stdin.readline())
if mode == "prediction":
    time.sleep(0.15)
if mode == "prediction-hang":
    time.sleep(10)
if mode == "stderr":
    os.write(2, b"x" * 10000)
print(json.dumps({"type": "result", "output": payload}), flush=True)
