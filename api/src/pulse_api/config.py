from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration lue dans les variables d'environnement préfixées PULSE_.

    Dans Kubernetes, ces variables viendront d'une ConfigMap.
    """

    model_config = SettingsConfigDict(env_prefix="PULSE_")

    redis_url: str = "redis://localhost:6379/0"
    service_name: str = "pulse-api"
    # Fournie par le déploiement (tag de l'image), pas par les métadonnées du paquet :
    # l'image copie le code sans l'installer comme paquet.
    version: str = "dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()
