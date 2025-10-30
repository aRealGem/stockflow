# stockflow/config.py
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

import typer
import yaml  # PyYAML
# in stockflow/config.py
from dataclasses import dataclass, field
from typing import Optional
from typer import secho


DEFAULT_CONFIG_LOCATIONS = [
    Path.cwd() / "stockflow" / "config" / "config_master.yaml",
    # when running from an installed/packaged context
    Path(__file__).resolve().parent / "config_master.yaml",
]


@dataclass
class KeyringRef:
    service: str = "stockflow/openai"
    username: str = "api"

@dataclass
class LLMConfig:
    provider: str = "openai"
    model: str = "gpt-5-mini"
    temperature: float = 0.4
    max_output_tokens: int = 700
    json_strict: bool = True
    keyring: KeyringRef = field(default_factory=KeyringRef)
    pricing_input_per_million: float = 0.25
    pricing_output_per_million: float = 2.00

@dataclass
class CredentialsRef:
    service: str
    username: str


@dataclass
class FTPConfig:
    host: str
    port: int = 21
    explicit_tls: bool = False
    sftp: bool = False
    credentials: Optional[CredentialsRef] = None


@dataclass
class EncodeConfig:
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    exiftool: str = "exiftool"
    bh_ratio: float = 0.07
    pad: int = 1
    gblur_sigma: float = 2.0
    gblur_steps: int = 2
    mp4_crf: int = 18
    mp4_preset: str = "slow"
    mp4_pix_fmt: str = "yuv420p"
    mp4_faststart: bool = True

    # MP4 bitrate control:
    #   mode = "crf" (default) or "cbr" (constant bitrate with HRD)
    #   When mode=="cbr", choose target by resolution bucket (HD vs 4K+)
    mp4_bitrate_mode: str = "crf"
    mp4_bitrate_hd_mbps: int = 20
    mp4_bitrate_uhd_mbps: int = 40
    prores_profile: int = 3
    prores_pix_fmt: str = "yuv422p10le"
    keep_audio: bool = False
    adobe_pcm_audio: bool = False

    # NEW: FPS normalization controls
    normalize_fps: bool = True
    fps_epsilon: float = 0.08  # within this distance from an allowed FPS we consider it 'already OK'


@dataclass
class DecisionConfig:
    prefer_prores_min_bit_depth: int = 10
    prefer_prores_min_chroma: str = "422"
    force_mp4_for_8bit_420: bool = True


@dataclass
class PreflightConfig:
    """Your local policy for stage-1 pre-flight (not site rules)."""
    enforce_resolution: bool = True
    min_width: int = 1920
    min_height: int = 1080


@dataclass
class PortalsConfig:
    adobe: str = "https://contributor.stock.adobe.com/en/uploads"
    shutterstock: str = "https://submit.shutterstock.com/"
    pond5: str = "https://www.pond5.com/my_uploads"


@dataclass
class PathsConfig:
    in_root: str = "./in"
    out_root: str = "./out"
    csv_root: str = "./csv"


@dataclass
class CSVConfig:
    # Keyword caps per destination
    max_keywords_master: int = 50
    max_keywords_shutterstock: int = 49
    max_keywords_pond5: int = 50
    max_keywords_adobe: int = 49

    # Site-specific category codes
    pond5_category_animals: int = 1
    adobe_category_animals: int = 1

    # Pond5 metadata key selection: 'originalfilename' | 'clipid'
    # Controls the first column header used in Pond5 CSV exports
    pond5_key: str = "originalfilename"


@dataclass
class SitesConfig:
    pond5: FTPConfig = field(default_factory=lambda: FTPConfig(
        host="ftp.pond5.com", port=21, explicit_tls=False, sftp=False,
        credentials=CredentialsRef(service="stockflow/pond5", username=os.getenv("POND5_USER", "")),
    ))
    shutterstock: FTPConfig = field(default_factory=lambda: FTPConfig(
        host="ftps.shutterstock.com", port=21, explicit_tls=True, sftp=False,
        credentials=CredentialsRef(service="stockflow/shutterstock", username=os.getenv("SSTK_USER", "")),
    ))
    adobe: FTPConfig = field(default_factory=lambda: FTPConfig(
        host=os.getenv("ADOBE_SFTP_HOST", ""),
        port=22, explicit_tls=False, sftp=True,
        credentials=CredentialsRef(service="stockflow/adobe", username=os.getenv("ADOBE_USER", "")),
    ))


@dataclass
class Config:
    encode: EncodeConfig = field(default_factory=EncodeConfig)
    decision: DecisionConfig = field(default_factory=DecisionConfig)
    preflight: PreflightConfig = field(default_factory=PreflightConfig)
    portals: PortalsConfig = field(default_factory=PortalsConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    csv: CSVConfig = field(default_factory=CSVConfig)
    sites: SitesConfig = field(default_factory=SitesConfig)
    llm: Optional[LLMConfig] = field(default_factory=LLMConfig)  # <— add this
    specs_path: Optional[str] = None

    @staticmethod
    def load(path: Optional[Path] = None) -> "Config":
        if path and path.exists():
            cfg_path = path
        else:
            cfg_path = next((p for p in DEFAULT_CONFIG_LOCATIONS if p.exists()), None)
        if not cfg_path:
            cfg = Config()
            setattr(cfg, "_source_path", "NONE FOUND")
            return cfg
        data = yaml.safe_load(cfg_path.read_text()) or {}
        cfg = _config_from_dict(data)
        setattr(cfg, "_source_path", str(cfg_path.resolve()))
        return cfg

def _config_from_dict(d: Dict) -> Config:
    enc = d.get("encode", {})
    dec = d.get("decision", {})
    pref = d.get("preflight", {})
    por = d.get("portals", {})
    pths = d.get("paths", {})
    csvd = d.get("csv", {})
    sitesd = d.get("sites", {})
    llmd = d.get("llm", {})  # <-- pull the LLM section

    def creds(section) -> Optional[CredentialsRef]:
        c = (section or {}).get("credentials", {}) or {}
        if not c:
            return None
        return CredentialsRef(service=c.get("service", ""), username=c.get("username", ""))

    cfg = Config(
        encode=EncodeConfig(**enc),
        decision=DecisionConfig(**dec),
        preflight=PreflightConfig(**pref),
        portals=PortalsConfig(**por),
        paths=PathsConfig(**pths),
        csv=CSVConfig(**csvd),
        sites=SitesConfig(
            pond5=FTPConfig(**{**sitesd.get("pond5", {}), "credentials": creds(sitesd.get("pond5"))}),
            shutterstock=FTPConfig(**{**sitesd.get("shutterstock", {}), "credentials": creds(sitesd.get("shutterstock"))}),
            adobe=FTPConfig(**{**sitesd.get("adobe", {}), "credentials": creds(sitesd.get("adobe"))}),
        ),
        llm=LLMConfig(  # <-- actually set llm on Config
            provider=llmd.get("provider", "openai"),
            model=llmd.get("model", "gpt-5-mini"),
            temperature=float(llmd.get("temperature", 0.4)),
            max_output_tokens=int(llmd.get("max_output_tokens", 700)),
            json_strict=bool(llmd.get("json_strict", True)),
            keyring=KeyringRef(**(llmd.get("keyring") or {})),
            pricing_input_per_million=float(llmd.get("pricing_input_per_million", 0.25)),
            pricing_output_per_million=float(llmd.get("pricing_output_per_million", 2.00)),
        ),
        specs_path=Path(d["specs_path"]) if d.get("specs_path") else None,
    )
    return cfg

