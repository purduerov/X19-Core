import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.python.messaging import Publisher
from src.protocols.python import telemetry_pb2
import time


# Initialize publisher (binds to address by default)
publisher = Publisher(address="tcp://127.0.0.1:5558", topic="joystick")

# Create and publish a Protobuf message
while True:
    msg = telemetry_pb2.JoystickCommand(
        timestamp_us=time.time_ns() // 1_000,
        forward=0.2,       # -1.0 to 1.0
        strafe=0.0,
        vertical=0.0,
        pitch=0.0,
        roll=0.0,
        yaw=-0.1,
        is_fine=0,         # FINE power mode
        is_pool_centric=False,
        pitch_lock=False,
        depth_lock=False,
    )
    publisher.publish(msg)
    time.sleep(0.02)

# Clean up
publisher.close()