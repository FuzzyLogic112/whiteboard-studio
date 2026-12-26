import json
from dataclasses import replace

from app.config import settings
from app.jobs import Job, JobStore, _parse_render_percent
from app.models import JobStatus
from app.pipeline.tts.base import MIN_SCENE_SECONDS, estimate_duration


def test_parses_remotion_progress():
    assert _parse_render_percent("Rendered 45/180") == 0.25
    assert _parse_render_percent("Encoded 90/180 frames") == 0.5


def test_parses_real_remotion_log_line():
    # 真实日志的分母后面紧跟逗号，按空格切分会解析失败
    assert _parse_render_percent("Rendered 353/503, time remaining: 26s") == 353 / 503


def test_ignores_unrelated_lines():
    assert _parse_render_percent("Bundling...") is None
    assert _parse_render_percent("Rendered nope") is None


def test_zero_total_does_not_divide_by_zero():
    assert _parse_render_percent("Rendered 0/0") is None


def test_short_text_gets_minimum_duration():
    assert estimate_duration("好") == MIN_SCENE_SECONDS


def test_duration_grows_with_length():
    assert estimate_duration("字" * 40) > estimate_duration("字" * 10)


def test_bad_saved_job_does_not_hide_the_rest(tmp_path):
    cfg = replace(settings, workspace=tmp_path)
    valid = Job("valid", "text", "minimal", cfg.jobs_dir / "valid")
    valid.update(status=JobStatus.DONE, progress=1.0)
    for name, state in (
        ("incomplete", {}),
        ("unsupported", {"id": "unsupported", "status": "unknown"}),
        ("bad_time", {"id": "bad_time", "created_at": "unknown"}),
        ("not_object", []),
        ("bad_override", {"id": "bad_override", "overrides": [None]}),
    ):
        folder = cfg.jobs_dir / name
        folder.mkdir()
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    store = JobStore(cfg)
    try:
        assert [job.view().id for job in store.list()] == ["valid"]
    finally:
        store.shutdown()


def test_interrupted_job_is_failed_without_video(tmp_path):
    job = Job("example", "text", "minimal", tmp_path)
    job.update(status=JobStatus.RENDERING, progress=0.8, message="渲染中")
    job.video_path.write_bytes(b"partial")
    restored = Job.restore(tmp_path)
    assert restored.status == JobStatus.FAILED
    assert restored.message != "渲染中"
    assert not restored.view().has_video
