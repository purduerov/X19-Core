import argparse
import os
import select
import sys
import time

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.python.messaging import Publisher
from src.protocols.python import telemetry_pb2

PUBLISH_RATE_HZ = 50
PUBLISH_PERIOD_S = 1.0 / PUBLISH_RATE_HZ
NEUTRAL_PWM = 127
THRUSTER_COUNT = 6


def publish_joystick() -> None:
    publisher = Publisher(address="tcp://127.0.0.1:5558", topic="joystick")
    try:
        while True:
            publisher.publish(
                telemetry_pb2.JoystickCommand(
                    timestamp_us=time.time_ns() // 1_000,
                    forward=0.2,
                    yaw=-0.1,
                    is_fine=0,
                )
            )
            time.sleep(PUBLISH_PERIOD_S)
    finally:
        publisher.close()


def parse_thruster_values(text: str) -> tuple[int, ...]:
    values = tuple(int(value) for value in text.replace(",", " ").split())
    if len(values) != THRUSTER_COUNT:
        raise ValueError(f"Enter exactly {THRUSTER_COUNT} PWM values")
    if any(not 0 <= value <= 255 for value in values):
        raise ValueError("PWM values must be between 0 and 255")
    return values


def publish_thrusters() -> None:
    publisher = Publisher(address="tcp://127.0.0.1:5560", topic="final_thrust")
    values = (NEUTRAL_PWM,) * THRUSTER_COUNT
    next_publish_at = time.monotonic()

    print("Direct ThrusterCommand test: publishing to final_thrust at 50 Hz.")
    print("Enter six PWM values (0-255, 127=neutral); commas or spaces are OK.")
    print("Examples: one channel: 150 127 127 127 127 127 | neutral: n | quit: q")
    print("Values are in ThrusterCommand order; SPI channels use indices 2,5,4,0,1,3.")

    try:
        while True:
            timeout = max(0.0, next_publish_at - time.monotonic())
            readable, _, _ = select.select([sys.stdin], [], [], timeout)
            if readable:
                raw_line = sys.stdin.readline()
                if not raw_line:
                    break
                line = raw_line.strip().lower()
                if line in {"q", "quit"}:
                    break
                elif line in {"n", "neutral"}:
                    values = (NEUTRAL_PWM,) * THRUSTER_COUNT
                    print(f"PWM: {values}", flush=True)
                elif line:
                    try:
                        values = parse_thruster_values(line)
                    except ValueError as error:
                        print(f"{error}; current PWM remains {values}", flush=True)
                    else:
                        print(f"PWM: {values}", flush=True)

            now = time.monotonic()
            if now >= next_publish_at:
                publisher.publish(
                    telemetry_pb2.ThrusterCommand(
                        timestamp_us=time.time_ns() // 1_000,
                        thrusters=values,
                    )
                )
                next_publish_at = now + PUBLISH_PERIOD_S
    finally:
        neutral = telemetry_pb2.ThrusterCommand(
            timestamp_us=time.time_ns() // 1_000,
            thrusters=(NEUTRAL_PWM,) * THRUSTER_COUNT,
        )
        for _ in range(10):
            publisher.publish(neutral)
            time.sleep(PUBLISH_PERIOD_S)
        publisher.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish ROV test commands.")
    parser.add_argument(
        "--mode",
        choices=("joystick", "thrusters"),
        default="joystick",
        help="Send joystick input through the mixer, or raw ThrusterCommand PWM values",
    )
    args = parser.parse_args()

    if args.mode == "thrusters":
        publish_thrusters()
    else:
        publish_joystick()


if __name__ == "__main__":
    main()