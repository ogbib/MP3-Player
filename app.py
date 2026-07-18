from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from mutagen import File as MutagenFile


ROOT = Path(__file__).resolve().parent
MUSIC_DIR = Path(os.environ.get("MUSIC_DIR", str(Path.home() / "Music"))).expanduser().resolve()
SOCKET_PATH = os.environ.get("MPV_SOCKET", "/tmp/pocket-player-mpv.sock")
SUPPORTED = {".mp3", ".m4a", ".aac", ".flac", ".ogg", ".wav", ".opus"}

app = Flask(__name__, static_folder="static", static_url_path="")
mpv_process: subprocess.Popen | None = None
mpv_lock = threading.Lock()
shuffle_enabled = False


def tracks() -> list[dict]:
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    result = []
    for path in sorted(MUSIC_DIR.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED:
            continue
        title, artist, album, duration = path.stem, "Unknown artist", "", 0
        try:
            audio = MutagenFile(path, easy=True)
            if audio:
                title = (audio.get("title") or [title])[0]
                artist = (audio.get("artist") or [artist])[0]
                album = (audio.get("album") or [album])[0]
                duration = round(getattr(audio.info, "length", 0))
        except Exception:
            pass
        result.append({
            "id": str(path.relative_to(MUSIC_DIR)).replace("\\", "/"),
            "title": title,
            "artist": artist,
            "album": album,
            "duration": duration,
        })
    return result


def ensure_mpv() -> None:
    global mpv_process
    with mpv_lock:
        if mpv_process and mpv_process.poll() is None:
            return
        try:
            Path(SOCKET_PATH).unlink(missing_ok=True)
            mpv_process = subprocess.Popen([
                "mpv", "--idle=yes", "--no-video", "--really-quiet",
                f"--input-ipc-server={SOCKET_PATH}", "--audio-display=no",
            ])
            for _ in range(30):
                if Path(SOCKET_PATH).exists():
                    return
                time.sleep(.1)
        except FileNotFoundError as exc:
            raise RuntimeError("mpv is not installed") from exc


def mpv(command: list, request_id: int = 1) -> dict:
    ensure_mpv()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        client.connect(SOCKET_PATH)
        client.sendall((json.dumps({"command": command, "request_id": request_id}) + "\n").encode())
        buffer = b""
        while b"\n" not in buffer:
            buffer += client.recv(8192)
        return json.loads(buffer.split(b"\n", 1)[0])


def property_value(name: str, default=None):
    try:
        response = mpv(["get_property", name])
        return response.get("data", default) if response.get("error") == "success" else default
    except (OSError, RuntimeError, TimeoutError):
        return default


@app.get("/")
def index():
    return send_from_directory(ROOT / "static", "index.html")


@app.get("/api/tracks")
def list_tracks():
    return jsonify({"tracks": tracks(), "musicDirectory": str(MUSIC_DIR)})


@app.get("/api/status")
def status():
    current_path = property_value("path", "") or ""
    current_id = ""
    try:
        current_id = str(Path(current_path).resolve().relative_to(MUSIC_DIR)).replace("\\", "/")
    except (ValueError, OSError):
        pass
    loop_file = property_value("loop-file", "no")
    loop_playlist = property_value("loop-playlist", "no")
    repeat = "one" if loop_file not in ("no", False, None) else "all" if loop_playlist not in ("no", False, None) else "off"
    return jsonify({
        "trackId": current_id,
        "playing": not bool(property_value("pause", True)),
        "position": property_value("time-pos", 0) or 0,
        "duration": property_value("duration", 0) or 0,
        "volume": property_value("volume", 70) or 0,
        "repeat": repeat,
        "shuffle": shuffle_enabled,
    })


@app.post("/api/play")
def play():
    track_id = (request.get_json(silent=True) or {}).get("trackId", "")
    candidate = (MUSIC_DIR / track_id).resolve()
    if MUSIC_DIR not in candidate.parents or not candidate.is_file() or candidate.suffix.lower() not in SUPPORTED:
        return jsonify({"error": "Track not found"}), 404
    try:
        library = tracks()
        selected_index = next((i for i, item in enumerate(library) if item["id"] == track_id), 0)
        ordered = library[selected_index:] + library[:selected_index]
        mpv(["loadfile", str(candidate), "replace"])
        for item in ordered[1:]:
            mpv(["loadfile", str((MUSIC_DIR / item["id"]).resolve()), "append"])
        if shuffle_enabled:
            mpv(["playlist-shuffle"])
        return jsonify({"ok": True})
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503


@app.post("/api/control")
def control():
    global shuffle_enabled
    body = request.get_json(silent=True) or {}
    action = body.get("action")
    commands = {
        "toggle": ["cycle", "pause"],
        "pause": ["set_property", "pause", True],
        "resume": ["set_property", "pause", False],
        "seek": ["set_property", "time-pos", max(0, float(body.get("value", 0)))],
        "volume": ["set_property", "volume", min(100, max(0, float(body.get("value", 70))))],
        "next": ["playlist-next", "force"],
        "previous": ["playlist-prev", "force"],
    }
    if action == "repeat":
        mode = body.get("value", "off")
        if mode not in {"off", "all", "one"}:
            return jsonify({"error": "Repeat must be off, all, or one"}), 400
        try:
            mpv(["set_property", "loop-file", "inf" if mode == "one" else "no"])
            mpv(["set_property", "loop-playlist", "inf" if mode == "all" else "no"])
            return jsonify({"ok": True, "repeat": mode})
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 503
    if action == "shuffle":
        shuffle_enabled = bool(body.get("value"))
        try:
            mpv(["playlist-shuffle" if shuffle_enabled else "playlist-unshuffle"])
            return jsonify({"ok": True, "shuffle": shuffle_enabled})
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 503
    if action not in commands:
        return jsonify({"error": "Unknown action"}), 400
    try:
        mpv(commands[action])
        return jsonify({"ok": True})
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503


@app.get("/manifest.webmanifest")
def manifest():
    return send_from_directory(ROOT / "static", "manifest.webmanifest")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), threaded=True)
