"""GET /api/portfolio: disbursements, counts and NPL per month (dashboard PortfolioChart)."""

from typing import Annotated

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, Query

from src.api.schemas.application import PortfolioResponse
from src.config.dependency import Container
from src.domain.modules.application.service import IPortfolioService

router = APIRouter(tags=["portfolio"])


@router.get("/portfolio", response_model=PortfolioResponse)
@inject
async def portfolio(
    months: Annotated[int, Query(ge=1, le=24)] = 6,
    service: IPortfolioService = Depends(Provide[Container.portfolio_service]),
) -> PortfolioResponse:
    s = await service.stats(months)
    return PortfolioResponse(months=s.months, disbursed_mln=s.disbursed_mln, counts=s.counts, npl_pct=s.npl_pct)
