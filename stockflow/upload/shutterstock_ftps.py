# stockflow/upload/shutterstock_ftps.py
from __future__ import annotations
from pathlib import Path
from typing import Optional, Sequence, List, Dict
import ftplib
from rich.console import Console
from rich.progress import Progress, TextColumn, BarColumn, TaskProgressColumn, TimeRemainingColumn

from .common import resolve_credentials, mask_secret, CRED_DEBUG, cleaned_basename_for_upload

console = Console()

def _connect(site_cfg, user: str, pwd: str) -> ftplib.FTP_TLS:
    ftps = ftplib.FTP_TLS()
    ftps.connect(host=site_cfg.host, port=site_cfg.port, timeout=60)
    welcome = ftps.getwelcome()
    console.log(f"[green]Connected to Shutterstock FTPS.[/] Server says: {welcome!r}")
    ftps.auth()                 # upgrade control to TLS
    ftps.login(user=user, passwd=pwd)
    ftps.prot_p()               # secure data channel
    return ftps
def list_remote(cfg, site_cfg=None, *, username: Optional[str] = None, password: Optional[str] = None) -> list[str]:
    """Lightweight LIST to confirm auth works and directory is reachable."""
    site_cfg = site_cfg or cfg.sites.shutterstock
    user, pwd, _ = resolve_credentials(site_cfg, username, password, site_name="shutterstock")
    ftps = _connect(site_cfg, user, pwd)
    try:
        lines: list[str] = []
        ftps.retrlines("LIST", callback=lines.append)
        return lines
    finally:
        try:
            ftps.quit()
        except Exception:
            ftps.close()


def upload_files(
    cfg,
    src_dir: Path,
    *,
    username: Optional[str] = None,
    password: Optional[str] = None,
    patterns: Sequence[str] = (".mp4", ".mov"),
) -> List[Dict]:
    site_cfg = cfg.sites.shutterstock

    files = [p for p in src_dir.glob("*") if p.suffix.lower() in patterns]
    if not files:
        console.print("[yellow]No .mp4/.mov files found to upload.[/]")
        return []

    # 🔐 Unified credential resolution (CLI > keyring > ENV), with whitespace hardening
    user, pwd, source = resolve_credentials(site_cfg, username, password, site_name="shutterstock")
    if CRED_DEBUG:
        console.log(f"[dim]Using Shutterstock creds from {source}: user='{user}', pwd={mask_secret(pwd)}[/]")

    ftps = _connect(site_cfg, user, pwd)
    try:
        console.log(f"[cyan]Starting Shutterstock upload[/] {len(files)} file(s) from {src_dir}")
        results: List[Dict] = []
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeRemainingColumn(),
        ) as progress:
            for p in files:
                task = progress.add_task(f"Uploading {p.name}", total=p.stat().st_size)
                try:
                    remote_name = cleaned_basename_for_upload(p)
                    with p.open("rb") as f:
                        def _cb(data: bytes):
                            progress.update(task, advance=len(data))
                        ftps.storbinary(f"STOR {remote_name}", f, blocksize=64 * 1024, callback=_cb)
                    progress.update(task, completed=p.stat().st_size)
                    console.log(f"[green]Uploaded[/] {remote_name}")
                    results.append({"file": remote_name, "status": "success"})
                except Exception as e:
                    console.log(f"[red]Failed[/] {p.name}: {e!r}")
                    results.append({"file": remote_name if 'remote_name' in locals() else p.name, "status": "failure", "error": repr(e)})
        console.log(f"[green]Shutterstock upload complete[/] {len(files)} file(s).")
        return results
    finally:
        try:
            ftps.quit()
        except Exception:
            ftps.close()
