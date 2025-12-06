"""
Nœud Scout - Scraping des offres LinkedIn.

Ce nœud récupère les offres d'emploi depuis LinkedIn
en utilisant les techniques de navigation stealth.

CRITIQUE: Les sélecteurs CSS LinkedIn changent fréquemment.
Chaque sélecteur a plusieurs fallbacks.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
import hashlib

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout

from src.browser.manager import BrowserManager
from src.graph.schemas import JobPost
from src.graph.nodes.utils import update_stats
from src.utils.delays import stochastic_delay, scroll_pause, micro_pause
from src.utils.mouse import human_move
from src.utils.logging_config import get_logger
from src.config import settings

logger = get_logger("graph.nodes.scout")


# ============================================================
# SÉLECTEURS CSS LINKEDIN (avec fallbacks)
# ============================================================

# Container de la liste des jobs
JOB_LIST_SELECTORS = [
    ".jobs-search-results-list",
    ".jobs-search__results-list",
    "[data-job-search-results]",
    ".scaffold-layout__list",
]

# Carte individuelle de job
JOB_CARD_SELECTORS = [
    ".job-card-container",
    ".jobs-search-results__list-item",
    ".job-card-list__entity-lockup",
    "[data-occludable-job-id]",
    ".ember-view.jobs-search-results__list-item",
]

# Titre du job
JOB_TITLE_SELECTORS = [
    ".job-card-list__title",
    ".job-card-container__link",
    "a[data-control-name='job_card_title']",
    ".artdeco-entity-lockup__title a",
    ".job-card-container__company-name + a",
]

# Nom de l'entreprise
COMPANY_SELECTORS = [
    ".job-card-container__primary-description",
    ".job-card-container__company-name",
    ".artdeco-entity-lockup__subtitle",
    "[data-test-company-name]",
]

# Localisation
LOCATION_SELECTORS = [
    ".job-card-container__metadata-item",
    ".artdeco-entity-lockup__caption",
    ".job-card-container__metadata-wrapper li",
]

# ID du job
JOB_ID_SELECTORS = [
    "[data-job-id]",
    "[data-occludable-job-id]",
    "[data-entity-urn]",
]

# Bouton Easy Apply
EASY_APPLY_SELECTORS = [
    ".jobs-apply-button",
    "[data-job-id] .jobs-apply-button--top-card",
    ".jobs-s-apply button",
    "[aria-label*='Apply']",
]


def _build_search_url(keywords: List[str], location: str) -> str:
    """
    Construit l'URL de recherche LinkedIn avec filtres.

    Args:
        keywords: Mots-clés de recherche.
        location: Localisation souhaitée.

    Returns:
        URL formatée avec paramètres.
    """
    from urllib.parse import urlencode, quote_plus

    # Joindre les keywords
    keywords_str = " ".join(keywords) if keywords else "Developer"

    params = {
        "keywords": keywords_str,
        "location": location,
        "f_AL": "true",  # Easy Apply filter
        "f_TPR": "r86400",  # Last 24 hours (optionnel)
        "sortBy": "R",  # Most relevant
    }

    base_url = "https://www.linkedin.com/jobs/search/"
    return f"{base_url}?{urlencode(params, quote_via=quote_plus)}"


def _extract_job_id(element, page: Page) -> Optional[str]:
    """
    Extrait l'ID unique d'une offre.

    Args:
        element: Élément DOM de la job card.
        page: Page Playwright.

    Returns:
        ID du job ou None.
    """
    try:
        # Essayer data-job-id
        job_id = element.get_attribute("data-job-id")
        if job_id:
            return job_id

        # Essayer data-occludable-job-id
        job_id = element.get_attribute("data-occludable-job-id")
        if job_id:
            return job_id

        # Essayer data-entity-urn
        urn = element.get_attribute("data-entity-urn")
        if urn and "jobPosting:" in urn:
            return urn.split("jobPosting:")[-1]

        # Générer un hash basé sur le contenu
        text = element.text_content() or ""
        return hashlib.md5(text.encode()).hexdigest()[:12]

    except Exception as e:
        logger.debug(f"Erreur extraction ID: {e}")
        return None


def _extract_text_with_fallbacks(element, selectors: List[str]) -> str:
    """
    Extrait le texte d'un élément avec plusieurs sélecteurs fallback.

    Args:
        element: Élément parent.
        selectors: Liste de sélecteurs à essayer.

    Returns:
        Texte extrait ou chaîne vide.
    """
    for selector in selectors:
        try:
            sub = element.query_selector(selector)
            if sub:
                text = sub.text_content()
                if text and text.strip():
                    return text.strip()
        except Exception:
            continue
    return ""


def _parse_job_card(element, page: Page, base_url: str) -> Optional[JobPost]:
    """
    Parse une carte d'offre d'emploi.

    Args:
        element: Élément DOM de la carte.
        page: Page Playwright.
        base_url: URL de base LinkedIn.

    Returns:
        JobPost ou None si parsing échoue.
    """
    try:
        # Extraire l'ID
        job_id = _extract_job_id(element, page)
        if not job_id:
            logger.debug("Impossible d'extraire l'ID du job")
            return None

        # Extraire le titre
        title = _extract_text_with_fallbacks(element, JOB_TITLE_SELECTORS)
        if not title:
            # Essayer de récupérer via aria-label
            link = element.query_selector("a")
            if link:
                title = link.get_attribute("aria-label") or ""
                title = title.replace("View ", "").replace(" job", "").strip()

        if not title:
            logger.debug(f"Pas de titre pour job {job_id}")
            return None

        # Extraire l'entreprise
        company = _extract_text_with_fallbacks(element, COMPANY_SELECTORS)
        if not company:
            company = "Entreprise non spécifiée"

        # Extraire la localisation
        location = _extract_text_with_fallbacks(element, LOCATION_SELECTORS)
        if not location:
            location = "Non spécifié"

        # Détecter le type remote
        remote_type = None
        location_lower = location.lower()
        if "remote" in location_lower or "télétravail" in location_lower:
            remote_type = "Remote"
        elif "hybrid" in location_lower or "hybride" in location_lower:
            remote_type = "Hybrid"
        elif "on-site" in location_lower or "sur site" in location_lower:
            remote_type = "On-site"

        # Construire l'URL
        link = element.query_selector("a")
        job_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
        if link:
            href = link.get_attribute("href")
            if href and "linkedin.com" in href:
                job_url = href

        # Vérifier Easy Apply
        easy_apply = element.query_selector(".jobs-apply-button") is not None

        # Date de publication (si visible)
        posted_date = None
        time_elem = element.query_selector("time")
        if time_elem:
            posted_date = time_elem.get_attribute("datetime") or time_elem.text_content()

        return JobPost(
            id=job_id,
            url=job_url,
            title=title,
            company=company,
            location=location,
            remote_type=remote_type,
            description="",  # Sera rempli si on ouvre le détail
            easy_apply=easy_apply,
            posted_date=posted_date,
            scraped_at=datetime.now(),
        )

    except Exception as e:
        logger.error(f"Erreur parsing job card: {e}")
        return None


def _scroll_and_load_jobs(page: Page, max_scroll: int = 5) -> None:
    """
    Scrolle pour charger plus d'offres (scroll infini LinkedIn).

    Args:
        page: Page Playwright.
        max_scroll: Nombre maximum de scrolls.
    """
    for i in range(max_scroll):
        logger.debug(f"Scroll {i + 1}/{max_scroll}")

        # Scroll vers le bas
        page.evaluate("window.scrollBy(0, window.innerHeight * 0.8)")

        # Pause humaine
        scroll_pause()

        # Vérifier si on a atteint la fin
        try:
            end_marker = page.query_selector(".jobs-search-no-results")
            if end_marker:
                logger.info("Fin de la liste atteinte")
                break
        except Exception:
            pass


def _find_job_cards(page: Page) -> list:
    """
    Trouve toutes les cartes de job avec fallbacks de sélecteurs.

    Args:
        page: Page Playwright.

    Returns:
        Liste d'éléments DOM.
    """
    for selector in JOB_CARD_SELECTORS:
        try:
            cards = page.query_selector_all(selector)
            if cards:
                logger.debug(f"Trouvé {len(cards)} jobs avec '{selector}'")
                return cards
        except Exception as e:
            logger.debug(f"Sélecteur '{selector}' échoué: {e}")
            continue

    logger.warning("Aucun sélecteur de job card n'a fonctionné")
    return []


def scout_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Nœud Scout - Récupère les offres LinkedIn.

    Ce nœud:
    1. Construit l'URL de recherche avec les préférences
    2. Navigue vers LinkedIn (avec session restaurée)
    3. Scrolle pour charger les offres
    4. Parse les job cards
    5. Filtre les doublons (vs processed_job_ids)

    Args:
        state: État actuel du graphe.

    Returns:
        Mise à jour avec job_queue remplie.
    """
    keywords = state.get("search_keywords", [])
    location = state.get("search_location", "France")
    processed_ids = state.get("processed_job_ids", [])
    user_profile = state.get("user_profile")

    logger.info(" Scout: Démarrage du scraping LinkedIn")
    logger.info(f"   Keywords: {keywords}")
    logger.info(f"   Location: {location}")

    jobs: List[JobPost] = []
    error_msg = None

    try:
        # Créer le browser manager
        browser_manager = BrowserManager()
        page = browser_manager.launch(restore_auth=True)

        # Vérifier l'authentification
        if not browser_manager.is_logged_in():
            logger.warning(" Session LinkedIn expirée")
            browser_manager.close()
            return {
                "job_queue": [],
                "should_continue": False,
                "error": "Session LinkedIn expirée. Relancez test_phase1.py --mode=login",
                **update_stats(state, errors=1, error_msg="Session expirée"),
            }

        # Construire et naviguer vers l'URL de recherche
        search_url = _build_search_url(keywords, location)
        logger.info(f" Navigation: {search_url[:80]}...")

        browser_manager.navigate(search_url)
        stochastic_delay(mu=3.0, sigma=0.8)

        # Attendre le chargement de la liste
        try:
            for selector in JOB_LIST_SELECTORS:
                try:
                    page.wait_for_selector(selector, timeout=10000)
                    logger.debug(f"Liste trouvée avec '{selector}'")
                    break
                except PlaywrightTimeout:
                    continue
        except Exception:
            logger.warning("Timeout attente liste jobs")

        # Scroll pour charger plus d'offres
        _scroll_and_load_jobs(page, max_scroll=3)

        # Trouver les cartes de job
        job_cards = _find_job_cards(page)
        logger.info(f" {len(job_cards)} cartes de job trouvées")

        # Parser chaque carte
        for card in job_cards:
            try:
                job = _parse_job_card(card, page, settings.linkedin_base_url)
                if job and job.id not in processed_ids:
                    # Vérifier les filtres utilisateur
                    if user_profile:
                        prefs = user_profile.preferences
                        # Vérifier blacklist
                        if job.company in prefs.blacklisted_companies:
                            logger.debug(f"Entreprise blacklistée: {job.company}")
                            continue

                    jobs.append(job)
                    logger.debug(f"   {job.title} @ {job.company}")
            except Exception as e:
                logger.debug(f"Erreur parsing carte: {e}")
                continue

        logger.info(f" Scout terminé: {len(jobs)} nouvelles offres")

        # Fermer le navigateur
        browser_manager.close()

    except Exception as e:
        error_msg = f"Erreur Scout: {str(e)}"
        logger.error(f" {error_msg}")
        return {
            "job_queue": jobs,
            "should_continue": len(jobs) > 0,
            "error": error_msg,
            **update_stats(state, scraped=len(jobs), errors=1, error_msg=error_msg),
        }

    return {
        "job_queue": jobs,
        "should_continue": len(jobs) > 0,
        "error": None,
        **update_stats(state, scraped=len(jobs)),
    }


def scout_node_mock(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Version mock du scout pour les tests (sans navigateur).

    Génère des offres fictives pour tester le reste du graphe.
    """
    logger.info(" Scout MOCK: Génération d'offres fictives")

    mock_jobs = [
        JobPost(
            id="mock-001",
            url="https://linkedin.com/jobs/view/mock-001",
            title="Python Developer",
            company="TechCorp",
            location="Paris, France",
            remote_type="Hybrid",
            description="We are looking for a Python developer with FastAPI experience.",
            easy_apply=True,
            scraped_at=datetime.now(),
        ),
        JobPost(
            id="mock-002",
            url="https://linkedin.com/jobs/view/mock-002",
            title="Senior Data Engineer",
            company="DataFlow SA",
            location="Remote",
            remote_type="Remote",
            description="5+ years experience with Spark, Python, and cloud platforms.",
            easy_apply=True,
            scraped_at=datetime.now(),
        ),
        JobPost(
            id="mock-003",
            url="https://linkedin.com/jobs/view/mock-003",
            title="Junior Frontend Developer",
            company="StartupXYZ",
            location="Lyon, France",
            remote_type="On-site",
            description="React and TypeScript knowledge required. Entry level position.",
            easy_apply=True,
            scraped_at=datetime.now(),
        ),
    ]

    logger.info(f" Scout MOCK terminé: {len(mock_jobs)} offres fictives")

    return {
        "job_queue": mock_jobs,
        "should_continue": True,
        "error": None,
        **update_stats(state, scraped=len(mock_jobs)),
    }
