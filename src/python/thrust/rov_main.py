#!/usr/bin/env python3
"""
ROV main node.

Subscribes to JoystickCommand from Surface (the pilot's raw 6-DOF input +
power mode), and on a fixed-rate timer, repackages it into a ThrustCommand
for thrust_control to consume - decoupling thrust_control's loop timing
from however often Surface actually publishes, same reasoning as X18's
15Hz timer.

ThrustCommand is a separate message from JoystickCommand (mirrors X18's
ThrustCommandMsg being distinct from RovVelocityCommand), but has the same
named fields, so this is a plain field-by-field copy, not an array
conversion. pitch_lock/depth_lock are intentionally dropped - those are
specific to Surface's raw input, same as X18.
"""

import sys
import time
import signal
import argparse
import threading

from src.python.messaging import Publisher, Subscriber
from src.protocols.python import telemetry_pb2

quitEvent = threading.Event()

signal.signal(signal.SIGTERM, lambda *_args: quitEvent.set())
signal.signal(signal.SIGINT, lambda *_args: quitEvent.set())

DEFAULT_RATE_HZ = 15.0  # matches X18 ROV_main.py's timer rate


def main():
    parser = argparse.ArgumentParser(description="ROV Main Node")
    parser.add_argument("--sub-address", default="tcp://127.0.0.1:5558",
                         help="ZMQ address to connect to for JoystickCommand (from Surface)")
    parser.add_argument("--sub-topic", default="joystick",
                         help="Topic to subscribe to for JoystickCommand")
    parser.add_argument("--pub-address", default="tcp://127.0.0.1:5559",
                         help="ZMQ address to bind for republishing as thrust_command")
    parser.add_argument("--pub-topic", default="thrust_command",
                         help="Topic to publish the repackaged command on")
    parser.add_argument("--rate-hz", type=float, default=DEFAULT_RATE_HZ,
                         help="Fixed rate to republish the latest command at")
    args = parser.parse_args()

    latest_command = telemetry_pb2.JoystickCommand()
    publisher = Publisher(address=args.pub_address, topic=args.pub_topic)

    def _controller_input(msg: "telemetry_pb2.JoystickCommand") -> None:
        """
        Subscriber callback - mirrors X18 ROV_main.py's _controller_input().
        Just stores the latest command; publishing happens separately in
        on_loop(), on its own fixed-rate schedule.
        """
        nonlocal latest_command
        latest_command = msg

    def on_loop() -> None:
        """
        Repackage the current JoystickCommand into a ThrustCommand and
        publish it - mirrors X18 ROV_main.py's on_loop(), called by a ROS2
        timer there. Here it's called once per iteration of main()'s loop
        instead, since ZMQ's Subscriber/Publisher wrappers don't have
        ROS2's built-in timer/callback scheduler to register with.
        """
        thrust_command = telemetry_pb2.ThrustCommand()
        thrust_command.timestamp_us = latest_command.timestamp_us
        thrust_command.forward = latest_command.forward
        thrust_command.strafe = latest_command.strafe
        thrust_command.vertical = latest_command.vertical
        thrust_command.pitch = latest_command.pitch
        thrust_command.roll = latest_command.roll
        thrust_command.yaw = latest_command.yaw
        thrust_command.is_fine = latest_command.is_fine
        thrust_command.is_pool_centric = latest_command.is_pool_centric
        publisher.publish(thrust_command)

    subscriber = Subscriber(
        address=args.sub_address,
        topic=args.sub_topic,
        message_type=telemetry_pb2.JoystickCommand,
        callback=_controller_input,
    )

    period_s = 1.0 / args.rate_hz
    print(f"[ROV Main] Subscribed to {args.sub_address} (topic='{args.sub_topic}'). "
          f"Publishing on {args.pub_address} (topic='{args.pub_topic}') at {args.rate_hz} Hz. "
          f"Press Ctrl+C to stop.", flush=True)

    try:
        while not quitEvent.is_set():
            # Drain to the latest available JoystickCommand, same pattern as
            # the IMU->PID discussion: don't let unread messages queue up and
            # introduce lag - always act on the freshest input available.
            while subscriber.socket.poll(0):
                subscriber.spin_once(timeout_ms=0)

            on_loop()
            time.sleep(period_s)
    finally:
        subscriber.close()
        publisher.close()


if __name__ == "__main__":
    main()
