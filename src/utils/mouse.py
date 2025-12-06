"""
Mouvements de souris humains pour Career Wingman.

Implémente des trajectoires de souris basées sur les courbes
de Bézier avec overshoot et variations de vitesse pour
simuler le comportement moteur humain.

Les bots standards déplacent la souris en ligne droite instantanée.
Notre agent utilise des courbes naturelles avec accélération/décélération.
"""

import random
import math
from dataclasses import dataclass
from typing import List, Tuple, Optional

from playwright.sync_api import Page

from src.config import settings
from src.utils.delays import micro_pause


@dataclass
class Point:
    """Représente un point 2D."""

    x: float
    y: float

    def to_tuple(self) -> Tuple[float, float]:
        """Convertit en tuple (x, y)."""
        return (self.x, self.y)

    def distance_to(self, other: "Point") -> float:
        """Calcule la distance euclidienne vers un autre point."""
        return math.sqrt((self.x - other.x) ** 2 + (self.y - other.y) ** 2)


def bezier_curve(
    start: Point,
    end: Point,
    control1: Optional[Point] = None,
    control2: Optional[Point] = None,
    num_points: int = 30,
) -> List[Point]:
    """
    Génère une courbe de Bézier cubique entre deux points.

    Une courbe de Bézier cubique est définie par 4 points:
    - P0 (start): Point de départ
    - P1 (control1): Premier point de contrôle
    - P2 (control2): Deuxième point de contrôle
    - P3 (end): Point d'arrivée

    Args:
        start: Point de départ.
        end: Point d'arrivée.
        control1: Premier point de contrôle (généré si None).
        control2: Deuxième point de contrôle (généré si None).
        num_points: Nombre de points sur la courbe.

    Returns:
        Liste de points formant la courbe.
    """
    # Générer les points de contrôle aléatoires si non fournis
    if control1 is None or control2 is None:
        control1, control2 = _generate_control_points(start, end)

    points: List[Point] = []

    for i in range(num_points + 1):
        t = i / num_points

        # Formule de Bézier cubique: B(t) = (1-t)³P0 + 3(1-t)²tP1 + 3(1-t)t²P2 + t³P3
        x = (
            (1 - t) ** 3 * start.x
            + 3 * (1 - t) ** 2 * t * control1.x
            + 3 * (1 - t) * t**2 * control2.x
            + t**3 * end.x
        )
        y = (
            (1 - t) ** 3 * start.y
            + 3 * (1 - t) ** 2 * t * control1.y
            + 3 * (1 - t) * t**2 * control2.y
            + t**3 * end.y
        )

        points.append(Point(x, y))

    return points


def _generate_control_points(start: Point, end: Point) -> Tuple[Point, Point]:
    """
    Génère des points de contrôle réalistes pour une courbe de Bézier.

    Les points de contrôle sont placés de façon à créer une courbe
    naturelle avec une légère déviation par rapport à la ligne droite.
    """
    distance = start.distance_to(end)

    # Déviation latérale proportionnelle à la distance (max 30% de la distance)
    max_deviation = min(distance * 0.3, 100)

    # Direction perpendiculaire
    dx = end.x - start.x
    dy = end.y - start.y

    # Normaliser et rotation de 90 degrés pour obtenir la perpendiculaire
    length = math.sqrt(dx**2 + dy**2) or 1
    perp_x = -dy / length
    perp_y = dx / length

    # Premier point de contrôle (1/3 du chemin)
    t1 = random.uniform(0.2, 0.4)
    deviation1 = random.uniform(-max_deviation, max_deviation)
    control1 = Point(
        start.x + dx * t1 + perp_x * deviation1,
        start.y + dy * t1 + perp_y * deviation1,
    )

    # Deuxième point de contrôle (2/3 du chemin)
    t2 = random.uniform(0.6, 0.8)
    deviation2 = random.uniform(-max_deviation, max_deviation)
    control2 = Point(
        start.x + dx * t2 + perp_x * deviation2,
        start.y + dy * t2 + perp_y * deviation2,
    )

    return control1, control2


def _add_overshoot(points: List[Point], target: Point) -> List[Point]:
    """
    Ajoute un dépassement (overshoot) suivi d'une correction.

    Les humains dépassent souvent légèrement leur cible avant
    de corriger leur trajectoire.
    """
    if not settings.mouse_overshoot_enabled:
        return points

    max_overshoot = settings.mouse_overshoot_pixels

    # Direction du mouvement à la fin
    if len(points) < 2:
        return points

    last = points[-1]
    prev = points[-2]

    dx = last.x - prev.x
    dy = last.y - prev.y
    length = math.sqrt(dx**2 + dy**2) or 1

    # Normaliser la direction
    dir_x = dx / length
    dir_y = dy / length

    # Point de dépassement
    overshoot_dist = random.uniform(3, max_overshoot)
    overshoot = Point(
        target.x + dir_x * overshoot_dist,
        target.y + dir_y * overshoot_dist,
    )

    # Ajouter le dépassement et la correction
    points.append(overshoot)

    # Points de correction (retour vers la cible)
    correction_points = 3
    for i in range(1, correction_points + 1):
        t = i / correction_points
        corrected = Point(
            overshoot.x + (target.x - overshoot.x) * t,
            overshoot.y + (target.y - overshoot.y) * t,
        )
        points.append(corrected)

    return points


def _add_micro_tremor(points: List[Point], intensity: float = 0.5) -> List[Point]:
    """
    Ajoute de légers tremblements à la trajectoire.

    La main humaine n'est jamais parfaitement stable.
    """
    tremored: List[Point] = []

    for point in points:
        # Petit décalage aléatoire (0-1 pixel)
        tremor_x = random.gauss(0, intensity)
        tremor_y = random.gauss(0, intensity)
        tremored.append(Point(point.x + tremor_x, point.y + tremor_y))

    return tremored


def human_move(page: Page, target_x: int, target_y: int) -> None:
    """
    Déplace la souris de façon humaine vers les coordonnées cibles.

    Cette fonction combine:
    - Courbe de Bézier pour la trajectoire
    - Overshoot léger avec correction
    - Micro-tremblements
    - Vitesse variable (accélération/décélération)

    Args:
        page: Page Playwright active.
        target_x: Coordonnée X cible.
        target_y: Coordonnée Y cible.

    Example:
        >>> human_move(page, 500, 300)
        >>> page.click("#button")  # Clic après le déplacement
    """
    # Obtenir la position actuelle de la souris (estimation)
    # Playwright ne donne pas la position directement, on utilise le viewport
    viewport = page.viewport_size
    if viewport is None:
        viewport = {"width": 1920, "height": 1080}

    # Position de départ estimée (dernier mouvement ou centre)
    # Note: En production, on pourrait tracker la vraie position
    start_x = random.randint(int(viewport["width"] * 0.3), int(viewport["width"] * 0.7))
    start_y = random.randint(
        int(viewport["height"] * 0.3), int(viewport["height"] * 0.7)
    )

    start = Point(start_x, start_y)
    end = Point(target_x, target_y)

    # Calculer le nombre de points basé sur la distance
    distance = start.distance_to(end)
    base_points = max(20, min(int(distance / 10), 60))

    # Ajuster selon le facteur de vitesse
    num_points = int(base_points / settings.mouse_speed_factor)

    # Générer la courbe de Bézier
    points = bezier_curve(start, end, num_points=num_points)

    # Ajouter l'overshoot
    points = _add_overshoot(points, end)

    # Ajouter les tremblements
    points = _add_micro_tremor(points)

    # Exécuter le mouvement avec délais variables
    for i, point in enumerate(points):
        page.mouse.move(point.x, point.y)

        # Délai variable selon la position sur la courbe
        # Plus rapide au milieu, plus lent au début/fin
        progress = i / len(points)
        if progress < 0.2 or progress > 0.8:
            # Début ou fin: plus lent (accélération/décélération)
            delay_ms = random.randint(10, 25)
        else:
            # Milieu: plus rapide
            delay_ms = random.randint(3, 12)

        # Appliquer le facteur de vitesse
        delay_ms = int(delay_ms / settings.mouse_speed_factor)

        # Pause entre les mouvements (en secondes)
        import time

        time.sleep(delay_ms / 1000.0)


def human_click(page: Page, selector: str, timeout: int = 5000) -> bool:
    """
    Effectue un clic humain sur un élément.

    Combine le mouvement humain de souris avec le clic.

    Args:
        page: Page Playwright active.
        selector: Sélecteur CSS de l'élément cible.
        timeout: Timeout en ms pour trouver l'élément.

    Returns:
        True si le clic a réussi, False sinon.
    """
    try:
        # Attendre que l'élément soit visible
        element = page.wait_for_selector(selector, timeout=timeout, state="visible")
        if element is None:
            return False

        # Obtenir les coordonnées de l'élément
        box = element.bounding_box()
        if box is None:
            return False

        # Calculer un point aléatoire dans l'élément (pas toujours le centre)
        target_x = box["x"] + random.uniform(box["width"] * 0.2, box["width"] * 0.8)
        target_y = box["y"] + random.uniform(box["height"] * 0.3, box["height"] * 0.7)

        # Déplacer la souris de façon humaine
        human_move(page, int(target_x), int(target_y))

        # Petite pause avant le clic
        micro_pause(50, 150)

        # Cliquer
        page.mouse.click(target_x, target_y)

        return True

    except Exception:
        return False
