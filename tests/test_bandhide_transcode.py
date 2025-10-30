# tests/test_bandhide_transcode.py
import math
from pathlib import Path

import pytest

from stockflow.qc.probe import probe_video
from stockflow.transform.transcode import transcode_mp4, transcode_prores
from stockflow.transform.bandhide import compute_bh

@pytest.mark.parametrize("fps", [24])
def test_bandhide_changes_bottom(tmp_path, cfg_test, fps):
    from tests.media_helpers import make_banded_clip_mp4, framemd5_bottom_band

    src = tmp_path / "banded.mp4"
    make_banded_clip_mp4(src, fps=fps)

    probe = probe_video(src, cfg_test.encode.ffprobe)
    bh = compute_bh(probe.height, cfg_test)

    md5_before = framemd5_bottom_band(src, bh)

    out = tmp_path / "bandhidden.mp4"
    transcode_mp4(probe, src, out, cfg_test, hide_band=True)

    probe_out = probe_video(out, cfg_test.encode.ffprobe)
    assert probe_out.width == probe.width and probe_out.height == probe.height

    md5_after = framemd5_bottom_band(out, bh)
    assert md5_before != md5_after, "Bottom band did not change after band-hide"


@pytest.mark.slow
def test_transcode_prores_properties(tmp_path, cfg_test, supports_prores):
    if not supports_prores:
        pytest.skip("prores_ks encoder not available in this ffmpeg build")

    from tests.media_helpers import make_test_clip_mp4

    src = tmp_path / "plain.mp4"
    make_test_clip_mp4(src)

    probe = probe_video(src, cfg_test.encode.ffprobe)
    out = tmp_path / "out_prores.mov"
    transcode_prores(probe, src, out, cfg_test, hide_band=False)

    pout = probe_video(out, cfg_test.encode.ffprobe)
    assert pout.path.suffix.lower() == ".mov"
    assert pout.codec_name in ("prores", "prores_aw", "prores_ks") or "prores" in (pout.codec_name or "")
    assert pout.pix_fmt == cfg_test.encode.prores_pix_fmt  # default yuv422p10le
