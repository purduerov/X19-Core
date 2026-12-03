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
    print(f"🎥 [Camera Node] Starting stream for camera {camera_num} on {dev_name} → {rtsp_url}", flush=True)

    while True:
        try:
            process = subprocess.run(
                    [
                        "ffmpeg",
                        "-f", "v4l2",
                        "-i", dev_name,
                        "-fflags", "nobuffer",
                        "-codec:v", "copy",
                        "-g", "10   ",
                        "-f", "rtsp",
                        rtsp_url
                    ],
                    check=True
            )
   #         command = [
    #            "ffmpeg",
     #           "-fflags", "nobuffer",
      #          "-f", "v4l2",
                #"-input_format", "h264",
                #"-video_size", "320x240",
       #         "-framerate", "10",
        #        "-i", f"{dev_name}",
               # "-codec:v", "copy",
              #  "-f", "rtsp",
             #   "-rtsp_transport", "tcp",
            #    rtsp_url
           # ]

            #process = subprocess.Popen(command)
            #retcode = process.wait()
            print(f"⚠️ [Camera Node] FFmpeg process exited with code {retcode}. Restarting in 3 seconds...", flush=True)
            #time.sleep(3)
            break

        except subprocess.CalledProcessError as e:
            print(f"FFmpeg crashed for camera {camera_num} (exit code {e.returncode}). Restarting in 3 seconds...", flush=True)
            time.sleep(3)
        except KeyboardInterrupt:
            print("\n🛑 [Camera Node] Stopping camera stream...", flush=True)
            break
        except Exception as e:
            print(f"❌ [Camera Node] Unexpected error: {e}. Restarting in 5 seconds...", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
