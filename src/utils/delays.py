"""
Temporisation stochastique pour Career Wingman.

Implémente des délais humains basés sur des distributions
statistiques (loi normale tronquée) pour éviter la détection.

INTERDICTION d'utiliser time.sleep(x) avec des valeurs fixes!
"""

import random
import time
from typing import Optional

from src.config import settings


def stochastic_delay(
    mu: Optional[float] = None,
    sigma: Optional[float] = None,
    min_delay: Optional[float] = None,
) -> float:
    """
    Génère et applique un délai humain via loi normale tronquée.

    La distribution normale est tronquée à min_delay pour éviter
    les délais trop courts qui seraient suspects.

    Args:
        mu: Moyenne du délai (défaut: config). Ex: 3.5 secondes.
        sigma: Écart-type (défaut: config). Ex: 0.8 secondes.
        min_delay: Délai minimum (défaut: config). Ex: 0.5 secondes.

    Returns:
        Le délai réellement appliqué en secondes.

    Example:
        >>> delay = stochastic_delay(mu=2.0, sigma=0.5)
        >>> # Délai entre ~0.5 et ~3.5 secondes, centré sur 2.0
    """
    _mu = mu if mu is not None else settings.delay_mu
    _sigma = sigma if sigma is not None else settings.delay_sigma
    _min = min_delay if min_delay is not None else settings.delay_min

    # Générer un délai avec loi normale tronquée
    delay = max(_min, random.gauss(_mu, _sigma))

    # Ajouter une petite variation supplémentaire (anti-pattern)
    jitter = random.uniform(-0.1, 0.1) * delay
    delay = max(_min, delay + jitter)

    time.sleep(delay)
    return delay


def micro_pause(min_ms: int = 100, max_ms: int = 500) -> float:
    """
    Applique une micro-pause entre les actions rapides.

    Simule les petits temps de réaction humains entre les clics,
    déplacements de souris, etc.

    Args:
        min_ms: Délai minimum en millisecondes.
        max_ms: Délai maximum en millisecondes.

    Returns:
        Le délai appliqué en secondes.

    Example:
        >>> micro_pause()  # Pause de 100-500ms
        >>> micro_pause(50, 200)  # Pause plus courte
    """
    delay_ms = random.randint(min_ms, max_ms)
    delay_s = delay_ms / 1000.0
    time.sleep(delay_s)
    return delay_s


def reading_pause(text_length: int, wpm: int = 200) -> float:
    """
    Simule une pause de lecture proportionnelle au texte.

    Un humain lit ~200-300 mots par minute. Cette fonction
    calcule un délai réaliste basé sur la longueur du texte.

    Args:
        text_length: Nombre de caractères du texte.
        wpm: Mots par minute (vitesse de lecture).

    Returns:
        Le délai appliqué en secondes.

    Example:
        >>> reading_pause(500)  # ~500 caractères, ~2-3 secondes
    """
    # Estimation: ~5 caractères par mot en moyenne
    word_count = text_length / 5
    minutes = word_count / wpm
    base_delay = minutes * 60  # Convertir en secondes

    # Ajouter une variation de ±20%
    variation = random.uniform(0.8, 1.2)
    delay = base_delay * variation

    # Limites raisonnables
    delay = max(1.0, min(delay, 30.0))  # Entre 1 et 30 secondes

    time.sleep(delay)
    return delay


def think_pause() -> float:
    """
    Simule une pause de réflexion (décision à prendre).

    Utilisé avant des actions importantes comme cliquer sur
    "Apply" ou remplir un formulaire.

    Returns:
        Le délai appliqué en secondes (2-6 secondes).
    """
    delay = random.gauss(4.0, 1.0)
    delay = max(2.0, min(delay, 6.0))
    time.sleep(delay)
    return delay


def scroll_pause() -> float:
    """
    Simule une pause après un scroll.

    Les humains ne scrollent pas de façon continue - ils
    s'arrêtent pour lire le contenu.

    Returns:
        Le délai appliqué en secondes (1-4 secondes).
    """
    delay = random.gauss(2.5, 0.8)
    delay = max(1.0, min(delay, 4.0))
    time.sleep(delay)
    return delay
