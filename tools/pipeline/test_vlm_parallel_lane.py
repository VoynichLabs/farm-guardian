# Author: Claude Opus 5.5 Medium
# Date: 20-December-2026
# PURPOSE: Tests for scoring several s7-cam frames at once (v2.91.0):
#          vlm_enricher's in-flight semaphore (set_max_in_flight, default 1),
#          the parallel-slot count read from LM Studio's model listing
#          (_loaded_instances / loaded_parallel_slots), the in-flight target
#          math in orchestrator.vlm_in_flight_target, and the lane itself
#          (_run_vlm_lane_thread): it keeps N frames scoring at once, never
#          more, captures on one thread only, and stops cleanly.
#
#          LM Studio is replaced at the HTTP boundary (requests.get/post are
#          swapped for local fakes), so enrich() runs its real code path —
#          model resolution, body build, semaphore, JSON parse. The lane test
#          swaps _prepare_vlm_job/_score_and_publish for timed fakes because
#          what is under test is the scheduling, not capture or scoring.
#
#          Runs as a plain script, the package convention (no pytest):
#            venv/bin/python -m tools.pipeline.test_vlm_parallel_lane
# SRP/DRY check: Pass — tests only; exercises production functions directly.

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.pipeline import orchestrator  # noqa: E402
from tools.pipeline import vlm_enricher  # noqa: E402

LM = "http://lmstudio.test"


class _Resp:
    def __init__(self, payload: dict):
        self._payload = payload
        self.text = json.dumps(payload)

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


def _listing(parallel: int | None, vision: bool = True, key: str = "google/gemma-4-e2b") -> dict:
    config = {"context_length": 16384}
    if parallel is not None:
        config["parallel"] = parallel
    return {"models": [{
        "key": key,
        "capabilities": {"vision": vision},
        "loaded_instances": [{"id": key, "config": config}],
    }]}


class _FakeLMStudio:
    """Swaps requests.get/post inside vlm_enricher; counts concurrent posts."""

    def __init__(self, parallel: int | None = 4, delay: float = 0.2):
        self.parallel = parallel
        self.delay = delay
        self.live = 0
        self.peak = 0
        self.lock = threading.Lock()

    def get(self, url, timeout=None):
        return _Resp(_listing(self.parallel))

    def post(self, url, json=None, timeout=None):  # noqa: A002 — requests' own name
        with self.lock:
            self.live += 1
            self.peak = max(self.peak, self.live)
        time.sleep(self.delay)
        with self.lock:
            self.live -= 1
        return _Resp({"choices": [{"message": {"content": "{}"}}], "usage": {}})

    def __enter__(self):
        self._get, self._post = vlm_enricher.requests.get, vlm_enricher.requests.post
        vlm_enricher.requests.get, vlm_enricher.requests.post = self.get, self.post
        return self

    def __exit__(self, *exc):
        vlm_enricher.requests.get, vlm_enricher.requests.post = self._get, self._post
        vlm_enricher.set_max_in_flight(1)


def _call_enrich_concurrently(n_calls: int) -> None:
    schema = {"name": "t", "schema": {"type": "object"}}

    def one():
        try:
            vlm_enricher.enrich(b"\xff\xd8\xff\xd9", "s7-cam", "", LM,
                                "google/gemma-4-e2b", "{camera_context}", schema)
        except Exception:
            # Post-processing of the empty "{}" answer may object; only the
            # number of concurrent HTTP calls matters here.
            pass

    threads = [threading.Thread(target=one) for _ in range(n_calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def test_enrich_is_one_at_a_time_by_default():
    with _FakeLMStudio() as lm:
        vlm_enricher.set_max_in_flight(1)
        _call_enrich_concurrently(4)
        assert lm.peak == 1, lm.peak


def test_enrich_admits_exactly_n_when_raised():
    with _FakeLMStudio() as lm:
        assert vlm_enricher.set_max_in_flight(3) == 3
        _call_enrich_concurrently(6)
        assert lm.peak == 3, lm.peak


def test_set_max_in_flight_never_below_one():
    try:
        assert vlm_enricher.set_max_in_flight(0) == 1
        assert vlm_enricher.set_max_in_flight(-5) == 1
    finally:
        vlm_enricher.set_max_in_flight(1)


def test_loaded_instances_report_parallel_slots():
    with _FakeLMStudio(parallel=4):
        inst = vlm_enricher._loaded_instances(LM)
        assert inst[0]["parallel"] == 4
    with _FakeLMStudio(parallel=None):
        assert vlm_enricher._loaded_instances(LM)[0]["parallel"] == 1


def test_loaded_parallel_slots_cases():
    with _FakeLMStudio(parallel=4):
        assert vlm_enricher.loaded_parallel_slots(LM, "google/gemma-4-e2b") == 4
    with _FakeLMStudio(parallel=1):
        assert vlm_enricher.loaded_parallel_slots(LM, "google/gemma-4-e2b") == 1
    # No vision model loaded -> 1 (one at a time).
    real_get = vlm_enricher.requests.get
    vlm_enricher.requests.get = lambda url, timeout=None: _Resp(_listing(4, vision=False))
    try:
        assert vlm_enricher.loaded_parallel_slots(LM, "google/gemma-4-e2b") == 1
    finally:
        vlm_enricher.requests.get = real_get

    # LM Studio silent -> None, so the lane keeps the size it had.
    def boom(url, timeout=None):
        raise vlm_enricher.requests.ConnectionError("down")
    vlm_enricher.requests.get = boom
    try:
        assert vlm_enricher.loaded_parallel_slots(LM, "google/gemma-4-e2b") is None
    finally:
        vlm_enricher.requests.get = real_get


def test_in_flight_target_math():
    t = orchestrator.vlm_in_flight_target
    assert t({}, 4) == 3                                   # auto, one slot kept back
    assert t({"vlm_max_in_flight": "auto", "vlm_reserve_slots": 0}, 4) == 4
    assert t({}, 1) == 1                                   # one-slot model -> today
    assert t({}, 2) == 1
    assert t({"vlm_max_in_flight": 2}, 4) == 2             # explicit cap
    assert t({"vlm_max_in_flight": 9}, 4) == 3             # never above the slots
    assert t({"vlm_max_in_flight": 0}, 4) == 1             # never below one


def test_lane_keeps_n_in_flight_and_captures_on_one_thread():
    """Fake capture takes 0.05 s, fake scoring 0.4 s: a serial loop would have
    one frame scoring at a time; the lane must hold exactly 3 (4 slots - 1)."""
    o = orchestrator
    saved = (o._prepare_vlm_job, o._score_and_publish, o.loaded_parallel_slots,
             o.set_max_in_flight, dict(o._HUNT_STATE))
    lock = threading.Lock()
    stats = {"live": 0, "peak": 0, "scored": 0, "capture_threads": set()}

    def fake_prepare(camera_name, ccfg, cfg, db_path, archive_root, motion_gate=None):
        stats["capture_threads"].add(threading.get_ident())
        time.sleep(0.05)
        return {"camera": camera_name}, {"result": {"camera": camera_name}}

    def fake_score(job, camera_name, *args, publish_lock=None, **kwargs):
        with lock:
            stats["live"] += 1
            stats["peak"] = max(stats["peak"], stats["live"])
        time.sleep(0.4)
        with lock:
            stats["live"] -= 1
            stats["scored"] += 1
        return {"camera": camera_name, "status": "ok", "share_worth": "decent"}

    sizes = []
    o._prepare_vlm_job = fake_prepare
    o._score_and_publish = fake_score
    o.loaded_parallel_slots = lambda base, model: 4
    o.set_max_in_flight = lambda n: sizes.append(n) or n
    ccfg = {"hunt": {"enabled": True, "cadence": {"warm_seconds": 0.0, "hot_seconds": 0.0}},
            "cycle_seconds": 7}
    cfg = {"lm_studio_base": LM, "vlm_model_id": "google/gemma-4-e2b"}
    o._STOP.clear()
    lane = threading.Thread(target=o._run_vlm_lane_thread,
                            args=("test-cam", ccfg, cfg, {}, "", Path("/nonexistent"),
                                  Path("/nonexistent")))
    try:
        lane.start()
        time.sleep(2.0)
    finally:
        o._STOP.set()
        lane.join(timeout=5)
        (o._prepare_vlm_job, o._score_and_publish, o.loaded_parallel_slots,
         o.set_max_in_flight) = saved[:4]
        o._HUNT_STATE.clear()
        o._HUNT_STATE.update(saved[4])
        o._STOP.clear()

    assert not lane.is_alive(), "lane did not stop"
    assert stats["peak"] == 3, stats
    assert sizes == [3], sizes
    assert len(stats["capture_threads"]) == 1, "capture ran on more than one thread"
    # 2 s at 0.4 s/frame: serial would score ~5; three at once scores ~13-15.
    assert stats["scored"] >= 10, stats
    assert stats["live"] == 0, "a worker was still scoring after shutdown"


def test_run_cycle_still_runs_both_halves_in_order():
    o = orchestrator
    saved = (o._prepare_vlm_job, o._score_and_publish)
    calls = []
    o._prepare_vlm_job = lambda *a, **k: (calls.append("prep") or ({"x": 1}, {"result": {}}))
    o._score_and_publish = lambda job, *a, **k: (calls.append("score") or {"status": "ok"})
    try:
        assert o.run_cycle("c", {}, {}, {}, "", Path("."), Path(".")) == {"status": "ok"}
        assert calls == ["prep", "score"]
        calls.clear()
        o._prepare_vlm_job = lambda *a, **k: (calls.append("prep") or ({"status": "gated"}, None))
        assert o.run_cycle("c", {}, {}, {}, "", Path("."), Path(".")) == {"status": "gated"}
        assert calls == ["prep"]
    finally:
        o._prepare_vlm_job, o._score_and_publish = saved


def test_score_and_publish_posts_a_gem_under_the_publish_lock():
    """The posting block moved into _score_and_publish and under publish_lock;
    a gem must still reach post_gem, with the lock held while it posts."""
    o = orchestrator
    names = ["enrich", "store", "should_post", "post_gem", "webhook_for_camera",
             "classifier_settings", "_maybe_post_to_ig", "_maybe_post_to_story"]
    saved = {n: getattr(o, n) for n in names}
    publish_lock = threading.Lock()
    seen = {}
    meta = {"scene": "yard", "bird_count": 1, "activity": "foraging",
            "image_quality": "sharp", "share_worth": "strong",
            "caption_draft": "A hen.", "bird_face_visible": True,
            "subject_coverage_pct": 60}

    def fake_post(**kw):
        seen["locked"] = publish_lock.locked()
        seen["caption"] = kw["caption"]
        return True

    o.enrich = lambda **kw: {"metadata": dict(meta), "model_id": "m", "inference_ms": 5}
    o.store = lambda **kw: {"tier": "strong", "image_path": "x.jpg",
                            "has_concerns": False, "gem_id": 1}
    o.should_post = lambda md, tier, camera_id=None: True
    o.post_gem = fake_post
    o.webhook_for_camera = lambda cam: "https://discord.test/hook"
    o.classifier_settings = lambda cfg: {"enabled": False, "cameras": [], "url": "", "timeout": 1}
    o._maybe_post_to_ig = lambda **kw: None
    o._maybe_post_to_story = lambda **kw: None
    job = {"result": {"camera": "s7-cam"}, "jpeg_bytes": b"j", "vlm_image": b"v",
           "gate_metrics": {}, "measured_coverage": None, "focus_verdict": None,
           "archive_root": Path("/nonexistent")}
    cfg = {"lm_studio_base": LM, "vlm_model_id": "m"}
    try:
        r = o._score_and_publish(job, "s7-cam", {}, cfg, {}, "", Path("/nonexistent"),
                                 publish_lock=publish_lock)
    finally:
        for n, v in saved.items():
            setattr(o, n, v)
    assert r["status"] == "ok", r
    assert r.get("posted_to_discord") is True, r
    assert seen.get("locked") is True, seen
    assert not publish_lock.locked()


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING)
    tests = [value for name, value in sorted(globals().items())
             if name.startswith("test_") and callable(value)]
    for test in tests:
        test()
        print(f"ok  {test.__name__}")
    print(f"{len(tests)} passed")
