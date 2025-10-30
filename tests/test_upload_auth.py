import os
import pytest

from stockflow.config import Config
from stockflow.upload.common import resolve_credentials


AUTH_ENV_FLAG = os.getenv("STOCKFLOW_NETWORK_TESTS", "0") == "1"


@pytest.mark.skipif(not AUTH_ENV_FLAG, reason="Network auth tests disabled; set STOCKFLOW_NETWORK_TESTS=1 to enable")
def test_shutterstock_auth_list_remote():
    cfg = Config.load()
    from stockflow.upload import shutterstock_ftps
    # Require keychain/keyring-based credential source
    try:
        _, _, source = resolve_credentials(cfg.sites.shutterstock, site_name="shutterstock")
    except Exception as e:
        pytest.skip(f"Cannot resolve Shutterstock credentials: {e!r}")
    if not str(source).startswith("keyring:"):
        pytest.skip("Shutterstock creds not from keychain; skipping (require keyring)")
    try:
        entries = shutterstock_ftps.list_remote(cfg)
    except Exception as e:
        pytest.fail(f"Shutterstock auth failed: {e!r}")
    assert isinstance(entries, list)


@pytest.mark.skipif(not AUTH_ENV_FLAG, reason="Network auth tests disabled; set STOCKFLOW_NETWORK_TESTS=1 to enable")
def test_pond5_auth_list_remote():
    cfg = Config.load()
    from stockflow.upload import pond5_ftp
    # Require keychain/keyring-based credential source
    try:
        _, _, source = resolve_credentials(cfg.sites.pond5, site_name="pond5")
    except Exception as e:
        pytest.skip(f"Cannot resolve Pond5 credentials: {e!r}")
    if not str(source).startswith("keyring:"):
        pytest.skip("Pond5 creds not from keychain; skipping (require keyring)")
    try:
        entries = pond5_ftp.list_remote(cfg)
    except Exception as e:
        pytest.fail(f"Pond5 auth failed: {e!r}")
    assert isinstance(entries, list)


