from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, HttpUrl


class TargetIn(BaseModel):
    """Ce que le client envoie pour enregistrer une cible."""

    name: str = Field(min_length=1, max_length=100)
    url: HttpUrl
    interval_seconds: int = Field(default=60, ge=10, le=3600)


class Target(TargetIn):
    """Une cible telle qu'elle est stockée dans Redis."""

    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class WhoAmI(BaseModel):
    """Réponse de GET / : montre quel pod a traité la requête."""

    service: str
    version: str
    pod: str
    hits: int
