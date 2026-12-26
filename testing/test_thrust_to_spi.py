import unittest

from src.python.thrust.thrust_to_spi import (
    build_thruster_frame,
    crc32_mpeg2,
    decode_thruster_response,
    map_thrusters_to_spi,
)


class ThrusterSpiCodecTests(unittest.TestCase):
    def test_crc32_mpeg2_check_value(self):
        self.assertEqual(crc32_mpeg2(b"123456789"), 0x0376E6E7)

    def test_frame_includes_header_values_and_crc(self):
        values = (10, 20, 30, 40, 50, 60)
        frame = build_thruster_frame(values, message_id=3)

        self.assertEqual(frame[:7], bytes((0x3F, *values)))
        self.assertEqual(
            int.from_bytes(frame[7:], byteorder="big"),
            crc32_mpeg2(frame[:7]),
        )

    def test_shutdown_message_uses_kill_type(self):
        frame = build_thruster_frame((127,) * 6, message_id=4, message_type=0)

        self.assertEqual(frame[0], 0x40)

    def test_mapping_preserves_spi_channel_order(self):
        self.assertEqual(
            map_thrusters_to_spi((10, 20, 30, 40, 50, 60)),
            (30, 60, 50, 10, 20, 40),
        )

    def test_mapping_rejects_wrong_count_and_out_of_range_values(self):
        with self.assertRaises(ValueError):
            map_thrusters_to_spi((127,) * 5)
        with self.assertRaises(ValueError):
            map_thrusters_to_spi((127, 127, 127, 127, 127, 256))

    def test_response_requires_valid_length_and_crc(self):
        values = (127,) * 6
        frame = build_thruster_frame(values, message_id=0)
        corrupted_frame = bytearray(frame)
        corrupted_frame[1] ^= 1

        self.assertEqual(decode_thruster_response(frame), values)
        self.assertIsNone(decode_thruster_response(frame[:-1]))
        self.assertIsNone(decode_thruster_response(corrupted_frame))


if __name__ == "__main__":
    unittest.main()
