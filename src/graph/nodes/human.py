"""
Nœud Human Review - Interruption Human-in-the-Loop.

Ce nœud INTERROMPT le graphe pour demander une validation
à l'utilisateur avant de soumettre une candidature.

CRITIQUE: L'agent ne soumet JAMAIS automatiquement pour les
postes à risque ou score intermédiaire.
"""

from typing import Dict, Any, Optional

from src.graph.schemas import HumanReviewRequest, HumanReviewResponse, MatchResult, JobPost
from src.graph.nodes.utils import mark_job_processed, update_stats
from src.utils.logging_config import get_logger

logger = get_logger("graph.nodes.human")


def human_review_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Nœud Human Review - Demande validation utilisateur.

    Ce nœud utilise l'interruption LangGraph pour:
    1. Sauvegarder l'état actuel
    2. Afficher les détails de l'offre et de l'analyse
    3. Attendre la décision de l'utilisateur
    4. Reprendre le graphe avec la décision

    IMPORTANT: En mode réel avec LangGraph, ce nœud utilise
    interrupt() pour suspendre l'exécution. En mode CLI/test,
    on utilise input() pour simuler l'interruption.

    Args:
        state: État actuel avec current_job et match_result.

    Returns:
        Décision mise à jour selon l'input utilisateur.
    """
    current_job: Optional[JobPost] = state.get("current_job")
    match_result: Optional[MatchResult] = state.get("match_result")

    if not current_job or not match_result:
        logger.warning(" Données manquantes pour human review")
        return {"decision": "skip"}

    # Créer la requête de validation
    review_request = HumanReviewRequest(
        job=current_job,
        analysis=match_result,
        message="Validation requise pour cette candidature",
        suggested_action="apply" if match_result.score >= 70 else "skip",
    )

    # Afficher la requête
    print(review_request.display())

    # En mode CLI: attendre l'input utilisateur
    # En mode LangGraph avec interrupt: ceci serait remplacé par interrupt()
    try:
        user_input = input("Votre choix [A/S/B]: ").strip().lower()

        if user_input in ("a", "approve", "y", "yes", "1"):
            action = "approve"
            logger.info(" Utilisateur a APPROUVÉ la candidature")
            return {
                "decision": "apply",
            }

        elif user_input in ("b", "blacklist"):
            action = "blacklist"
            logger.info(f" Entreprise blacklistée: {current_job.company}")
            # Ajouter à la blacklist
            user_profile = state.get("user_profile")
            if user_profile:
                if current_job.company not in user_profile.preferences.blacklisted_companies:
                    user_profile.preferences.blacklisted_companies.append(current_job.company)
            return {
                "decision": "skip",
                **mark_job_processed(state, current_job.id),
                **update_stats(state, skipped=1),
            }

        else:  # Skip par défaut
            logger.info(" Utilisateur a SKIP la candidature")
            return {
                "decision": "skip",
                **mark_job_processed(state, current_job.id),
                **update_stats(state, skipped=1),
            }

    except (EOFError, KeyboardInterrupt):
        logger.info(" Interruption utilisateur - skip par défaut")
        return {
            "decision": "skip",
            **mark_job_processed(state, current_job.id),
        }


def create_interrupt_request(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Crée les données pour l'interruption LangGraph.

    Cette fonction prépare les données à envoyer au client
    (Streamlit, API, etc.) pour l'affichage de la validation.

    Args:
        state: État actuel.

    Returns:
        Données de la requête d'interruption.
    """
    current_job: Optional[JobPost] = state.get("current_job")
    match_result: Optional[MatchResult] = state.get("match_result")

    if not current_job or not match_result:
        return {}

    return {
        "type": "human_review_required",
        "job": {
            "id": current_job.id,
            "title": current_job.title,
            "company": current_job.company,
            "location": current_job.location,
            "url": current_job.url,
            "remote_type": current_job.remote_type,
        },
        "analysis": {
            "score": match_result.score,
            "risk_level": match_result.risk_level,
            "reasoning": match_result.reasoning,
            "matching_skills": match_result.matching_skills,
            "missing_skills": match_result.missing_skills,
            "suggested_answer": match_result.suggested_answer,
        },
        "suggested_action": "apply" if match_result.score >= 70 else "skip",
        "actions": ["approve", "skip", "blacklist"],
    }


def process_human_response(
    state: Dict[str, Any],
    response: HumanReviewResponse,
) -> Dict[str, Any]:
    """
    Traite la réponse de l'utilisateur.

    Appelé après que l'utilisateur a fait son choix via
    l'interface (Streamlit, API, etc.).

    Args:
        state: État actuel.
        response: Réponse de l'utilisateur.

    Returns:
        Mise à jour de l'état.
    """
    current_job = state.get("current_job")

    if response.action == "approve":
        logger.info(" Candidature approuvée par l'utilisateur")
        return {"decision": "apply"}

    elif response.action == "blacklist":
        logger.info(f" Entreprise blacklistée: {current_job.company if current_job else 'unknown'}")
        user_profile = state.get("user_profile")
        if user_profile and current_job:
            if current_job.company not in user_profile.preferences.blacklisted_companies:
                user_profile.preferences.blacklisted_companies.append(current_job.company)
        return {
            "decision": "skip",
            **mark_job_processed(state, current_job.id if current_job else "unknown"),
            **update_stats(state, skipped=1),
        }

    else:  # skip
        logger.info(" Candidature refusée par l'utilisateur")
        return {
            "decision": "skip",
            **mark_job_processed(state, current_job.id if current_job else "unknown"),
            **update_stats(state, skipped=1),
        }
