from typing import Literal

from src.domain.modules.external_info.service import IExternalInfoAdapter
from src.infra.adapters.khur.http_adapter import KhurHttpAdapter
from src.infra.adapters.khur.mock_adapter import KhurMockAdapter

__all__ = ["KhurHttpAdapter", "KhurMockAdapter", "make_khur_adapter"]


def make_khur_adapter(kind: Literal["mock", "http"], base_url: str | None, timeout_s: float) -> IExternalInfoAdapter:
    """settings.KHUR_ADAPTER / KHUR_BASE_URL / EXTERNAL_TIMEOUT_S → adapter."""
    if kind == "http":
        if not base_url:
            raise ValueError("KHUR_ADAPTER=http needs KHUR_BASE_URL")
        return KhurHttpAdapter(base_url, timeout_s=timeout_s)
    return KhurMockAdapter()
