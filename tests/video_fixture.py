"""Generate a small, playable, silent WebM for the local right-click menu tests."""
import re
import subprocess


def make_video():
    return subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=teal:s=320x180:r=5",
        "-t", "1", "-c:v", "libvpx", "-an", "-f", "webm", "pipe:1"
    ], stdout=subprocess.PIPE, timeout=15, check=True).stdout


def serve_video(handler):
    if handler.path != "/manual.webm":
        return False
    data = handler.server.video
    begin, end = 0, len(data) - 1
    requested = re.fullmatch(r"bytes=(\d+)-(\d*)", handler.headers.get("Range", ""))
    if requested:
        begin = int(requested[1])
        if requested[2]:
            end = min(end, int(requested[2]))
        if begin > end:
            handler.send_error(416)
            return True
    handler.send_response(206 if requested else 200)
    handler.send_header("Content-Type", "video/webm")
    handler.send_header("Content-Length", str(end - begin + 1))
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("ETag", '"clip-v1"')
    if requested:
        handler.send_header("Content-Range", f"bytes {begin}-{end}/{len(data)}")
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(data[begin:end+1])
    return True
