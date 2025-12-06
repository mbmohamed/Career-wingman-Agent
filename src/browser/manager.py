"""
Gestionnaire de navigateur Playwright pour Career Wingman.

Fournit une interface de haut niveau pour:
- Lancer le navigateur en mode headful (JAMAIS headless)
- Gérer l'authentification via cookies persistants
- Effectuer des actions avec mouvements humains
- Gérer les erreurs de sélecteurs CSS robustement
"""

import json
from pathlib import Path
from typing import Optional, Any, Dict
from contextlib import contextmanager

from playwright.sync_api import (
    sync_playwright,
    Playwright,
    Browser,
    BrowserContext,
    Page,
    TimeoutError as PlaywrightTimeout,
    Error as PlaywrightError,
)

from src.config import settings, Settings
from src.browser.stealth import apply_stealth, get_stealth_args, get_context_options
from src.utils.delays import stochastic_delay, micro_pause
from src.utils.mouse import human_move, human_click
from src.utils.logging_config import get_logger

logger = get_logger("browser.manager")


class BrowserManager:
    """
    Gestionnaire de navigateur Playwright avec techniques anti-bot.

    Cette classe encapsule toute la logique de navigation:
    - Lancement du navigateur visible (headful)
    - Persistance de session via cookies
    - Actions sécurisées avec gestion d'erreurs
    - Mouvements de souris humains

    Attributes:
        settings: Configuration de l'application.
        playwright: Instance Playwright.
        browser: Instance du navigateur Chrome.
        context: Contexte avec cookies/session.
        page: Page active.

    Example:
        >>> with BrowserManager() as bm:
        ...     bm.navigate("https://linkedin.com")
        ...     bm.safe_click("#login-button")
    """

    def __init__(self, custom_settings: Optional[Settings] = None) -> None:
        """
        Initialise le gestionnaire de navigateur.

        Args:
            custom_settings: Configuration personnalisée (optionnel).
        """
        self.settings = custom_settings or settings
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

        logger.info("BrowserManager initialisé")

    @property
    def playwright(self) -> Playwright:
        """Retourne l'instance Playwright (lance si nécessaire)."""
        if self._playwright is None:
            raise RuntimeError("Playwright non démarré. Utilisez launch() d'abord.")
        return self._playwright

    @property
    def browser(self) -> Browser:
        """Retourne l'instance Browser."""
        if self._browser is None:
            raise RuntimeError("Navigateur non lancé. Utilisez launch() d'abord.")
        return self._browser

    @property
    def context(self) -> BrowserContext:
        """Retourne le contexte actif."""
        if self._context is None:
            raise RuntimeError("Contexte non créé. Utilisez launch() d'abord.")
        return self._context

    @property
    def page(self) -> Page:
        """Retourne la page active."""
        if self._page is None:
            raise RuntimeError("Aucune page active. Utilisez launch() d'abord.")
        return self._page

    def launch(self, restore_auth: bool = True) -> Page:
        """
        Lance le navigateur Chrome en mode headful.

        Cette méthode:
        1. Démarre Playwright
        2. Lance Chromium avec les flags anti-détection
        3. Crée un contexte avec stealth
        4. Restaure la session si auth.json existe

        Args:
            restore_auth: Si True, restaure les cookies depuis auth.json.

        Returns:
            La page active prête à l'emploi.

        Raises:
            RuntimeError: Si headless=True est détecté.
        """
        # SÉCURITÉ: Vérifier que headless est bien False
        if self.settings.browser_headless:
            raise RuntimeError(
                " ERREUR CRITIQUE: headless=True est INTERDIT! "
                "Le navigateur DOIT être visible pour éviter la détection."
            )

        logger.info(" Lancement du navigateur...")

        # Démarrer Playwright
        self._playwright = sync_playwright().start()

        # Arguments Chromium pour le stealth
        launch_args = get_stealth_args()

        # Lancer le navigateur (TOUJOURS visible)
        self._browser = self._playwright.chromium.launch(
            headless=False,  # JAMAIS True!
            slow_mo=self.settings.browser_slow_mo,
            args=launch_args,
        )

        logger.info(" Navigateur lancé (mode headful)")

        # Créer le contexte avec options stealth
        context_options = get_context_options()

        # Restaurer la session si disponible
        if restore_auth and self._auth_exists():
            context_options["storage_state"] = str(self.settings.auth_storage_path)
            logger.info(" Session restaurée depuis auth.json")

        self._context = self._browser.new_context(**context_options)

        # Appliquer les scripts anti-détection
        apply_stealth(self._context)

        # Créer la page
        self._page = self._context.new_page()

        # Configurer les timeouts
        self._page.set_default_timeout(self.settings.browser_timeout)
        self._page.set_default_navigation_timeout(self.settings.browser_timeout)

        logger.info(" Page créée et configurée")

        return self._page

    def _auth_exists(self) -> bool:
        """Vérifie si le fichier d'authentification existe."""
        return self.settings.auth_storage_path.exists()

    def save_auth(self) -> None:
        """
        Sauvegarde l'état d'authentification (cookies + localStorage).

        Cette méthode doit être appelée après une connexion manuelle
        réussie pour persister la session.

        Example:
            >>> bm.navigate("https://linkedin.com/login")
            >>> input("Connectez-vous manuellement, puis appuyez sur Entrée...")
            >>> bm.save_auth()
        """
        if self._context is None:
            raise RuntimeError("Aucun contexte actif pour sauvegarder.")

        try:
            # Créer le répertoire parent si nécessaire
            self.settings.auth_storage_path.parent.mkdir(parents=True, exist_ok=True)

            # Sauvegarder l'état complet
            self._context.storage_state(path=str(self.settings.auth_storage_path))

            logger.info(f" Session sauvegardée dans {self.settings.auth_storage_path}")
        except Exception as e:
            logger.error(f" Échec sauvegarde session: {e}")
            raise

    def navigate(self, url: str, wait_until: str = "domcontentloaded") -> bool:
        """
        Navigue vers une URL avec gestion d'erreurs.

        Args:
            url: URL de destination.
            wait_until: Condition d'attente (load, domcontentloaded, networkidle).

        Returns:
            True si la navigation a réussi.
        """
        try:
            logger.info(f" Navigation vers {url}")
            self.page.goto(url, wait_until=wait_until)

            # Petite pause humaine après navigation
            stochastic_delay(mu=1.5, sigma=0.3)

            return True
        except PlaywrightTimeout:
            logger.warning(f"⏱ Timeout navigation vers {url}")
            return False
        except PlaywrightError as e:
            logger.error(f" Erreur navigation: {e}")
            return False

    def safe_click(
        self,
        selector: str,
        human_like: bool = True,
        timeout: int = 5000,
        fallback_selectors: Optional[list[str]] = None,
    ) -> bool:
        """
        Effectue un clic sécurisé sur un élément.

        Cette méthode:
        1. Attend que l'élément soit visible
        2. Déplace la souris de façon humaine (optionnel)
        3. Clique sur l'élément
        4. Gère les erreurs avec fallback

        Args:
            selector: Sélecteur CSS principal.
            human_like: Si True, utilise les mouvements de souris Bézier.
            timeout: Timeout en ms.
            fallback_selectors: Sélecteurs alternatifs si le principal échoue.

        Returns:
            True si le clic a réussi.

        Example:
            >>> success = bm.safe_click(
            ...     "#apply-button",
            ...     fallback_selectors=[".jobs-apply-button", "[data-test='apply']"]
            ... )
        """
        selectors_to_try = [selector] + (fallback_selectors or [])

        for sel in selectors_to_try:
            try:
                logger.debug(f" Tentative clic sur {sel}")

                if human_like:
                    # Utiliser notre fonction de clic humain
                    success = human_click(self.page, sel, timeout)
                    if success:
                        logger.info(f" Clic réussi sur {sel}")
                        return True
                else:
                    # Clic Playwright standard
                    self.page.click(sel, timeout=timeout)
                    logger.info(f" Clic réussi sur {sel}")
                    return True

            except PlaywrightTimeout:
                logger.debug(f"⏱ Timeout pour {sel}, essai suivant...")
                continue
            except PlaywrightError as e:
                logger.debug(f" Erreur pour {sel}: {e}")
                continue

        logger.warning(f" Aucun sélecteur n'a fonctionné parmi: {selectors_to_try}")
        return False

    def safe_fill(
        self,
        selector: str,
        value: str,
        clear_first: bool = True,
        timeout: int = 5000,
    ) -> bool:
        """
        Remplit un champ de formulaire de façon sécurisée.

        Args:
            selector: Sélecteur CSS du champ.
            value: Valeur à saisir.
            clear_first: Si True, efface le champ avant de taper.
            timeout: Timeout en ms.

        Returns:
            True si la saisie a réussi.
        """
        try:
            element = self.page.wait_for_selector(selector, timeout=timeout, state="visible")
            if element is None:
                return False

            # Déplacer la souris vers le champ
            box = element.bounding_box()
            if box:
                human_move(self.page, int(box["x"] + box["width"] / 2), int(box["y"] + box["height"] / 2))

            # Petit délai avant de taper
            micro_pause(100, 300)

            if clear_first:
                element.fill("")  # Effacer
                micro_pause(50, 150)

            # Taper caractère par caractère avec délais variables
            element.click()
            for char in value:
                self.page.keyboard.type(char, delay=50 + (50 * (0.5 - 0.5)))
                # Variation subtile dans la vitesse de frappe

            logger.info(f" Champ {selector} rempli")
            return True

        except PlaywrightTimeout:
            logger.warning(f"⏱ Timeout pour {selector}")
            return False
        except PlaywrightError as e:
            logger.error(f" Erreur remplissage {selector}: {e}")
            return False

    def scroll_to_element(self, selector: str, timeout: int = 5000) -> bool:
        """
        Scrolle jusqu'à un élément de façon humaine.

        Args:
            selector: Sélecteur CSS de l'élément cible.
            timeout: Timeout en ms.

        Returns:
            True si l'élément a été trouvé et scrollé.
        """
        try:
            element = self.page.wait_for_selector(selector, timeout=timeout)
            if element:
                element.scroll_into_view_if_needed()
                stochastic_delay(mu=0.8, sigma=0.2)
                return True
            return False
        except PlaywrightTimeout:
            return False

    def wait_for_navigation(self, timeout: int = 30000) -> bool:
        """Attend la fin de la navigation."""
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=timeout)
            return True
        except PlaywrightTimeout:
            return False

    def get_text(self, selector: str, timeout: int = 5000) -> Optional[str]:
        """
        Récupère le texte d'un élément.

        Args:
            selector: Sélecteur CSS.
            timeout: Timeout en ms.

        Returns:
            Le texte de l'élément ou None si non trouvé.
        """
        try:
            element = self.page.wait_for_selector(selector, timeout=timeout)
            if element:
                return element.text_content()
            return None
        except PlaywrightTimeout:
            return None

    def is_logged_in(self) -> bool:
        """
        Vérifie si l'utilisateur est connecté à LinkedIn.

        Returns:
            True si connecté (présence du menu profil).
        """
        # Sélecteurs typiques indiquant une session active
        logged_in_selectors = [
            ".global-nav__me-photo",  # Photo de profil
            "[data-test-global-nav-me]",  # Menu "Me"
            ".feed-identity-module",  # Module identité sur le feed
        ]

        for selector in logged_in_selectors:
            try:
                element = self.page.query_selector(selector)
                if element:
                    logger.info(" Utilisateur connecté à LinkedIn")
                    return True
            except Exception:
                continue

        logger.info(" Utilisateur non connecté")
        return False

    def close(self) -> None:
        """
        Ferme proprement le navigateur et libère les ressources.

        Cette méthode doit toujours être appelée à la fin de l'utilisation.
        """
        try:
            if self._page:
                self._page.close()
                self._page = None

            if self._context:
                self._context.close()
                self._context = None

            if self._browser:
                self._browser.close()
                self._browser = None

            if self._playwright:
                self._playwright.stop()
                self._playwright = None

            logger.info(" Navigateur fermé proprement")
        except Exception as e:
            logger.error(f" Erreur fermeture navigateur: {e}")

    def __enter__(self) -> "BrowserManager":
        """Support du context manager (with statement)."""
        self.launch()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Ferme le navigateur à la sortie du context manager."""
        self.close()


@contextmanager
def browser_session(restore_auth: bool = True):
    """
    Context manager pour une session navigateur.

    Usage simplifié pour les scripts one-shot.

    Args:
        restore_auth: Si True, restaure les cookies.

    Yields:
        BrowserManager configuré et prêt.

    Example:
        >>> with browser_session() as bm:
        ...     bm.navigate("https://linkedin.com")
    """
    manager = BrowserManager()
    try:
        manager.launch(restore_auth=restore_auth)
        yield manager
    finally:
        manager.close()
