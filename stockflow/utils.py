# stockflow/utils.py
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Iterable, Optional, Tuple, Union

logger = logging.getLogger("stockflow")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")


class CommandError(RuntimeError):
    def __init__(self, cmd: Iterable[str], returncode: int, stdout: str, stderr: str):
        super().__init__(f"Command failed ({returncode}): {' '.join(cmd)}\n{stderr}")
        self.cmd = list(cmd)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def which(tool: str) -> str:
    p = shutil.which(tool)
    if not p:
        raise FileNotFoundError(f"Required tool not found on PATH: {tool}")
    return p


def run(
    cmd: Union[str, Iterable[str]],
    check: bool = True,
    capture_output: bool = True,
    text: bool = True,
    env: Optional[dict] = None,
    cwd: Optional[Union[str, Path]] = None,
) -> subprocess.CompletedProcess:
    """Run a subprocess command with logging and error capture."""
    if isinstance(cmd, str):
        display = cmd
    else:
        display = " ".join(cmd)
    logger.debug("Running: %s", display)
    result = subprocess.run(
        cmd,
        check=False,
        capture_output=capture_output,
        text=text,
        env=env,
        cwd=str(cwd) if cwd else None,
    )
    if check and result.returncode != 0:
        raise CommandError(cmd if isinstance(cmd, Iterable) else [cmd], result.returncode, result.stdout, result.stderr)
    return result


def parse_fraction(s: str) -> Optional[float]:
    """Parse '30000/1001' → 29.97; '25' → 25.0; ''/None → None."""
    if not s:
        return None
    try:
        if "/" in s:
            return float(Fraction(s))
        return float(s)
    except Exception:
        return None


@dataclass(frozen=True)
class PixelInfo:
    bit_depth: Optional[int]
    chroma: Optional[str]  # "420", "422", "444", or None


def parse_pix_fmt(pix_fmt: Optional[str]) -> PixelInfo:
    """
    Heuristics for common ffmpeg pixel formats:
    - yuv420p        -> 8-bit,  4:2:0
    - yuv420p10le    -> 10-bit, 4:2:0
    - yuv422p        -> 8-bit,  4:2:2
    - yuv422p10le    -> 10-bit, 4:2:2
    - yuv444p10le    -> 10-bit, 4:4:4
    """
    if not pix_fmt:
        return PixelInfo(None, None)
    bit = None
    if "10" in pix_fmt:
        bit = 10
    elif "12" in pix_fmt:
        bit = 12
    elif "16" in pix_fmt:
        bit = 16
    else:
        bit = 8
    chroma = None
    if "420" in pix_fmt:
        chroma = "420"
    elif "422" in pix_fmt:
        chroma = "422"
    elif "444" in pix_fmt:
        chroma = "444"
    return PixelInfo(bit, chroma)


def classify_resolution(width: int, height: int) -> str:
    """
    Very rough buckets for size limits (Pond5 rules refer to HD vs 4K/6K vs 8K).
    """
    if max(width, height) >= 7680:  # 8K UHD
        return "8K"
    if max(width, height) >= 3840:  # 4K/6K bucket
        return "4K_6K"
    return "HD"


def size_bytes_to_mb(nbytes: int) -> float:
    return nbytes / (1024.0 * 1024.0)


def open_browser(url: str) -> None:
    import webbrowser
    webbrowser.open(url, new=2)


def get_env_bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def get_secret(service: str, username: str) -> Optional[str]:
    """
    Best effort to read a password from macOS Keychain via `keyring` if installed.
    Fallback: return None and let caller prompt or use env vars.
    """
    try:
        import keyring  # type: ignore
    except Exception:
        logger.debug("keyring not installed; cannot fetch password for %s/%s", service, username)
        return None
    try:
        return keyring.get_password(service, username)
    except Exception as e:
        logger.warning("keyring error for %s/%s: %s", service, username, e)
        return None
