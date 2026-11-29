# Author: Claude Opus 5.5 (Bubba sub-agent)
# Date: 29-November-2026
# PURPOSE: Tests for the s7-cam rolling-buffer capture (frame_buffer.py) and
#          the orchestrator glue that judges from it (_take_buffered_frames,
#          _hunt_capture), plus a regression test for the SQLite handle leak
#          fixed in the same release (v2.81.0).
#
#          Capture is exercised against a REAL local HTTP server that speaks
#          IP Webcam's multipart /video format and /shot.jpg, so the thread,
#          the MJPEG framing, reconnect handling and the fallback burst all run
#          over real sockets. Frames are synthetic JPEGs encoded with cv2, so
#          nothing depends on archive files that retention will delete.
#
#          Covers: buffer bound by count and by age; frames_since ordering;
#          wait_for_frame_after across threads; even sub-sampling; MJPEG parts
#          split across arbitrary chunk boundaries, a JPEG carrying an embedded
#          thumbnail (its own SOI/EOI pair), the no-Content-Length fallback and
#          oversize-part resync; ContinuousCapture in mjpeg and shot modes;
#          the judge picking the one crisp close-up out of a run of soft
#          frames; the burst fallback when the buffer has nothing fresh; the
#          picker preferring a bird at the lens over a distant one; and every
#          SQLite connection in store/retention closed after use; and
#          (v2.81.1) the buffer picker passing over a frame the focus check
#          would demote, with the focus judge's static map left untouched.
#
#          Runs as a plain script, the package convention (no pytest):
#            venv/bin/python -m tools.pipeline.test_frame_buffer
# SRP/DRY check: Pass — tests only; reuses the production gates, presence
#                result type and frame_selector rather than re-implementing.

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.pipeline import orchestrator  # noqa: E402
from tools.pipeline.frame_buffer import (  # noqa: E402
    ContinuousCapture, RollingFrameBuffer, iter_mjpeg_parts, sample_evenly,
)
from tools.pipeline.frame_selector import Candidate, select_best  # noqa: E402
from tools.pipeline.presence import Box, PresenceResult  # noqa: E402

HEIGHT, WIDTH = 640, 360  # portrait, small so the tests stay quick


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _texture(seed: int) -> np.ndarray:
    """Hard-edged random blocks: mid exposure, lots of crisp edges."""
    rng = np.random.default_rng(seed)
    blocks = rng.integers(40, 215, size=(HEIGHT // 8, WIDTH // 8, 3), dtype=np.uint8)
    return cv2.resize(blocks, (WIDTH, HEIGHT), interpolation=cv2.INTER_NEAREST)


def _jpeg(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    assert ok
    return bytes(buf)


def _crisp(seed: int) -> bytes:
    return _jpeg(_texture(seed))


def _soft(seed: int) -> bytes:
    return _jpeg(cv2.GaussianBlur(_texture(seed), (0, 0), 0.8))


def _laplacian(jpeg: bytes) -> float:
    gray = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _multipart(parts: list[bytes], with_length: bool = True) -> bytes:
    out = bytearray()
    for p in parts:
        out += b"\r\n--testboundary\r\nContent-Type: image/jpeg\r\n"
        if with_length:
            out += f"Content-Length: {len(p)}\r\n".encode()
        out += b"\r\n" + p
    return bytes(out)


def _chunked(data: bytes, size: int) -> list[bytes]:
    return [data[i:i + size] for i in range(0, len(data), size)]


class _PhoneServer:
    """Minimal IP Webcam stand-in on 127.0.0.1: /video streams `stream_frames`
    once then holds the connection open; /shot.jpg and /photo.jpg return
    `shot_frame`; /focus answers 200."""

    def __init__(self, stream_frames: list[bytes], shot_frame: bytes,
                 frame_interval: float = 0.02, loop: bool = False) -> None:
        self.stream_frames = stream_frames
        self.shot_frame = shot_frame
        self.frame_interval = frame_interval
        self.loop = loop
        self.video_connections = 0
        self.shot_requests = 0
        self.settings_requests: list[str] = []
        self._closing = threading.Event()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # keep test output clean
                pass

            def do_GET(self):
                if self.path == "/video":
                    owner.video_connections += 1
                    self.send_response(200)
                    self.send_header("Content-Type",
                                     "multipart/x-mixed-replace;boundary=testboundary")
                    self.end_headers()
                    try:
                        while True:
                            for f in owner.stream_frames:
                                self.wfile.write(_multipart([f]))
                                self.wfile.flush()
                                time.sleep(owner.frame_interval)
                            if not owner.loop:
                                break
                        owner._closing.wait(timeout=30)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    return
                if self.path in ("/shot.jpg", "/photo.jpg"):
                    owner.shot_requests += 1
                    body = owner.shot_frame
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path.startswith("/settings/"):
                    owner.settings_requests.append(self.path)
                    self.send_response(200)
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"ok")
                    return
                if self.path == "/focus":
                    self.send_response(200)
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"ok")
                    return
                self.send_response(404)
                self.end_headers()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._closing.set()
        self.httpd.shutdown()
        self.httpd.server_close()


def _wait_until(pred, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return pred()


_GLOBAL_CFG = {"std_dev_floor": 5.0, "exposure_p50_floor": 25.0,
               "exposure_p50_ceiling": 230.0, "exposure_std_floor": 15.0}


def _camera_cfg(base: str) -> dict:
    return {
        "capture_method": "ip_webcam", "ip_webcam_base": base,
        "trigger_focus": False, "focus_wait": 0.0, "force_portrait": True,
        "laplacian_floor": 60.0,
        "hunt": {
            "enabled": True, "burst_size": 3, "shot_path": "/shot.jpg",
            "presence": {"enabled": False},
            "rolling_buffer": {"enabled": True, "wait_seconds": 0.5,
                               "max_candidates": 8},
        },
    }


# ---------------------------------------------------------------------------
# RollingFrameBuffer
# ---------------------------------------------------------------------------

def test_buffer_is_bounded_by_count_and_keeps_newest():
    buf = RollingFrameBuffer(max_frames=3, max_age_seconds=60, clock=_Clock())
    for i in range(5):
        buf.push(bytes([0xFF, 0xD8, i]))
    frames = buf.frames_since(0)
    assert [f.seq for f in frames] == [3, 4, 5]
    assert len(buf) == 3 and buf.latest_seq == 5 and buf.total_pushed == 5


def test_buffer_drops_frames_older_than_max_age():
    clock = _Clock()
    buf = RollingFrameBuffer(max_frames=10, max_age_seconds=5, clock=clock)
    buf.push(b"\xff\xd8a")
    clock.now += 3
    buf.push(b"\xff\xd8b")
    clock.now += 3  # first frame is now 6 s old
    assert [f.jpeg_bytes for f in buf.frames_since(0)] == [b"\xff\xd8b"]
    clock.now += 10
    assert buf.frames_since(0) == [] and len(buf) == 0


def test_frames_since_returns_only_unseen_frames_in_order():
    buf = RollingFrameBuffer(max_frames=10, max_age_seconds=60, clock=_Clock())
    for i in range(4):
        buf.push(bytes([0xFF, 0xD8, i]))
    assert [f.seq for f in buf.frames_since(2)] == [3, 4]
    assert buf.frames_since(4) == []


def test_wait_for_frame_after_wakes_on_push_from_another_thread():
    buf = RollingFrameBuffer(max_frames=4, max_age_seconds=60)
    assert not buf.wait_for_frame_after(0, timeout=0.05)
    threading.Timer(0.1, lambda: buf.push(b"\xff\xd8x")).start()
    t0 = time.monotonic()
    assert buf.wait_for_frame_after(0, timeout=3.0)
    assert time.monotonic() - t0 < 2.0


def test_buffer_rejects_nonsense_bounds():
    for kwargs in ({"max_frames": 0}, {"max_age_seconds": 0}):
        try:
            RollingFrameBuffer(**kwargs)
        except ValueError:
            continue
        raise AssertionError(f"accepted {kwargs}")


def test_sample_evenly_keeps_first_and_last():
    items = list(range(20))
    picked = sample_evenly(items, 5)
    assert picked[0] == 0 and picked[-1] == 19 and len(picked) == 5
    assert picked == sorted(picked)
    assert sample_evenly(items[:3], 8) == [0, 1, 2]
    assert sample_evenly(items, 1) == [19]
    assert sample_evenly(items, 0) == []


# ---------------------------------------------------------------------------
# MJPEG framing
# ---------------------------------------------------------------------------

def test_mjpeg_parts_split_across_any_chunk_size():
    parts = [_crisp(1), _soft(2), _crisp(3)]
    stream = _multipart(parts)
    for size in (1, 7, 4096, 65536, len(stream)):
        got = list(iter_mjpeg_parts(_chunked(stream, size)))
        assert got == parts, f"chunk size {size}"


def test_mjpeg_content_length_survives_embedded_thumbnail():
    """A JPEG whose body contains a second SOI/EOI pair (an EXIF thumbnail)
    must come out whole, not cut at the thumbnail's EOI."""
    outer = _crisp(4)
    thumb = _jpeg(np.full((16, 16, 3), 128, np.uint8))
    tricky = outer[:2] + thumb + outer[2:]
    got = list(iter_mjpeg_parts(_chunked(_multipart([tricky, outer]), 1000)))
    assert got == [tricky, outer]


def test_mjpeg_without_content_length_falls_back_to_markers():
    parts = [_crisp(5), _crisp(6)]
    got = list(iter_mjpeg_parts(_chunked(_multipart(parts, with_length=False), 333)))
    assert got == parts


def test_mjpeg_oversize_part_is_skipped_and_parsing_resyncs():
    small = _crisp(7)
    big_header = b"\r\n--testboundary\r\nContent-Type: image/jpeg\r\nContent-Length: 999999999\r\n\r\n"
    stream = big_header + _multipart([small])
    got = list(iter_mjpeg_parts(_chunked(stream, 512), max_part_bytes=1_000_000))
    assert got == [small]


# ---------------------------------------------------------------------------
# ContinuousCapture over real sockets
# ---------------------------------------------------------------------------

def test_continuous_capture_mjpeg_fills_buffer():
    frames = [_crisp(10 + i) for i in range(6)]
    server = _PhoneServer(frames, shot_frame=frames[0])
    stop = threading.Event()
    buf = RollingFrameBuffer(max_frames=24, max_age_seconds=60)
    cap = ContinuousCapture("test-cam", server.base, buf, stop,
                            stats_interval_seconds=0.05)
    cap.start()
    try:
        assert _wait_until(lambda: buf.latest_seq >= 6)
        assert [f.jpeg_bytes for f in buf.frames_since(0)] == frames
        assert server.video_connections == 1 and cap.reconnects == 0
    finally:
        stop.set()
        server.close()
        cap.join(timeout=5)


def test_phone_settings_are_applied_before_capture():
    """v2.82.0: configured IP Webcam settings are sent on connect."""
    frames = [_crisp(70 + i) for i in range(2)]
    server = _PhoneServer(frames, shot_frame=frames[0])
    stop = threading.Event()
    buf = RollingFrameBuffer()
    cap = ContinuousCapture("test-cam", server.base, buf, stop,
                            phone_settings={"quality": 85})
    cap.start()
    try:
        assert _wait_until(lambda: buf.latest_seq >= 2)
        assert server.settings_requests == ["/settings/quality?set=85"]
    finally:
        stop.set()
        server.close()
        cap.join(timeout=5)


def test_continuous_capture_shot_mode_polls():
    frame = _crisp(20)
    server = _PhoneServer([], shot_frame=frame)
    stop = threading.Event()
    buf = RollingFrameBuffer(max_frames=5, max_age_seconds=60)
    cap = ContinuousCapture("test-cam", server.base, buf, stop, capture_mode="shot")
    cap.start()
    try:
        assert _wait_until(lambda: buf.latest_seq >= 3)
        assert all(f.jpeg_bytes == frame for f in buf.frames_since(0))
        assert len(buf) <= 5
    finally:
        stop.set()
        cap.join(timeout=5)
        server.close()


def test_continuous_capture_survives_a_dead_phone():
    """Nothing listening: the thread logs, backs off and keeps running."""
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dead_port = s.getsockname()[1]
    stop = threading.Event()
    buf = RollingFrameBuffer()
    cap = ContinuousCapture("test-cam", f"http://127.0.0.1:{dead_port}", buf, stop,
                            connect_timeout=0.5)
    cap.start()
    try:
        assert _wait_until(lambda: cap.reconnects >= 1)
        assert cap.is_alive() and len(buf) == 0
    finally:
        stop.set()
        cap.join(timeout=5)
    assert not cap.is_alive()


def test_focus_nudge_drops_settling_frames():
    frames = [_crisp(30 + i) for i in range(5)]
    server = _PhoneServer(frames, shot_frame=frames[0], frame_interval=0.05)
    stop = threading.Event()
    buf = RollingFrameBuffer()
    cap = ContinuousCapture("test-cam", server.base, buf, stop,
                            focus_refresh_seconds=100.0, focus_settle_seconds=100.0)
    cap.start()
    try:
        # First frame lands, then the nudge fires and opens a long settle window.
        assert _wait_until(lambda: cap.dropped_settling >= 3)
        assert buf.latest_seq == 1
    finally:
        stop.set()
        server.close()
        cap.join(timeout=5)


# ---------------------------------------------------------------------------
# Orchestrator: judging from the buffer
# ---------------------------------------------------------------------------

def test_judge_picks_the_one_crisp_moment_from_the_buffer():
    """The point of the change: a sharp frame that exists for one instant
    among soft ones reaches the judge, and the judge picks it."""
    crisp = _crisp(42)
    stream = [_soft(40), _soft(41), crisp, _soft(43), _soft(44)]
    assert _laplacian(crisp) > 2 * max(_laplacian(f) for f in stream if f != crisp)
    assert min(_laplacian(f) for f in stream) > 60.0  # all clear the floor
    server = _PhoneServer(stream, shot_frame=_soft(99))
    stop = threading.Event()
    buf = RollingFrameBuffer(max_frames=24, max_age_seconds=60)
    cap = ContinuousCapture("t-judge", server.base, buf, stop)
    cfg = _camera_cfg(server.base)
    orchestrator._ROLLING_CAPTURE["t-judge"] = cap
    orchestrator._LAST_TAKEN_SEQ.pop("t-judge", None)
    cap.start()
    try:
        assert _wait_until(lambda: buf.latest_seq >= len(stream))
        out = orchestrator._hunt_capture("t-judge", cfg, _GLOBAL_CFG, cfg["hunt"])
        assert "status" not in out, out
        assert out["hunt"]["source"] == "rolling_buffer"
        assert out["hunt"]["buffer_frames"] == 5 and out["hunt"]["considered"] == 5
        assert out["jpeg_bytes"] == crisp
        assert out["hunt"]["picked"] == 2
        assert server.shot_requests == 0  # no burst was needed

        # Nothing new since that judgment: fall back to the burst, not stall.
        out2 = orchestrator._hunt_capture("t-judge", cfg, _GLOBAL_CFG, cfg["hunt"])
        assert "status" not in out2, out2
        assert out2["hunt"]["source"] == "burst_fallback"
        assert server.shot_requests == 3
    finally:
        stop.set()
        server.close()
        cap.join(timeout=5)
        orchestrator._ROLLING_CAPTURE.pop("t-judge", None)
        orchestrator._LAST_TAKEN_SEQ.pop("t-judge", None)


def test_deep_buffer_is_thinned_to_max_candidates():
    stream = [_crisp(50 + i) for i in range(20)]
    server = _PhoneServer(stream, shot_frame=stream[0], frame_interval=0.005)
    stop = threading.Event()
    buf = RollingFrameBuffer(max_frames=24, max_age_seconds=60)
    cap = ContinuousCapture("t-deep", server.base, buf, stop)
    cfg = _camera_cfg(server.base)
    cfg["hunt"]["rolling_buffer"]["max_candidates"] = 6
    cap.start()
    try:
        assert _wait_until(lambda: buf.latest_seq >= 20)
        jpegs, info = orchestrator._take_buffered_frames(
            "t-deep", cap, cfg["hunt"]["rolling_buffer"])
        assert info["buffer_frames"] == 20 and len(jpegs) == 6
        assert jpegs[0] == stream[0] and jpegs[-1] == stream[-1]
        assert orchestrator._LAST_TAKEN_SEQ["t-deep"] == 20
    finally:
        stop.set()
        server.close()
        cap.join(timeout=5)
        orchestrator._LAST_TAKEN_SEQ.pop("t-deep", None)


def _noisy_with_defocused_patch(seed: int) -> bytes:
    """Fine per-pixel noise (very high whole-frame Laplacian) with the bottom
    40% replaced by heavily defocused block texture: the frame the old picker
    would rank first on sharpness, and the focus check calls blurred."""
    rng = np.random.default_rng(seed)
    img = rng.integers(40, 215, size=(HEIGHT, WIDTH, 3), dtype=np.uint8)
    cut = int(HEIGHT * 0.6)
    img[cut:] = cv2.GaussianBlur(_texture(seed + 1), (0, 0), 4.0)[cut:]
    return _jpeg(img)


def _run_focus_pick(prefer_in_focus: bool) -> dict:
    from tools.pipeline import focus_check
    crisp, defocused = _crisp(60), _noisy_with_defocused_patch(61)
    assert _laplacian(defocused) > _laplacian(crisp)
    judge = focus_check.FocusJudge(state_path=None)
    for i in range(focus_check.WARMUP_FRAMES):
        judge.judge(cv2.imdecode(np.frombuffer(_crisp(200 + i), np.uint8), cv2.IMREAD_COLOR))
    assert judge.peek(cv2.imdecode(np.frombuffer(defocused, np.uint8), 1)).verdict == "blurred"
    assert judge.peek(cv2.imdecode(np.frombuffer(crisp, np.uint8), 1)).verdict == "sharp"
    focus_check._JUDGES["t-focus"] = judge
    server = _PhoneServer([defocused, crisp], shot_frame=crisp)
    stop = threading.Event()
    buf = RollingFrameBuffer()
    cap = ContinuousCapture("t-focus", server.base, buf, stop)
    cfg = _camera_cfg(server.base)
    cfg["focus_check"] = {"enabled": True}
    cfg["hunt"]["rolling_buffer"]["prefer_in_focus"] = prefer_in_focus
    orchestrator._ROLLING_CAPTURE["t-focus"] = cap
    orchestrator._LAST_TAKEN_SEQ.pop("t-focus", None)
    cap.start()
    try:
        assert _wait_until(lambda: buf.latest_seq >= 2)
        frames_seen_before = judge._frames_seen
        out = orchestrator._hunt_capture("t-focus", cfg, _GLOBAL_CFG, cfg["hunt"])
        assert judge._frames_seen == frames_seen_before  # peek never learns
        out["_crisp"], out["_defocused"] = crisp, defocused
        return out
    finally:
        stop.set()
        server.close()
        cap.join(timeout=5)
        orchestrator._ROLLING_CAPTURE.pop("t-focus", None)
        orchestrator._LAST_TAKEN_SEQ.pop("t-focus", None)
        focus_check._JUDGES.pop("t-focus", None)


def test_buffer_picker_prefers_frames_the_focus_check_passes():
    """v2.81.1: an out-of-focus frame that wins on raw sharpness is passed
    over for an in-focus one, because an s7 frame the focus check demotes can
    never post."""
    without = _run_focus_pick(prefer_in_focus=False)
    assert without["jpeg_bytes"] == without["_defocused"]
    with_pref = _run_focus_pick(prefer_in_focus=True)
    assert with_pref["jpeg_bytes"] == with_pref["_crisp"]
    assert with_pref["hunt"]["in_focus"] == 1 and with_pref["hunt"]["picked"] == 1
    assert with_pref["hunt"]["considered"] == 2


def test_picker_prefers_a_bird_at_the_lens_over_a_distant_one():
    """Among equally sharp buffered frames the close-up wins — dominance and
    centring from the existing frame_selector."""
    def cand(area: float, cx: float, cy: float) -> Candidate:
        pres = PresenceResult(present=True, boxes=[Box("bird", 0.8, area, cx, cy, 0.3, 0.3)])
        return Candidate(jpeg_bytes=b"", laplacian_var=1500.0, presence=pres,
                         gate_metrics={}, subject_laplacian=1500.0)
    frames = [cand(4.0, 0.8, 0.8), cand(5.0, 0.2, 0.7), cand(38.0, 0.5, 0.5),
              cand(3.0, 0.5, 0.9)]
    assert select_best(frames).index == 2


def test_rolling_capture_starts_only_for_opted_in_cameras():
    cfg = {"cameras": {
        "plain": {"enabled": True, "capture_method": "ip_webcam",
                  "ip_webcam_base": "http://127.0.0.1:9", "hunt": {"enabled": True}},
        "off": {"enabled": False, "capture_method": "ip_webcam",
                "ip_webcam_base": "http://127.0.0.1:9",
                "hunt": {"enabled": True, "rolling_buffer": {"enabled": True}}},
        "reolink": {"enabled": True, "capture_method": "reolink_snapshot",
                    "hunt": {"enabled": True, "rolling_buffer": {"enabled": True}}},
    }}
    before = dict(orchestrator._ROLLING_CAPTURE)
    orchestrator._start_rolling_capture(cfg)
    assert orchestrator._ROLLING_CAPTURE == before


# ---------------------------------------------------------------------------
# SQLite handle leak (v2.81.0)
# ---------------------------------------------------------------------------

def _open_handles(path: Path) -> int:
    out = subprocess.run(["lsof", "-p", str(os.getpid())], capture_output=True, text=True).stdout
    return sum(1 for line in out.splitlines() if str(path.resolve()) in line or str(path) in line)


def test_store_and_retention_close_their_connections():
    from tools.pipeline.store import ensure_schema, store_raw
    from tools.pipeline.retention import sweep, sweep_raw
    import gc
    gc.disable()  # the leak hid behind the cyclic GC; make it visible
    try:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "guardian.db"
            archive = Path(td) / "archive"
            for _ in range(5):
                ensure_schema(db)
                store_raw(db_path=db, archive_root=archive, camera_id="test-cam",
                          jpeg_bytes=_crisp(1),
                          gate_metrics={"std_dev": 50.0, "laplacian_var": 900.0,
                                        "exposure_p50": 120.0})
                sweep(db, archive)
                sweep_raw(db, archive, "test-cam", retention_hours=24)
            assert _open_handles(db) == 0, f"{_open_handles(db)} handles still open"
    finally:
        gc.enable()


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING)
    tests = [value for name, value in sorted(globals().items())
             if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
        print(f"ok  {test.__name__}")
    print(f"{len(tests)} passed")
