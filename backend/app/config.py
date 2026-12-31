"""Settings come from the environment or .env. Missing secrets are generated once, outside the project."""

import json
import os
import secrets
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
SECRET_BYTES = {"jwt_secret": 32, "master_key": 32, "besu_signer_key": 32}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", env_ignore_empty=True)

    # Outside the project folder by default, so keys and evidence never sync to a cloud drive or git.
    data_dir: Path = Path.home() / ".sentinel-core-data"
    database_url: str = ""

    jwt_secret: str = ""
    master_key: str = ""  # 32 bytes as hex: wraps every evidence key and signing key
    session_hours: int = 8
    cookie_secure: bool = False  # set to true when served over HTTPS

    # Sign in with Google. Without both values the button does not appear.
    google_client_id: str = ""
    google_client_secret: str = ""
    site_url: str = "http://localhost:8080"  # where people open the website. Google sends them back to this address

    # Fictional records and public demo accounts. Off means real records only.
    demo_mode: bool = False
    threat_feed: bool = True  # downloads the public CISA vulnerability catalogue
    demo_password: str = "Sentinel@Demo2026"
    max_upload_mb: int = 50

    # "dev" is a signed local ledger, NOT a blockchain. "besu" is a permissioned Hyperledger Besu network.
    ledger_mode: Literal["dev", "besu"] = "dev"
    besu_url: str = "http://127.0.0.1:8545"
    besu_signer_key: str = ""

    # What MetaMask and the website are told about the network. The chain ID is always read from the running node.
    chain_name: str = "Sentinel Core Besu Testnet"
    chain_currency: str = "ETH"
    wallet_rpc_url: str = "http://localhost:8555"  # the node as the browser reaches it, not the server
    wallet_ws_url: str = "ws://localhost:8556"
    explorer_url: str = "http://localhost:8083"  # empty: no links to an explorer
    explorer_check_url: str = ""  # the same explorer as the server reaches it. Links appear only while it answers
    wallet_test_eth: float = 1.0  # sent to a wallet when it is approved. It has no value outside this network

    ai_provider: Literal["local", "gemini", "ollama"] = "local"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b"
    ai_timeout_seconds: int = 90

    # Optional keys for live threat feeds in the Data Lab. Everything works without them.
    urlhaus_auth_key: str = ""
    phishtank_app_key: str = ""

    login_attempts: int = 8
    writes_per_minute: int = 120


def _fill_secrets(settings: Settings) -> None:
    missing = [name for name in SECRET_BYTES if not getattr(settings, name)]
    if not missing:
        return
    path = settings.data_dir / "secrets.json"
    stored = json.loads(path.read_text()) if path.exists() else {}
    new = {name: secrets.token_hex(SECRET_BYTES[name]) for name in missing if name not in stored}
    if new:
        stored |= new
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(stored, indent=2))
        os.chmod(temporary, 0o600)
        temporary.replace(path)
    for name in missing:
        setattr(settings, name, stored[name])


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
_fill_secrets(settings)
if not settings.database_url:
    settings.database_url = f"sqlite:///{(settings.data_dir / 'sentinel.db').as_posix()}"
VAULT = settings.data_dir / "vault"
VAULT.mkdir(exist_ok=True)
