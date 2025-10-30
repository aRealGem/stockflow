# tests/test_probe_validate_decide.py
from pathlib import Path

from stockflow.qc.probe import probe_video
from stockflow.qc.specs import load_specs
from stockflow.qc.validate import validate_against_specs
from stockflow.decide.richness import decide_container
from stockflow.utils import parse_pix_fmt
from stockflow.utils import run

def test_probe_and_validate_all_sites(tmp_path, cfg_test):
    inp = tmp_path / "clip_6s_24fps.mp4"
    from tests.media_helpers import make_test_clip_mp4
    make_test_clip_mp4(inp)

    probe = probe_video(inp, cfg_test.encode.ffprobe)
    assert probe.width == 320 and probe.height == 180
    assert probe.fps and abs(probe.fps - 24.0) < 0.1
    assert probe.pix_fmt == "yuv420p"

    specs = load_specs()
    rep = validate_against_specs(probe, specs, sites=["adobe", "shutterstock", "pond5"])
    assert rep.ok_for("adobe"), f"Adobe reasons: {rep.by_site['adobe'].reasons}"
    assert rep.ok_for("shutterstock"), f"SSTK reasons: {rep.by_site['shutterstock'].reasons}"
    assert rep.ok_for("pond5"), f"Pond5 reasons: {rep.by_site['pond5'].reasons}"


def _probe_bitrate(path, ffprobe):
    import json, subprocess
    cp = subprocess.run([
        ffprobe, "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=bit_rate:format=bit_rate",
        "-of", "json", str(path)
    ], capture_output=True, text=True)
    data = json.loads(cp.stdout or "{}")
    vbr = int(((data.get("streams") or [{}])[0]).get("bit_rate") or 0)
    fbr = int((data.get("format") or {}).get("bit_rate") or 0)
    return max(vbr, fbr)


def test_mp4_cbr_targets_hd_20mbps(tmp_path, cfg_test):
    # Enable CBR in test config
    cfg_test.encode.mp4_bitrate_mode = "cbr"
    cfg_test.encode.mp4_bitrate_hd_mbps = 5  # keep small for test speed
    cfg_test.encode.mp4_bitrate_uhd_mbps = 8

    from tests.media_helpers import make_test_clip_mp4
    src = tmp_path / "plain.mp4"
    make_test_clip_mp4(src, width=1920, height=1080, fps=30, seconds=4)

    from stockflow.transform.transcode import transcode_mp4
    probe = probe_video(src, cfg_test.encode.ffprobe)
    out = tmp_path / "out_cbr.mp4"
    transcode_mp4(probe, src, out, cfg_test, hide_band=False)

    # Bitrate should be near the target (within ±20%)
    target_kbps = cfg_test.encode.mp4_bitrate_hd_mbps * 1000
    br = _probe_bitrate(out, cfg_test.encode.ffprobe) // 1000
    assert 0.8 * target_kbps <= br <= 1.2 * target_kbps, f"bitrate {br}kbps not near target {target_kbps}kbps"


def test_decide_mp4_vs_mov(tmp_path, cfg_test, supports_prores):
    from tests.media_helpers import make_test_clip_mp4, make_test_clip_mov_prores

    # 8-bit 4:2:0 -> MP4
    mp4 = tmp_path / "src_420.mp4"
    make_test_clip_mp4(mp4)
    p1 = probe_video(mp4, cfg_test.encode.ffprobe)
    d1 = decide_container(p1, cfg_test)
    assert d1.target == "mp4"
    pix1 = parse_pix_fmt(p1.pix_fmt)
    assert pix1.bit_depth == 8 and pix1.chroma == "420"

    # 10-bit 4:2:2 -> MOV, if prores encoder available
    if supports_prores:
        mov = tmp_path / "src_prores.mov"
        make_test_clip_mov_prores(mov)
        p2 = probe_video(mov, cfg_test.encode.ffprobe)
        d2 = decide_container(p2, cfg_test)
        assert d2.target == "mov"
