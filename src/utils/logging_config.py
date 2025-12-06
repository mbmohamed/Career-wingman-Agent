"""
Configuration du logging pour Career Wingman.

Fournit un logging structuré avec:
- Fichier rotatif pour la persistance
- Console colorée pour le développement
- Format cohérent avec timestamps
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from src.config import settings

# Couleurs ANSI pour la console 
COLORS = {
    "DEBUG": "\033[36m",  # Cyan
    "INFO": "\033[32m",  # Vert
    "WARNING": "\033[33m",  # Jaune
    "ERROR": "\033[31m",  # Rouge
    "CRITICAL": "\033[35m",  # Magenta
    "RESET": "\033[0m",
}


class ColoredFormatter(logging.Formatter):
    """Formatter avec couleurs pour la console."""

    def format(self, record: logging.LogRecord) -> str:
        # Ajouter la couleur au niveau
        levelname = record.levelname
        if levelname in COLORS:
            record.levelname = f"{COLORS[levelname]}{levelname}{COLORS['RESET']}"

        result = super().format(record)

        # Restaurer le nom original (pour éviter les effets de bord)
        record.levelname = levelname
        return result


def setup_logging(
    name: str = "career_wingman",
    level: Optional[str] = None,
    log_file: Optional[Path] = None,
) -> logging.Logger:
    """
    Configure et retourne un logger.

    Args:
        name: Nom du logger.
        level: Niveau de log (DEBUG, INFO, WARNING, ERROR).
        log_file: Chemin du fichier de log (défaut: settings.logs_dir).

    Returns:
        Logger configuré.

    Example:
        >>> logger = setup_logging("browser")
        >>> logger.info("Navigateur lancé")
    """
    _level = level or settings.log_level
    _log_file = log_file or (settings.logs_dir / f"{name}.log")

    # Créer le logger
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, _level.upper()))

    # Éviter les handlers en double
    if logger.handlers:
        return logger

    # Format commun
    file_format = "[%(asctime)s] [%(levelname)s] [%(name)s] - %(message)s"
    console_format = "[%(levelname)s] %(name)s: %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    # === Handler Fichier (Rotatif) ===
    try:
        _log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            _log_file,
            maxBytes=5 * 1024 * 1024,  # 5 MB
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.DEBUG)  # Tout dans le fichier
        file_handler.setFormatter(logging.Formatter(file_format, date_format))
        logger.addHandler(file_handler)
    except Exception as e:
        print(f" Impossible de créer le fichier de log: {e}", file=sys.stderr)

    # === Handler Console (Coloré) ===
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, _level.upper()))
    console_handler.setFormatter(ColoredFormatter(console_format))
    logger.addHandler(console_handler)

    return logger


def get_logger(name: str = "career_wingman") -> logging.Logger:
    """
    Récupère un logger existant ou en crée un nouveau.

    Args:
        name: Nom du logger (préfixé automatiquement).

    Returns:
        Logger prêt à l'emploi.

    Example:
        >>> logger = get_logger("browser.manager")
        >>> logger.info("Action effectuée")
    """
    full_name = f"career_wingman.{name}" if not name.startswith("career_wingman") else name
    logger = logging.getLogger(full_name)

    # Si le logger n'a pas de handlers, configurer le parent
    if not logger.handlers and not logging.getLogger("career_wingman").handlers:
        setup_logging()

    return logger
