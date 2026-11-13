async def test_health_reports_engine_not_url(client) -> None:  # type: ignore[no-untyped-def]
    r = await client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body == {"status": "ok", "db": "custom", "db_ok": True}
    assert "sqlite" not in r.text and "password" not in r.text


async def test_unknown_service_is_501_not_500(app) -> None:  # type: ignore[no-untyped-def]
    """A service with no implementation wired answers 501 (error handler), not a crash."""
    import httpx
    from dependency_injector.wiring import Provide, inject
    from fastapi import APIRouter, Depends

    from src.config.dependency import Container
    from src.domain.modules.case.service import ICaseService

    router = APIRouter()

    @router.get("/api/_probe")
    @inject
    async def probe(svc: ICaseService = Depends(Provide[Container.case_service])) -> dict[str, str]:
        return {"never": "reached"}

    from dependency_injector import providers

    app.include_router(router)
    app.state.container.case_service.override(providers.Dependency(instance_of=ICaseService))
    app.state.container.wire(modules=[__name__])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/api/_probe")
    assert r.status_code == 501
