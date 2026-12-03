#!/usr/bin/env python3

import sys
import time
import argparse
import subprocess


def main():
    parser = argparse.ArgumentParser(description="ROV Camera RTSP Streamer Node")
    parser.add_argument("--ip", required=True, help="Surface Go2RTC IP address")
    parser.add_argument("--device", default="/dev/video0", help="V4L2 Video Device Path")
    parser.add_argument("--camera-number", type=int, default=1, help="Camera Index (1-4)")
    args = parser.parse_args()

    ip_address = args.ip
    dev_name = args.device
    camera_num = args.camera_number

    rtsp_url = f"rtsp://{ip_address}:8554/camera_{camera_num}"
    log_path = f"/tmp/ffmpeg_camera_{camera_num}.log"

    print(
        f"🎥 [Camera Node] Starting stream for camera {camera_num} "
        f"on {dev_name} → {rtsp_url}",
        flush=True
    )

    while True:
        process = None

        try:
            command = [
                "ffmpeg",
                "-loglevel", "verbose",
                "-stats",
                "-f", "v4l2",
                "-i", dev_name,
                "-c:v", "copy",
                "-f", "rtsp",
                "-rtsp_transport", "tcp",
                rtsp_url
            ]

            print(f"[Camera Node] FFmpeg logs: {log_path}", flush=True)

            with open(log_path, "a", buffering=1) as log_file:

                process = subprocess.Popen(
                    command,
                    stdout=log_file,
                    stderr=subprocess.STDOUT
                )

                print(
                    f"[Camera Node] FFmpeg PID: {process.pid}",
                    flush=True
                )

                retcode = process.wait()

            print(
                f"⚠️ [Camera Node] FFmpeg exited with code {retcode}. "
                "Restarting in 3 seconds...",
                flush=True
            )

            time.sleep(3)

        except KeyboardInterrupt:
            print("\n🛑 [Camera Node] Stopping camera stream...", flush=True)

            if process is not None and process.poll() is None:
                process.terminate()

                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

            break

        except Exception as e:
            print(
                f"❌ [Camera Node] Unexpected error: {e}. "
                "Restarting in 5 seconds...",
                flush=True
            )

            if process is not None and process.poll() is None:
                process.terminate()
                process.wait()

            time.sleep(5)


if __name__ == "__main__":
    main()
