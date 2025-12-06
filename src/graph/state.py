"""
État central de l'agent LangGraph.

Définit l'AgentState qui traverse tous les nœuds du graphe.
Utilise TypedDict pour le typage statique.
"""

from typing import TypedDict, Optional, List, Literal, Annotated
from datetime import datetime

from src.profiler.schemas import UserProfile
from src.graph.schemas import JobPost, MatchResult, SessionStats


# Type pour les décisions
DecisionType = Literal["skip", "apply", "human_review"]

# Type pour le statut de candidature
ApplicationStatus = Literal["pending", "submitted", "failed", "skipped"]


class AgentState(TypedDict):
    """
    État central partagé entre tous les nœuds du graphe.

    Cet état est passé de nœud en nœud et contient toutes
    les informations nécessaires au fonctionnement de l'agent.

    Attributes:
        user_profile: Profil utilisateur (immutable pendant l'exécution).
        job_queue: Liste des offres à traiter.
        processed_job_ids: IDs des offres déjà traitées (évite doublons).
        current_job: Offre en cours d'analyse.
        match_result: Résultat de l'analyse CV vs Offre.
        decision: Décision prise (skip/apply/human_review).
        application_status: Statut de la candidature en cours.
        stats: Statistiques de la session.
        should_continue: Flag de contrôle du flux.
        error: Message d'erreur si problème.
        search_keywords: Mots-clés utilisés pour la recherche.
        search_location: Localisation de recherche.
        daily_applications: Nombre de candidatures aujourd'hui.
        max_daily_applications: Limite quotidienne.
    """

    # === Profil Utilisateur ===
    user_profile: UserProfile

    # === File d'attente des Offres ===
    job_queue: List[JobPost]
    processed_job_ids: List[str]

    # === Offre en Cours ===
    current_job: Optional[JobPost]

    # === Analyse et Matching ===
    match_result: Optional[MatchResult]

    # === Décision et Action ===
    decision: DecisionType
    application_status: Optional[ApplicationStatus]

    # === Statistiques Session ===
    stats: SessionStats

    # === Contrôle de Flux ===
    should_continue: bool
    error: Optional[str]

    # === Paramètres de Recherche ===
    search_keywords: List[str]
    search_location: str

    # === Limites Quotidiennes ===
    daily_applications: int
    max_daily_applications: int


def create_initial_state(
    user_profile: UserProfile,
    keywords: Optional[List[str]] = None,
    location: str = "France",
    max_applications: int = 20,
) -> AgentState:
    """
    Crée l'état initial pour une nouvelle session.

    Args:
        user_profile: Profil utilisateur chargé.
        keywords: Mots-clés de recherche (défaut: depuis profil).
        location: Localisation de recherche.
        max_applications: Limite quotidienne de candidatures.

    Returns:
        AgentState initialisé.

    Example:
        >>> profile = Profiler().load_profile()
        >>> state = create_initial_state(profile)
    """
    # Utiliser les keywords du profil si non spécifiés
    search_keywords = keywords or user_profile.preferences.keywords or []

    # Statistiques initiales
    stats = SessionStats(
        session_start=datetime.now(),
        jobs_scraped=0,
        jobs_analyzed=0,
        jobs_applied=0,
        jobs_skipped=0,
        jobs_pending_review=0,
    )

    return AgentState(
        user_profile=user_profile,
        job_queue=[],
        processed_job_ids=[],
        current_job=None,
        match_result=None,
        decision="skip",
        application_status=None,
        stats=stats,
        should_continue=True,
        error=None,
        search_keywords=search_keywords,
        search_location=location,
        daily_applications=0,
        max_daily_applications=max_applications,
    )
