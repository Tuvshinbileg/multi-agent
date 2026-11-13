from src.domain.modules.application.entity import PortfolioStats
from src.domain.modules.application.service import IPortfolioService
from src.domain.shared.unit_of_work import IUnitOfWork


class PortfolioService(IPortfolioService):
    def __init__(self, uow: IUnitOfWork):
        self._uow = uow

    async def stats(self, months: int = 6) -> PortfolioStats:
        async with self._uow as uow:
            return await uow.applications.portfolio(months)
