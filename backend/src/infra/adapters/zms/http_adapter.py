"""HTTP adapter skeleton for ЗМС — and the shared JSON client the ХУР adapter reuses.

!!! PLACEHOLDER: the real ЗМС / ХУР API specs are not known yet. !!!
What is real: timeout, bounded retry with backoff, 404 → "no record", every failure → ExternalServiceError, and the
register travelling only in the request body (never in the URL or logs). What is assumed: the endpoint path, the
request body and that the gateway answers in our InfoFetchResult shape. Replace `_parse` / `PATH` when the spec arrives.
"""

import asyncio
import logging
from typing import Any

import httpx

from src.domain.modules.external_info.entity import InfoFetchResult, InfoSection, InfoSubject, InfoSummaryItem
from src.domain.modules.external_info.service import IExternalInfoAdapter
from src.domain.shared.codes import InfoSource
from src.domain.shared.exceptions import ExternalServiceError
from src.domain.shared.register import RegisterNo

log = logging.getLogger("los.adapters")

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


class JsonSourceClient:
    """POST JSON with timeout + retry. Returns the decoded body, None on 404, raises ExternalServiceError otherwise."""

    def __init__(
        self,
        base_url: str,
        *,
        name: str,
        timeout_s: float = 15.0,
        retries: int = 2,
        backoff_s: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._base_url = base_url.rstrip("/")
        self._name = name
        self._timeout = httpx.Timeout(timeout_s)
        self._retries = retries
        self._backoff_s = backoff_s
        self._transport = transport

    async def post(self, path: str, body: dict[str, Any]) -> dict[str, Any] | None:
        attempts = self._retries + 1
        last: str = "no attempt"
        async with httpx.AsyncClient(
            base_url=self._base_url, timeout=self._timeout, transport=self._transport
        ) as client:
            for attempt in range(1, attempts + 1):
                try:
                    r = await client.post(path, json=body)
                except httpx.HTTPError as e:  # timeouts and connection errors
                    last = type(e).__name__
                else:
                    if r.status_code == 404:
                        return None
                    if r.status_code < 400:
                        try:
                            data = r.json()
                        except ValueError as e:
                            raise ExternalServiceError(f"{self._name}: invalid JSON") from e
                        if not isinstance(data, dict):
                            raise ExternalServiceError(f"{self._name}: unexpected body")
                        return data
                    last = f"HTTP {r.status_code}"
                    if r.status_code not in RETRYABLE_STATUS:
                        break
                # The body (with the register) is never logged.
                log.warning("%s attempt %d/%d failed: %s", self._name, attempt, attempts, last)
                if attempt < attempts:
                    await asyncio.sleep(self._backoff_s * 2 ** (attempt - 1))
        raise ExternalServiceError(f"{self._name}: {last}")


def parse_info_result(source: InfoSource, data: dict[str, Any]) -> InfoFetchResult:
    """ASSUMPTION: the gateway already answers in InfoFetchResult's JSON shape. Real mapping goes here."""
    try:
        subject = data["subject"]
        return InfoFetchResult(
            source=source,
            fetched_at=str(data["fetched_at"]),
            subject=InfoSubject(full_name=str(subject["full_name"]), register_masked=str(subject["register_masked"])),
            summary=[InfoSummaryItem(label=s["label"], value=s["value"], tone=s.get("tone")) for s in data["summary"]],
            sections=[
                InfoSection(title=s["title"], columns=s["columns"], rows=s["rows"], empty=s.get("empty"))
                for s in data["sections"]
            ],
            income=data.get("income"),
        )
    except (KeyError, TypeError) as e:
        raise ExternalServiceError(f"{source}: unexpected response shape") from e


class ZmsHttpAdapter(IExternalInfoAdapter):
    """PLACEHOLDER skeleton — see the module docstring."""

    source: InfoSource = "zms"
    PATH = "/credit-info"  # assumed

    def __init__(self, base_url: str, *, timeout_s: float = 15.0, retries: int = 2, **client_kwargs: Any):
        self._client = JsonSourceClient(base_url, name="ЗМС", timeout_s=timeout_s, retries=retries, **client_kwargs)

    async def fetch(self, register: RegisterNo) -> InfoFetchResult | None:
        data = await self._client.post(self.PATH, {"register_no": register.value})
        return None if data is None else parse_info_result(self.source, data)
