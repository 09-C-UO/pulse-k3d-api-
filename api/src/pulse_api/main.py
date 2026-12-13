import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from redis.asyncio import Redis

from pulse_api.config import get_settings
from pulse_api.models import Target, TargetIn, WhoAmI

TARGETS_KEY = "pulse:targets"
HITS_KEY = "pulse:hits"
VERSION = version("pulse-api")
# Dans un pod, le hostname est le nom du pod : c'est ce qui rend le load balancing visible.
POD_NAME = socket.gethostname()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        yield
    finally:
        await app.state.redis.aclose()


app = FastAPI(title="Pulse API", version=VERSION, lifespan=lifespan)


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


RedisDep = Annotated[Redis, Depends(get_redis)]


@app.get("/")
async def whoami(redis: RedisDep) -> WhoAmI:
    """Compteur partagé (dans Redis) + nom du pod qui répond."""
    hits = await redis.incr(HITS_KEY)
    return WhoAmI(service=get_settings().service_name, version=VERSION, pod=POD_NAME, hits=hits)


@app.get("/healthz", include_in_schema=False)
async def healthz() -> dict[str, str]:
    """Liveness : le process répond. Ne dépend de rien d'autre."""
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
async def readyz(redis: RedisDep, response: Response) -> dict[str, str]:
    """Readiness : le pod peut servir du trafic seulement si Redis répond."""
    try:
        await redis.ping()
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "redis unavailable"}
    return {"status": "ready"}


@app.post("/targets", status_code=status.HTTP_201_CREATED)
async def create_target(payload: TargetIn, redis: RedisDep) -> Target:
    target = Target(**payload.model_dump())
    await redis.hset(TARGETS_KEY, str(target.id), target.model_dump_json())
    return target


@app.get("/targets")
async def list_targets(redis: RedisDep) -> list[Target]:
    raw = await redis.hvals(TARGETS_KEY)
    targets = [Target.model_validate_json(item) for item in raw]
    return sorted(targets, key=lambda t: t.created_at)


@app.get("/targets/{target_id}")
async def get_target(target_id: UUID, redis: RedisDep) -> Target:
    raw = await redis.hget(TARGETS_KEY, str(target_id))
    if raw is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "target not found")
    return Target.model_validate_json(raw)


@app.delete("/targets/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_target(target_id: UUID, redis: RedisDep) -> None:
    if not await redis.hdel(TARGETS_KEY, str(target_id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "target not found")
