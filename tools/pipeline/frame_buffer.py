# Author: Claude Opus 5.5 (Bubba sub-agent; edits 29-Nov-2026 — phone_settings applied on every connect, v2.82.0)
# Date: 29-November-2026
# PURPOSE: Continuous capture into a short in-memory rolling buffer, so the
#          s7-cam judge picks its one VLM frame from EVERYTHING the phone
#          delivered since the last judgment instead of from a 3-shot burst
#          taken at one instant.
#
#          WHY (measured 29-Nov-2026, /tmp/pipeline.err.log 07:30-11:30 ET):
#          the judge ran once every ~11 s. ~3.4 s of that was the VLM, the rest
#          a /focus trigger, a 2 s focus wait and a 3-shot /shot.jpg burst.
#          Between bursts nothing was watched, so a bird that came to the lens
#          and left within a few seconds was never judged. The Boss saw those
#          moments on the live feed and they never reached Discord.
#
#          Three pieces, all used by orchestrator.py:
#
#            RollingFrameBuffer — thread-safe, bounded by frame count AND age.
#              Holds JPEG bytes in memory only; nothing touches disk. Frames
#              carry a monotonically increasing seq so the judge can ask for
#              "everything newer than what I last took".
#
#            iter_mjpeg_parts — splits IP Webcam's multipart /video stream into
#              JPEGs using each part's Content-Length header (IP Webcam sends
#              one), falling back to SOI/EOI markers only for a part without
#              it. Content-Length matters: a JPEG can carry an embedded EXIF
#              thumbnail with its own SOI/EOI pair, which naive marker
#              scanning would cut in half.
#
#            ContinuousCapture — a daemon thread that keeps one /video
#              connection open (or polls /shot.jpg in one Session with
#              capture_mode "shot") and pushes every frame into the buffer.
#              Reconnects with capped exponential backoff; closes every
#              response and session it opens (the daemon has a 256-fd soft
#              limit under launchd). It does NOT trigger autofocus by default:
#              in the 29-Nov MJPEG test, frames right after a /focus trigger
#              fell to Laplacian 227 and 751 against ~1,700-3,300 for frames
#              under plain continuous-picture focus, because a trigger starts
#              a focus sweep. An optional periodic nudge exists
#              (focus_refresh_seconds > 0); frames inside focus_settle_seconds
#              of a nudge are discarded.
#
#          What the phone sustains (same day, daemon running): ~2 MB frames at
#          IP Webcam quality 99, /video MJPEG 0.45-0.63 fps vs /shot.jpg
#          polling 0.11 fps under the same contention. Wi-Fi throughput is the
#          ceiling, not the camera. v2.82.0 measured the ceiling with the
#          pipeline paused: quality 99 gives ~0.7 fps by any method, quality 85
#          gives ~3.6 fps on /video, and parallel /shot.jpg requests mostly
#          return duplicate frames. ContinuousCapture can therefore apply
#          IP Webcam settings (phone_settings, e.g. {"quality": "85"}) each
#          time it connects, so a phone restart cannot silently undo them. See
#          docs/plans/29-Nov-2026-s7-rolling-buffer-capture.md.
#
# SRP/DRY check: Pass — single responsibility is "keep the last few seconds of
#                a camera's frames in memory". No gating, ranking, VLM or DB:
#                the orchestrator runs the existing quality_gate / presence /
#                frame_selector chain over what this returns. EXIF rotation is
#                left to capture._apply_exif_rotation at judge time so it runs
#                on a handful of candidates, not on every streamed frame.

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Iterable, Iterator, Optional

import requests

log = logging.getLogger("pipeline.frame_buffer")

_SOI = b"\xff\xd8"
_EOI = b"\xff\xd9"


@dataclass(frozen=True)
class BufferedFrame:
    """One captured JPEG and when it arrived."""
    seq: int
    jpeg_bytes: bytes
    captured_mono: float   # time.monotonic() at arrival, for age checks
    captured_wall: float   # time.time() at arrival, for logs/metadata


class RollingFrameBuffer:
    """Bounded, thread-safe ring of recent frames.

    Bounded two ways so memory can never run away: at most `max_frames`
    entries (oldest evicted first) and nothing older than `max_age_seconds`
    is ever returned or kept. At ~2 MB per S7 frame, 24 frames is ~50 MB worst
    case.

    `clock` defaults to time.monotonic; tests pass a controllable clock so age
    expiry can be checked without sleeping.
    """

    def __init__(self, max_frames: int = 24, max_age_seconds: float = 20.0,
                 clock: Callable[[], float] = time.monotonic):
        if max_frames < 1:
            raise ValueError("max_frames must be >= 1")
        if max_age_seconds <= 0:
            raise ValueError("max_age_seconds must be > 0")
        self._max_frames = int(max_frames)
        self._max_age = float(max_age_seconds)
        self._clock = clock
        self._frames: deque[BufferedFrame] = deque(maxlen=self._max_frames)
        self._cond = threading.Condition()
        self._next_seq = 1
        self.total_pushed = 0

    @property
    def max_frames(self) -> int:
        return self._max_frames

    def push(self, jpeg_bytes: bytes) -> int:
        """Add a frame; returns its seq. The deque's maxlen evicts the oldest."""
        with self._cond:
            seq = self._next_seq
            self._next_seq += 1
            self._frames.append(BufferedFrame(
                seq=seq, jpeg_bytes=jpeg_bytes,
                captured_mono=self._clock(), captured_wall=time.time(),
            ))
            self.total_pushed += 1
            self._prune_locked()
            self._cond.notify_all()
            return seq

    def _prune_locked(self) -> None:
        cutoff = self._clock() - self._max_age
        while self._frames and self._frames[0].captured_mono < cutoff:
            self._frames.popleft()

    def __len__(self) -> int:
        with self._cond:
            self._prune_locked()
            return len(self._frames)

    @property
    def latest_seq(self) -> int:
        """Seq of the newest frame ever pushed (0 if none)."""
        with self._cond:
            return self._next_seq - 1

    def frames_since(self, after_seq: int) -> list[BufferedFrame]:
        """Every still-fresh frame with seq > after_seq, oldest first."""
        with self._cond:
            self._prune_locked()
            return [f for f in self._frames if f.seq > after_seq]

    def wait_for_frame_after(self, after_seq: int, timeout: float) -> bool:
        """Block until a frame newer than after_seq exists, up to timeout s.
        Returns True if one is available."""
        deadline = time.monotonic() + max(0.0, timeout)
        with self._cond:
            while self._next_seq - 1 <= after_seq:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(timeout=remaining)
            return True


def sample_evenly(frames: list, k: int) -> list:
    """Keep at most k items spread evenly across the list, always including
    the first and the last. Order is preserved. Used to cap how many buffered
    frames the judge decodes + runs YOLO on per cycle when the buffer is deep
    (for example after a long VLM call)."""
    n = len(frames)
    if k <= 0:
        return []
    if n <= k:
        return list(frames)
    if k == 1:
        return [frames[-1]]
    step = (n - 1) / (k - 1)
    idx = sorted({round(i * step) for i in range(k)})
    return [frames[i] for i in idx]


def _parse_part_headers(block: bytes) -> dict[str, str]:
    headers: dict[str, str] = {}
    for raw in block.split(b"\r\n"):
        if b":" not in raw:
            continue
        name, _, value = raw.partition(b":")
        headers[name.strip().lower().decode("latin-1")] = value.strip().decode("latin-1")
    return headers


def iter_mjpeg_parts(chunks: Iterable[bytes],
                     max_part_bytes: int = 8 * 1024 * 1024) -> Iterator[bytes]:
    """Yield complete JPEGs from a multipart/x-mixed-replace byte stream.

    Each part looks like (IP Webcam, verified 29-Nov-2026):

        \\r\\n--<boundary>\\r\\nContent-Type: image/jpeg\\r\\n
        Content-Length: 1922711\\r\\n\\r\\n<jpeg bytes>

    With a Content-Length the JPEG is cut exactly. Without one, the part runs
    from its SOI to the first EOI after it. Memory is bounded: a part declaring
    more than max_part_bytes, or a buffer that grows past twice that without
    yielding, is discarded and parsing resyncs on the next part.
    """
    buf = bytearray()
    for chunk in chunks:
        if not chunk:
            continue
        buf.extend(chunk)
        while True:
            header_end = buf.find(b"\r\n\r\n")
            if header_end < 0:
                break
            headers = _parse_part_headers(bytes(buf[:header_end]))
            body_start = header_end + 4
            length_text = headers.get("content-length")
            if length_text is not None and length_text.isdigit():
                length = int(length_text)
                if length > max_part_bytes:
                    log.warning("mjpeg: part declares %d bytes (> %d) — resyncing",
                                length, max_part_bytes)
                    del buf[:body_start]
                    continue
                if len(buf) - body_start < length:
                    break  # wait for the rest of this part
                part = bytes(buf[body_start:body_start + length])
                del buf[:body_start + length]
                if part[:2] == _SOI:
                    yield part
                continue
            # No usable Content-Length: fall back to SOI..EOI.
            soi = buf.find(_SOI, body_start)
            if soi < 0:
                # Headers without a body start yet; keep waiting unless the
                # header block was junk followed by more junk.
                if len(buf) > max_part_bytes:
                    buf.clear()
                break
            eoi = buf.find(_EOI, soi + 2)
            if eoi < 0:
                break
            part = bytes(buf[soi:eoi + 2])
            del buf[:eoi + 2]
            yield part
        if len(buf) > 2 * max_part_bytes:
            log.warning("mjpeg: %d bytes without a complete part — dropping buffer", len(buf))
            buf.clear()


def _iter_available(resp: requests.Response, max_chunk: int = 65536) -> Iterator[bytes]:
    """Yield stream bytes as soon as they arrive.

    requests' iter_content(chunk_size=N) blocks until N bytes are in, which
    would hold back the tail of a frame until part of the next one arrived.
    urllib3's read1() returns whatever is available, so each frame reaches the
    buffer the moment its last byte does. The stream carries no
    Content-Encoding (IP Webcam sends raw multipart), so no decoding is lost.
    """
    while True:
        data = resp.raw.read1(max_chunk)
        if not data:
            return
        yield data


class ContinuousCapture(threading.Thread):
    """Daemon thread feeding a RollingFrameBuffer from an IP Webcam phone.

    capture_mode "mjpeg" (default) keeps one /video connection open; "shot"
    polls shot_path back-to-back over one Session. Never raises out of run():
    any failure is logged and retried with capped exponential backoff, so the
    judge simply falls back to its burst path while the stream is down.
    """

    def __init__(self, camera_name: str, base_url: str, buffer: RollingFrameBuffer,
                 stop_event: threading.Event, capture_mode: str = "mjpeg",
                 video_path: str = "/video", shot_path: str = "/shot.jpg",
                 connect_timeout: float = 5.0, read_timeout: float = 15.0,
                 focus_refresh_seconds: float = 0.0, focus_settle_seconds: float = 2.0,
                 stats_interval_seconds: float = 60.0,
                 max_backoff_seconds: float = 30.0,
                 phone_settings: Optional[dict] = None):
        super().__init__(name=f"rolling-{camera_name}", daemon=True)
        if capture_mode not in ("mjpeg", "shot"):
            raise ValueError(f"unknown capture_mode {capture_mode!r}")
        self.camera_name = camera_name
        self.base_url = base_url.rstrip("/")
        self.buffer = buffer
        self._stop_event = stop_event
        self.capture_mode = capture_mode
        self.video_path = video_path
        self.shot_path = shot_path
        self._timeouts = (float(connect_timeout), float(read_timeout))
        self._focus_refresh = float(focus_refresh_seconds)
        self._focus_settle = float(focus_settle_seconds)
        self._stats_interval = float(stats_interval_seconds)
        self._max_backoff = float(max_backoff_seconds)
        # IP Webcam settings re-applied on every (re)connect, e.g.
        # {"quality": "85"}. Empty = leave the phone alone.
        self.phone_settings = {str(k): str(v) for k, v in (phone_settings or {}).items()}
        self._last_focus = 0.0
        self.reconnects = 0
        self.dropped_settling = 0
        self._stats_lock = threading.Lock()
        self._window_start = time.monotonic()
        self._window_frames = 0
        self._last_fps: Optional[float] = None

    # ---- stats ---------------------------------------------------------
    @property
    def fps(self) -> Optional[float]:
        """Frames/second over the last completed stats window (None until the
        first window closes)."""
        with self._stats_lock:
            return self._last_fps

    def _count_frame(self) -> None:
        now = time.monotonic()
        with self._stats_lock:
            self._window_frames += 1
            elapsed = now - self._window_start
            if elapsed < self._stats_interval:
                return
            self._last_fps = self._window_frames / elapsed
            frames, self._window_frames, self._window_start = self._window_frames, 0, now
        log.info("%s: rolling capture %.2f fps over last %.0fs (%d frames, mode=%s, "
                 "reconnects=%d, buffered=%d)", self.camera_name, frames / elapsed,
                 elapsed, frames, self.capture_mode, self.reconnects, len(self.buffer))

    # ---- focus ---------------------------------------------------------
    def _maybe_refresh_focus(self, session: requests.Session) -> None:
        if self._focus_refresh <= 0:
            return
        now = time.monotonic()
        if now - self._last_focus < self._focus_refresh:
            return
        self._last_focus = now
        try:
            with session.get(f"{self.base_url}/focus", timeout=self._timeouts):
                pass
        except requests.RequestException as e:
            log.warning("%s: rolling focus nudge failed: %s", self.camera_name, e)

    def _settling(self) -> bool:
        return (self._focus_refresh > 0 and
                time.monotonic() - self._last_focus < self._focus_settle)

    def _accept(self, jpeg: bytes) -> None:
        if not jpeg or jpeg[:2] != _SOI:
            return
        if self._settling():
            self.dropped_settling += 1
            return
        self.buffer.push(jpeg)
        self._count_frame()

    # ---- capture loops -------------------------------------------------
    def _run_mjpeg(self, session: requests.Session) -> None:
        url = f"{self.base_url}{self.video_path}"
        with session.get(url, stream=True, timeout=self._timeouts) as resp:
            resp.raise_for_status()
            log.info("%s: rolling capture connected to %s", self.camera_name, url)
            for jpeg in iter_mjpeg_parts(_iter_available(resp)):
                if self._stop_event.is_set():
                    return
                self._accept(jpeg)
                self._maybe_refresh_focus(session)
        raise ConnectionError("mjpeg stream ended")

    def _run_shot(self, session: requests.Session) -> None:
        url = f"{self.base_url}{self.shot_path}"
        while not self._stop_event.is_set():
            self._maybe_refresh_focus(session)
            with session.get(url, timeout=self._timeouts) as resp:
                resp.raise_for_status()
                self._accept(resp.content)

    def _apply_phone_settings(self, session: requests.Session) -> None:
        """GET /settings/<name>?set=<value> for each configured setting.
        Done on every connect because the phone forgets nothing on its own but
        a reinstall or reset of the IP Webcam app would; re-applying is cheap
        and idempotent. A failure is logged and capture carries on with
        whatever the phone has."""
        for name, value in self.phone_settings.items():
            try:
                with session.get(f"{self.base_url}/settings/{name}",
                                 params={"set": value}, timeout=self._timeouts) as resp:
                    resp.raise_for_status()
            except requests.RequestException as e:
                log.warning("%s: could not set phone %s=%s (%s)", self.camera_name, name, value, e)
        if self.phone_settings:
            log.info("%s: phone settings applied %s", self.camera_name, self.phone_settings)

    def run(self) -> None:
        backoff = 1.0
        while not self._stop_event.is_set():
            started = time.monotonic()
            try:
                with requests.Session() as session:
                    self._apply_phone_settings(session)
                    if self.capture_mode == "mjpeg":
                        self._run_mjpeg(session)
                    else:
                        self._run_shot(session)
            except Exception as e:  # never let the thread die
                if self._stop_event.is_set():
                    break
                self.reconnects += 1
                # A connection that lived a while was healthy; restart backoff.
                if time.monotonic() - started > 60.0:
                    backoff = 1.0
                log.warning("%s: rolling capture error (%s: %s) — retry in %.0fs",
                            self.camera_name, type(e).__name__, e, backoff)
                self._stop_event.wait(timeout=backoff)
                backoff = min(self._max_backoff, backoff * 2)
        log.info("%s: rolling capture stopped", self.camera_name)
