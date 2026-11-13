"""HTTP adapter skeleton for ХУР. !!! PLACEHOLDER: real API spec unknown — see zms/http_adapter.py. !!!"""

from typing import Any

from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.external_info.service import IExternalInfoAdapter
from src.domain.shared.codes import InfoSource
from src.domain.shared.register import RegisterNo
from src.infra.adapters.zms.http_adapter import JsonSourceClient, parse_info_result


class KhurHttpAdapter(IExternalInfoAdapter):
    source: InfoSource = "khur"
    PATH = "/citizen-info"  # assumed

    def __init__(self, base_url: str, *, timeout_s: float = 15.0, retries: int = 2, **client_kwargs: Any):
        self._client = JsonSourceClient(base_url, name="ХУР", timeout_s=timeout_s, retries=retries, **client_kwargs)

    async def fetch(self, register: RegisterNo) -> InfoFetchResult | None:
        data = await self._client.post(self.PATH, {"register_no": register.value})
        return None if data is None else parse_info_result(self.source, data)
