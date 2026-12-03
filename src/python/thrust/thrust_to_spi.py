#!/usr/bin/env python3
"""Forward ThrusterCommand PWM values to the ROV's SPI thruster controller."""

from __future__ import annotations

import logging
import math
import signal
import threading
import time
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.python import telemetry_pb2

COMMAND_ADDRESS = "tcp://127.0.0.1:5560"
COMMAND_TOPIC = "final_thrust"
RESPONSE_ADDRESS = "tcp://127.0.0.1:5561"
RESPONSE_TOPIC = "thrust_response"

SPI_DEVICE = 0
SPI_CHANNEL = 0
SPI_BAUD = 100_000
SPI_FLAGS = 0
SPI_RATE_HZ = 50
COMMAND_TIMEOUT_S = 0.25

THRUSTER_COUNT = 6
NEUTRAL_PWM = 127
THRUSTER_MESSAGE_TYPE = 0xF
SPI_THRUSTER_ORDER = (2, 5, 4, 0, 1, 3)
FRAME_SIZE = 1 + THRUSTER_COUNT + 4
CRC32_MPEG2_POLYNOMIAL = 0x04C11DB7
UINT32_MASK = 0xFFFFFFFF


def _validate_pwm_values(values: Sequence[int]) -> tuple[int, ...]:
    pwm_values = tuple(values)
    if len(pwm_values) != THRUSTER_COUNT:
        raise ValueError(f"Expected {THRUSTER_COUNT} thruster values, got {len(pwm_values)}")
    if any(not 0 <= value <= 255 for value in pwm_values):
        raise ValueError("Thruster PWM values must be between 0 and 255")
    return pwm_values


def map_thrusters_to_spi(values: Sequence[int]) -> tuple[int, ...]:
    """Keep the existing mapping from thrust_control order to SPI channel order."""
    pwm_values = _validate_pwm_values(values)
    return tuple(pwm_values[index] for index in SPI_THRUSTER_ORDER)


def crc32_mpeg2(data: Sequence[int]) -> int:
    crc = UINT32_MASK
    for value in data:
        crc ^= value << 24
        for _ in range(8):
            if crc & 0x80000000:
                crc = ((crc << 1) ^ CRC32_MPEG2_POLYNOMIAL) & UINT32_MASK
            else:
                crc = (crc << 1) & UINT32_MASK
    return crc


def build_thruster_frame(values: Sequence[int], message_id: int) -> bytes:
    pwm_values = _validate_pwm_values(values)
    if not 0 <= message_id <= 0xF:
        raise ValueError("SPI message ID must fit in four bits")

    payload = bytes(((message_id << 4) | THRUSTER_MESSAGE_TYPE, *pwm_values))
    checksum = crc32_mpeg2(payload)
    return payload + checksum.to_bytes(4, byteorder="big")


def decode_thruster_response(response: Sequence[int]) -> tuple[int, ...] | None:
    if len(response) != FRAME_SIZE:
        return None

    frame = bytes(response)
    payload = frame[:-4]
    received_crc = int.from_bytes(frame[-4:], byteorder="big")
    if crc32_mpeg2(payload) != received_crc:
        return None

    return tuple(payload[1:])


def main() -> None:
    import lgpio
    from src.python.messaging import Publisher, Subscriber
    from src.protocols.python import telemetry_pb2

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    stop_event = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())

    spi_handle = lgpio.spi_open(SPI_DEVICE, SPI_CHANNEL, SPI_BAUD, SPI_FLAGS)
    if spi_handle < 0:
        raise RuntimeError(f"Could not open SPI device/channel: {spi_handle}")

    latest_pwm = (NEUTRAL_PWM,) * THRUSTER_COUNT
    last_command_at: float | None = None
    message_id = 0
    consecutive_bad_responses = 0

    def receive_command(message: telemetry_pb2.ThrusterCommand) -> None:
        nonlocal latest_pwm, last_command_at
        try:
            latest_pwm = map_thrusters_to_spi(list(message.thrusters))
        except ValueError as error:
            logging.warning("Ignoring invalid ThrusterCommand: %s", error)
            return

        last_command_at = time.monotonic()

    try:
        with (
            Subscriber(
                address=COMMAND_ADDRESS,
                topic=COMMAND_TOPIC,
                message_type=telemetry_pb2.ThrusterCommand,
                callback=receive_command,
            ) as subscriber,
            Publisher(address=RESPONSE_ADDRESS, topic=RESPONSE_TOPIC) as response_publisher,
        ):
            logging.info(
                "Listening on %s (%s); sending SPI frames at %d Hz",
                COMMAND_ADDRESS,
                COMMAND_TOPIC,
                SPI_RATE_HZ,
            )

            period_s = 1.0 / SPI_RATE_HZ
            next_send_at = time.monotonic()
            stale_warning_shown = False

            while not stop_event.is_set():
                remaining_s = max(0.0, next_send_at - time.monotonic())
                subscriber.spin_once(timeout_ms=math.ceil(remaining_s * 1000))

                now = time.monotonic()
                if now < next_send_at:
                    continue

                command_is_stale = (
                    last_command_at is not None
                    and now - last_command_at > COMMAND_TIMEOUT_S
                )
                if command_is_stale:
                    pwm_values = (NEUTRAL_PWM,) * THRUSTER_COUNT
                    if not stale_warning_shown:
                        logging.warning(
                            "ThrusterCommand timed out; sending neutral PWM values"
                        )
                        stale_warning_shown = True
                else:
                    pwm_values = latest_pwm
                    if stale_warning_shown:
                        logging.info("ThrusterCommand stream resumed")
                        stale_warning_shown = False

                frame = build_thruster_frame(pwm_values, message_id)
                transferred, rx_buffer = lgpio.spi_xfer(spi_handle, frame)
                response = None
                if transferred == FRAME_SIZE:
                    response = decode_thruster_response(rx_buffer)

                if response is None:
                    consecutive_bad_responses += 1
                    if consecutive_bad_responses == 1 or (
                        consecutive_bad_responses % SPI_RATE_HZ == 0
                    ):
                        logging.warning(
                            "No valid SPI response for %d consecutive transfers",
                            consecutive_bad_responses,
                        )
                else:
                    if consecutive_bad_responses:
                        logging.info(
                            "SPI responses recovered after %d missed transfers",
                            consecutive_bad_responses,
                        )
                        consecutive_bad_responses = 0

                    response_message = telemetry_pb2.ThrusterCommand(
                        timestamp_us=time.time_ns() // 1_000,
                        thrusters=response,
                    )
                    response_publisher.publish(response_message)

                message_id = (message_id + 1) & 0xF
                next_send_at += period_s
                finished_at = time.monotonic()
                if next_send_at <= finished_at:
                    next_send_at = finished_at + period_s
    finally:
        try:
            neutral_frame = build_thruster_frame(
                (NEUTRAL_PWM,) * THRUSTER_COUNT,
                message_id,
            )
            lgpio.spi_xfer(spi_handle, neutral_frame)
        finally:
            lgpio.spi_close(spi_handle)


if __name__ == "__main__":
    main()
