"""
Utilitaires pour les nœuds du graphe.

Fonctions helper partagées entre les nœuds.
"""

from typing import Dict, Any, Optional

from src.graph.schemas import JobPost
from src.utils.logging_config import get_logger

logger = get_logger("graph.nodes.utils")


def pick_next_job_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sélectionne la prochaine offre de la queue.

    Ce nœud intermédiaire:
    1. Vérifie s'il reste des offres dans la queue
    2. Prend la première offre et la met dans current_job
    3. Met à jour should_continue selon l'état de la queue

    Args:
        state: État actuel du graphe.

    Returns:
        Mise à jour de l'état avec current_job.
    """
    job_queue = state.get("job_queue", [])
    processed_ids = state.get("processed_job_ids", [])
    daily_apps = state.get("daily_applications", 0)
    max_apps = state.get("max_daily_applications", 20)
    stats = state.get("stats")

    # Vérifier la limite quotidienne
    if daily_apps >= max_apps:
        logger.info(f" Limite quotidienne atteinte ({daily_apps}/{max_apps})")
        return {
            "current_job": None,
            "should_continue": False,
            "error": f"Limite quotidienne atteinte: {daily_apps} candidatures",
        }

    # Filtrer les jobs déjà traités
    remaining_jobs = [j for j in job_queue if j.id not in processed_ids]

    if not remaining_jobs:
        logger.info(" Queue vide - fin de session")
        return {
            "current_job": None,
            "should_continue": False,
            "job_queue": [],
        }

    # Prendre le premier job
    next_job = remaining_jobs[0]
    remaining_queue = remaining_jobs[1:]

    logger.info(f" Offre sélectionnée: {next_job.summary()}")
    logger.info(f"   Queue restante: {len(remaining_queue)} offres")

    return {
        "current_job": next_job,
        "job_queue": remaining_queue,
        "should_continue": True,
        "match_result": None,  # Reset pour la nouvelle analyse
        "decision": "skip",    # Default avant analyse
    }


def update_stats(
    state: Dict[str, Any],
    scraped: int = 0,
    analyzed: int = 0,
    applied: int = 0,
    skipped: int = 0,
    pending: int = 0,
    errors: int = 0,
    error_msg: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Met à jour les statistiques de session.

    Args:
        state: État actuel.
        scraped: Nouveaux jobs scrapés.
        analyzed: Nouveaux jobs analysés.
        applied: Nouvelles candidatures.
        skipped: Nouveaux jobs ignorés.
        pending: Nouveaux en attente de review.
        errors: Nouvelles erreurs.
        error_msg: Message d'erreur.

    Returns:
        Stats mises à jour.
    """
    stats = state.get("stats")
    if stats is None:
        return {}

    # Créer une copie mise à jour
    from src.graph.schemas import SessionStats

    updated = SessionStats(
        session_start=stats.session_start,
        session_end=stats.session_end,
        jobs_scraped=stats.jobs_scraped + scraped,
        jobs_analyzed=stats.jobs_analyzed + analyzed,
        jobs_applied=stats.jobs_applied + applied,
        jobs_skipped=stats.jobs_skipped + skipped,
        jobs_pending_review=stats.jobs_pending_review + pending,
        errors_count=stats.errors_count + errors,
        last_error=error_msg or stats.last_error,
    )

    return {"stats": updated}


def mark_job_processed(state: Dict[str, Any], job_id: str) -> Dict[str, Any]:
    """
    Marque un job comme traité.

    Args:
        state: État actuel.
        job_id: ID du job à marquer.

    Returns:
        Liste des IDs traités mise à jour.
    """
    processed = state.get("processed_job_ids", [])
    if job_id not in processed:
        processed = processed + [job_id]
    return {"processed_job_ids": processed}
