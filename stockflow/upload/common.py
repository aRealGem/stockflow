# stockflow/upload/common.py
from __future__ import annotations

import os
from typing import Optional, Tuple
import re
from pathlib import Path
from rich.console import Console

console = Console()

# Toggle lightweight credential debug logs by setting env var to "1"
CRED_DEBUG = os.getenv("STOCKFLOW_CRED_DEBUG", "0") == "1"

try:
    import keyring  # type: ignore
except Exception:
    keyring = None


def mask_secret(secret: Optional[str], show: int = 3) -> str:
    """
    Return a masked form of a secret, e.g. "…x9Z (len=16)".
    Never prints the full value.
    """
    if not secret:
        return "(empty)"
    s = str(secret)
    tail = s[-show:] if len(s) >= show else s
    return f"…{tail} (len={len(s)})"


def _get_password_from_keyring(service: str, username: str) -> Optional[str]:
    if not keyring:
        return None
    try:
        return keyring.get_password(service, username)
    except Exception as e:
        # Non-fatal; we'll fall back to env/CLI
        if CRED_DEBUG:
            console.log(f"[yellow]Keyring lookup failed for {service}/{username}: {e!r}[/]")
        return None


def resolve_credentials(
    site_cfg,  # cfg.sites.<site> (FTPConfig with .credentials.service and .credentials.username)
    username_override: Optional[str] = None,
    password_override: Optional[str] = None,
    *,
    site_name: str,
) -> Tuple[str, str, str]:
    """
    Resolve (username, password) for an upload target.
    Priority:
      1) CLI overrides (if provided to the uploader)
      2) Keyring (service + username from config.sites.<site>.credentials)
      3) Environment variable STOCKFLOW_<SITE>_PASSWORD (e.g. STOCKFLOW_SHUTTERSTOCK_PASSWORD)

    Returns: (username, password_stripped, source_label)
    """
    creds = getattr(site_cfg, "credentials", None)
    cfg_user = getattr(creds, "username", None)
    service = getattr(creds, "service", None)

    user = username_override or cfg_user
    source = "override"

    pwd = password_override
    if not pwd and user and service:
        pwd = _get_password_from_keyring(service, user)
        source = f"keyring:{service}"

    if not pwd:
        env_key = f"STOCKFLOW_{site_name.upper()}_PASSWORD"
        pwd = os.getenv(env_key)
        if pwd:
            source = f"env:{env_key}"

    if not user:
        raise RuntimeError(
            f"No username configured for {site_name}. "
            f"Set it in config (sites.{site_name}.credentials.username) or pass --username."
        )
    if not pwd:
        raise RuntimeError(
            f"No password available for {site_name} user {user!r}. "
            f"Add a keyring entry for service '{service}' & that username, or set {env_key} "
            f"or pass --password."
        )

    # Hardening: trim accidental whitespace/newlines
    pwd = pwd.strip()

    if CRED_DEBUG:
        console.log(
            f"[cyan]{site_name}[/] auth: user='{user}', pwd={mask_secret(pwd)} via {source}"
        )

    return user, pwd, source


def cleaned_basename_for_upload(p: Path) -> str:
    """
    Preserve the local basename as-is. We no longer encode pipeline state in
    the filename; directories and manifest carry pass/fail info.
    """
    return p.name
