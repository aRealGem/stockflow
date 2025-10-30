import shutil
import subprocess

import pytest

from stockflow.config import Config


def _have(tool: str) -> bool:
    return shutil.which(tool) is not None


def _ffmpeg_supports_prores() -> bool:
    exe = shutil.which("ffmpeg")
    if not exe:
        return False
    cp = subprocess.run([exe, "-hide_banner", "-h", "encoder=prores_ks"],
                        capture_output=True, text=True)
    return cp.returncode == 0 and "Encoder prores_ks" in (cp.stdout + cp.stderr)


@pytest.fixture(scope="session")
def ffmpeg_bin():
    if not _have("ffmpeg"):
        pytest.skip("ffmpeg not found on PATH")
    return shutil.which("ffmpeg")


@pytest.fixture(scope="session")
def ffprobe_bin():
    if not _have("ffprobe"):
        pytest.skip("ffprobe not found on PATH")
    return shutil.which("ffprobe")


@pytest.fixture(scope="session")
def supports_prores():
    return _ffmpeg_supports_prores()


@pytest.fixture()
def cfg_test(ffmpeg_bin, ffprobe_bin):
    """A Config tuned for fast test runs."""
    cfg = Config()
    cfg.encode.ffmpeg = ffmpeg_bin
    cfg.encode.ffprobe = ffprobe_bin
    # Speed up test encodes
    cfg.encode.mp4_preset = "veryfast"
    cfg.encode.mp4_crf = 28
    cfg.encode.gblur_steps = 1
    cfg.encode.bh_ratio = 0.07  # default
    cfg.encode.keep_audio = False
    return cfg
