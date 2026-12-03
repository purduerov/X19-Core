#!/usr/bin/env python3
"""Forward ZMQ thruster commands to the SPI controller."""

from __future__ import annotations

import logging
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


def build_thruster_frame(
    values: Sequence[int],
    message_id: int,
    message_type: int = THRUSTER_MESSAGE_TYPE,
) -> bytes:
    pwm_values = _validate_pwm_values(values)
    if not 0 <= message_id <= 0xF:
        raise ValueError("SPI message ID must fit in four bits")
    if not 0 <= message_type <= 0xF:
        raise ValueError("SPI message type must fit in four bits")

    payload = bytes(((message_id << 4) | message_type, *pwm_values))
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

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    stop_event = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())

    spi_handle = lgpio.spi_open(SPI_DEVICE, SPI_CHANNEL, SPI_BAUD, SPI_FLAGS)
    if spi_handle < 0:
        raise RuntimeError(f"Could not open SPI device/channel: {spi_handle}")

    message_id = 0

    def on_thruster_command(message: telemetry_pb2.ThrusterCommand) -> None:
        nonlocal message_id
        try:
            pwm_values = map_thrusters_to_spi(list(message.thrusters))
        except ValueError as error:
            logging.warning("Ignoring invalid ThrusterCommand: %s", error)
            return

        frame = build_thruster_frame(pwm_values, message_id)
        _, rx_buffer = lgpio.spi_xfer(spi_handle, frame)
        message_id = (message_id + 1) & 0xF

        response = decode_thruster_response(rx_buffer)
        if response is not None:
            response_publisher.publish(
                telemetry_pb2.ThrusterCommand(
                    timestamp_us=time.time_ns() // 1_000,
                    thrusters=response,
                )
            )

    try:
        with (
            Subscriber(
                address=COMMAND_ADDRESS,
                topic=COMMAND_TOPIC,
                message_type=telemetry_pb2.ThrusterCommand,
                callback=on_thruster_command,
            ) as subscriber,
            Publisher(address=RESPONSE_ADDRESS, topic=RESPONSE_TOPIC) as response_publisher,
        ):
            logging.info("Listening on %s (%s)", COMMAND_ADDRESS, COMMAND_TOPIC)
            while not stop_event.is_set():
                subscriber.spin_once(timeout_ms=100)
    finally:
        try:
            lgpio.spi_xfer(
                spi_handle,
                build_thruster_frame(
                    (NEUTRAL_PWM,) * THRUSTER_COUNT,
                    message_id,
                    message_type=0,
                ),
            )
        finally:
            lgpio.spi_close(spi_handle)


if __name__ == "__main__":
    main()
