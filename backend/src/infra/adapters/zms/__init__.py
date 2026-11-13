from typing import Literal

from src.domain.modules.external_info.service import IExternalInfoAdapter
from src.infra.adapters.zms.http_adapter import ZmsHttpAdapter
from src.infra.adapters.zms.mock_adapter import ZmsMockAdapter

__all__ = ["ZmsHttpAdapter", "ZmsMockAdapter", "make_zms_adapter"]


def make_zms_adapter(kind: Literal["mock", "http"], base_url: str | None, timeout_s: float) -> IExternalInfoAdapter:
    """settings.ZMS_ADAPTER / ZMS_BASE_URL / EXTERNAL_TIMEOUT_S → adapter."""
    if kind == "http":
        if not base_url:
            raise ValueError("ZMS_ADAPTER=http needs ZMS_BASE_URL")
        return ZmsHttpAdapter(base_url, timeout_s=timeout_s)
    return ZmsMockAdapter()
