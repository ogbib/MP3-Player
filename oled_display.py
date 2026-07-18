"""128x64 I2C OLED companion display for Pocket Player.

Defaults to an SSD1306 at address 0x3C. Set OLED_DRIVER=sh1106 for the
common SH1106 variant.
"""

from __future__ import annotations

import os
import time
from urllib.request import urlopen
import json

from luma.core.interface.serial import i2c
from luma.core.render import canvas
from luma.oled.device import sh1106, ssd1306


API_URL = os.environ.get("PLAYER_API", "http://127.0.0.1:5000")
DRIVER = os.environ.get("OLED_DRIVER", "ssd1306").lower()
ADDRESS = int(os.environ.get("OLED_ADDRESS", "0x3c"), 0)
I2C_PORT = int(os.environ.get("OLED_I2C_PORT", "1"))


def get_json(path: str) -> dict:
    with urlopen(f"{API_URL}{path}", timeout=2) as response:
        return json.load(response)


def truncate(draw, text: str, width: int) -> str:
    text = str(text or "")
    while text and draw.textbbox((0, 0), text)[2] > width:
        text = text[:-1]
    return text


def make_device():
    serial = i2c(port=I2C_PORT, address=ADDRESS)
    drivers = {"ssd1306": ssd1306, "sh1106": sh1106}
    if DRIVER not in drivers:
        raise ValueError("OLED_DRIVER must be 'ssd1306' or 'sh1106'")
    return drivers[DRIVER](serial, width=128, height=64, rotate=0)


def main() -> None:
    device = make_device()
    while True:
        try:
            status = get_json("/api/status")
            library = get_json("/api/tracks").get("tracks", [])
            track = next((item for item in library if item["id"] == status.get("trackId")), None)
            with canvas(device) as draw:
                if track:
                    marker = ">" if status.get("playing") else "||"
                    draw.text((0, 0), f"{marker} {truncate(draw, track['title'], 108)}", fill="white")
                    draw.text((0, 15), truncate(draw, track.get("artist", ""), 126), fill="white")
                    duration = max(float(status.get("duration") or 0), 1)
                    position = min(float(status.get("position") or 0), duration)
                    draw.rectangle((0, 36, 127, 43), outline="white")
                    draw.rectangle((1, 37, int(126 * position / duration), 42), fill="white")
                    draw.text((0, 50), f"{int(position)//60}:{int(position)%60:02d}", fill="white")
                    draw.text((88, 50), f"VOL {int(status.get('volume') or 0)}", fill="white")
                else:
                    draw.text((20, 15), "POCKET PLAYER", fill="white")
                    draw.text((29, 34), "Ready to play", fill="white")
        except Exception:
            with canvas(device) as draw:
                draw.text((14, 20), "Player offline", fill="white")
                draw.text((20, 38), "Retrying...", fill="white")
        time.sleep(1)


if __name__ == "__main__":
    main()
