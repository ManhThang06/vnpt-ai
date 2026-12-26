"""Enterprise configuration reusing inherited SafePay constants."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from app.db.seed import DEMO_PIN
from app.wallet.guardrails import NHNN_DAILY_TX_LIMIT, NHNN_SINGLE_TX_LIMIT

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _default_uploads_dir() -> Path:
    env_dir = os.getenv("SAFEPAY_UPLOADS_DIR")
    if env_dir:
        return Path(env_dir)
    if os.getenv("VERCEL"):
        return Path("/tmp/safepay_uploads")
    data_dir = Path("/data")
    if data_dir.is_dir() and os.access(data_dir, os.W_OK):
        return data_dir / "uploads"
    return BACKEND_ROOT / "storage" / "uploads"


def _parse_bool(val: str | None, default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class EnterpriseSettings:
    org_id: str = "org_demo"
    demo_pin: str = DEMO_PIN
    sbv_tx_threshold: int = NHNN_SINGLE_TX_LIMIT  # 10,000,000 VND (TT 50/2024)
    sbv_daily_threshold: int = NHNN_DAILY_TX_LIMIT  # 20,000,000 VND (TT 50/2024)

    uploads_dir: Path = field(default_factory=_default_uploads_dir)
    samples_dir: Path = BACKEND_ROOT / "assets" / "samples"
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "15")))

    structuring_window_hours: int = 24
    structuring_count_threshold: int = 3
    structuring_sum_threshold: int = 20_000_000
    po_green_variance_pct: float = 0.005
    po_green_variance_abs: int = 10_000
    po_amber_variance_pct: float = 0.05

    vnpt_llm_enabled: bool = field(default_factory=lambda: _parse_bool(os.getenv("VNPT_LLM_ENABLED"), False))
    vnpt_llm_endpoint: str = field(default_factory=lambda: os.getenv("VNPT_LLM_ENDPOINT", ""))
    vnpt_llm_api_key: str = field(default_factory=lambda: os.getenv("VNPT_LLM_API_KEY", ""))
    vnpt_llm_model: str = field(default_factory=lambda: os.getenv("VNPT_LLM_MODEL", "vnpt-llm-enterprise"))
    vnpt_http_timeout_s: float = field(default_factory=lambda: float(os.getenv("VNPT_HTTP_TIMEOUT_S", "8.0")))

    vnpt_smartreader_enabled: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("VNPT_SMARTREADER_ENABLED"), False)
    )
    vnpt_smartreader_endpoint: str = field(default_factory=lambda: os.getenv("VNPT_SMARTREADER_ENDPOINT", ""))
    vnpt_smartreader_api_key: str = field(default_factory=lambda: os.getenv("VNPT_SMARTREADER_API_KEY", ""))

    vnpt_smartvoice_enabled: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("VNPT_SMARTVOICE_ENABLED"), False)
    )
    vnpt_smartvoice_endpoint: str = field(default_factory=lambda: os.getenv("VNPT_SMARTVOICE_ENDPOINT", ""))
    vnpt_smartvoice_api_key: str = field(default_factory=lambda: os.getenv("VNPT_SMARTVOICE_API_KEY", ""))

    gatekeeper_enabled: bool = field(default_factory=lambda: _parse_bool(os.getenv("SAFEPAY_GATEKEEPER_ENABLED"), True))
    gatekeeper_v2_onnx_path: str = field(default_factory=lambda: os.getenv("GATEKEEPER_V2_ONNX_PATH", ""))
    gatekeeper_onnx_path: str = field(default_factory=lambda: os.getenv("GATEKEEPER_ONNX_PATH", ""))

    def ensure_dirs(self) -> None:
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.samples_dir.mkdir(parents=True, exist_ok=True)


ent_settings = EnterpriseSettings()
