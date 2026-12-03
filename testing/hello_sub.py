import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


from src.python.messaging import Subscriber
from src.protocols.python import telemetry_pb2

def telemetry_callback(data):
    print(f"Received thrusters: {list(data.thrusters)}", flush=True)

print("here")
# Initialize subscriber (connects to address by default)
subscriber = Subscriber(
    address="tcp://127.0.0.1:5560",
    topic="final_thrust",
    message_type=telemetry_pb2.ThrusterCommand,
    callback=telemetry_callback
)

# Process a single incoming message (timeout in milliseconds)
while True:
    subscriber.spin_once(timeout_ms=100)

# Clean up
subscriber.close()