# Pocket Player

A Raspberry Pi 5 music player controlled from a mobile browser. The Pi plays local audio through Bluetooth headphones; the phone is only the remote control.

The controller loads the music library as a playback queue and includes
automatic next-song playback, previous/next controls, shuffle, and repeat-off,
repeat-all, and repeat-one modes.

## Hardware

- Raspberry Pi 5 with Raspberry Pi OS
- Bluetooth headphones
- 0.96-inch 128x64 I2C OLED using SSD1306 or SH1106
- Phone and Pi connected to the same Wi-Fi network

## Install on the Pi

```bash
sudo apt update
sudo apt install -y mpv python3-venv
git clone <your-repository-url> ~/pocket-player
cd ~/pocket-player
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p ~/Music
```

Copy MP3 files into `~/Music`. Pair the headphones from the Raspberry Pi desktop Bluetooth menu, select them as the audio output, and test with `mpv ~/Music/song.mp3`.

For a quick test:

```bash
MUSIC_DIR="$HOME/Music" .venv/bin/python app.py
```

On the phone, visit `http://raspberrypi.local:5000`. Use **Add to Home Screen** to make it behave like an app.

## Start automatically

The included user service automatically uses your home directory and runs in
the same audio session as your Bluetooth headphones.

```bash
mkdir -p ~/.config/systemd/user
cp pocket-player.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now pocket-player
```

## OLED display

The display defaults to an SSD1306 at I2C address `0x3C`. Connect it with the
Pi powered off:

| OLED | Raspberry Pi 5 |
| --- | --- |
| VCC | 3.3V (pin 1) |
| GND | Ground (pin 6) |
| SDA | GPIO 2 / SDA (pin 3) |
| SCL | GPIO 3 / SCL (pin 5) |

Enable I2C with `sudo raspi-config` under **Interface Options > I2C**, then
install and start the OLED service:

```bash
sudo usermod -aG i2c "$USER"
mkdir -p ~/.config/systemd/user
cp pocket-player-oled.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now pocket-player-oled
```

If the display is an SH1106, change this line in `pocket-player-oled.service`:

```ini
Environment=OLED_DRIVER=sh1106
```

Then run `systemctl --user daemon-reload` and restart the OLED service with
`systemctl --user restart pocket-player-oled`. Log out and back in after the
first `usermod` command so the I2C group membership takes effect. If the
screen stays blank, `sudo apt install -y i2c-tools` followed by `i2cdetect -y 1`
will reveal whether its address is `0x3C` or `0x3D`; update `OLED_ADDRESS` to
match. The display shows the current title, artist, playback progress, state,
elapsed time, and volume.

## Security note

This first version is intended for a trusted home Wi-Fi network. It has no login and should not be exposed directly to the internet.
