"""
Configuration centralisée pour Career Wingman.

Utilise Pydantic Settings pour la validation et le chargement
des variables d'environnement depuis .env.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Chemin racine du projet (parent du dossier src/)
PROJECT_ROOT = Path(__file__).parent.parent.resolve()


class Settings(BaseSettings):
    """Configuration principale de l'application."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ==================== Browser Settings ====================
    browser_headless: bool = Field(
        default=False,
        description="DOIT être False. Le navigateur doit toujours être visible.",
    )
    browser_slow_mo: int = Field(
        default=0,
        description="Délai en ms entre chaque action Playwright (debug).",
    )
    browser_timeout: int = Field(
        default=30000,
        description="Timeout par défaut en ms pour les opérations Playwright.",
    )

    # ==================== Delay Settings (Stochastic) ====================
    delay_mu: float = Field(
        default=3.5,
        description="Moyenne (mu) pour la loi normale des délais.",
        ge=0.5,
    )
    delay_sigma: float = Field(
        default=0.8,
        description="Écart-type (sigma) pour la loi normale des délais.",
        ge=0.1,
    )
    delay_min: float = Field(
        default=0.5,
        description="Délai minimum en secondes (troncature).",
        ge=0.1,
    )

    # ==================== Mouse Settings ====================
    mouse_speed_factor: float = Field(
        default=1.0,
        description="Facteur de vitesse de la souris (1.0 = normal).",
        ge=0.1,
        le=3.0,
    )
    mouse_overshoot_enabled: bool = Field(
        default=True,
        description="Activer le dépassement léger de la cible.",
    )
    mouse_overshoot_pixels: int = Field(
        default=8,
        description="Pixels de dépassement maximum.",
        ge=0,
        le=20,
    )

    # ==================== Path Settings ====================
    auth_storage_path: Path = Field(
        default=PROJECT_ROOT / "data" / "auth" / "auth.json",
        description="Chemin vers le fichier de stockage d'authentification.",
    )
    logs_dir: Path = Field(
        default=PROJECT_ROOT / "logs",
        description="Répertoire des fichiers de log.",
    )

    # ==================== LinkedIn Settings ====================
    linkedin_daily_limit: int = Field(
        default=20,
        description="Nombre maximum de candidatures par jour.",
        ge=1,
        le=50,
    )
    linkedin_base_url: str = Field(
        default="https://www.linkedin.com",
        description="URL de base LinkedIn.",
    )

    # ==================== OpenAI Settings (Phase 2+) ====================
    openai_api_key: str = Field(
        default="",
        description="Clé API OpenAI pour GPT-4o.",
    )
    openai_model: str = Field(
        default="gpt-4o",
        description="Modèle OpenAI à utiliser.",
    )

    # ==================== Logging Settings ====================
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        description="Niveau de log minimum.",
    )

    @field_validator("browser_headless", mode="before")
    @classmethod
    def validate_headless(cls, v: bool) -> bool:
        """Force headless à False pour la sécurité anti-bot."""
        if v is True:
            import warnings

            warnings.warn(
                " browser_headless=True est INTERDIT! Forcé à False.",
                UserWarning,
                stacklevel=2,
            )
            return False
        return v

    @field_validator("auth_storage_path", "logs_dir", mode="before")
    @classmethod
    def resolve_paths(cls, v: str | Path) -> Path:
        """Convertit les chemins en Path absolus."""
        path = Path(v)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path.resolve()


# Instance singleton des paramètres
settings = Settings()


def ensure_directories() -> None:
    """Crée les répertoires nécessaires s'ils n'existent pas."""
    settings.auth_storage_path.parent.mkdir(parents=True, exist_ok=True)
    settings.logs_dir.mkdir(parents=True, exist_ok=True)


# Créer les répertoires au chargement du module
ensure_directories()
