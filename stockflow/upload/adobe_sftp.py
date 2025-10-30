# stockflow/upload/adobe_sftp.py
from __future__ import annotations
from pathlib import Path
from typing import Optional, Sequence, List, Dict
from rich.console import Console
from rich.progress import Progress, TextColumn, BarColumn, TaskProgressColumn, TimeRemainingColumn
import paramiko

from .common import resolve_credentials, mask_secret, CRED_DEBUG, cleaned_basename_for_upload

console = Console()

def _connect(site_cfg, user: str, pwd: str) -> paramiko.SFTPClient:
    transport = paramiko.Transport((site_cfg.host, site_cfg.port))
    transport.connect(username=user, password=pwd)
    console.log("[green]Connected to Adobe SFTP.[/]")
    return paramiko.SFTPClient.from_transport(transport)


def upload_files(
    cfg,
    src_dir: Path,
    *,
    username: Optional[str] = None,
    password: Optional[str] = None,
    patterns: Sequence[str] = (".mp4", ".mov"),
) -> List[Dict]:
    site_cfg = cfg.sites.adobe

    files = [p for p in src_dir.glob("*") if p.suffix.lower() in patterns]
    if not files:
        console.print("[yellow]No .mp4/.mov files found to upload.[/]")
        return []

    user, pwd, source = resolve_credentials(site_cfg, username, password, site_name="adobe")
    if CRED_DEBUG:
        console.log(f"[dim]Using Adobe creds from {source}: user='{user}', pwd={mask_secret(pwd)}[/]")

    sftp = _connect(site_cfg, user, pwd)
    try:
        console.log(f"[cyan]Starting Adobe upload[/] {len(files)} file(s) from {src_dir}")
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
                    sftp.put(str(p), remote_name, callback=lambda done, total: progress.update(task, completed=done))
                    progress.update(task, completed=p.stat().st_size)
                    console.log(f"[green]Uploaded[/] {remote_name}")
                    results.append({"file": remote_name, "status": "success"})
                except Exception as e:
                    console.log(f"[red]Failed[/] {p.name}: {e!r}")
                    results.append({"file": remote_name if 'remote_name' in locals() else p.name, "status": "failure", "error": repr(e)})
        console.log(f"[green]Adobe upload complete[/] {len(files)} file(s).")
        return results
    finally:
        try:
            sftp.close()
        except Exception:
            pass
