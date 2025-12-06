"""
Nœud Decide - Logique de décision et routage.

Ce nœud détermine l'action à prendre basée sur
le score d'analyse et le niveau de risque.
"""

from typing import Dict, Any, Literal

from src.graph.schemas import MatchResult
from src.graph.nodes.utils import update_stats, mark_job_processed
from src.utils.logging_config import get_logger

logger = get_logger("graph.nodes.decide")


# ============================================================
# SEUILS DE DÉCISION (configurables)
# ============================================================

SCORE_THRESHOLD_SKIP = 60      # En dessous: skip automatique
SCORE_THRESHOLD_AUTO = 80      # Au dessus ET risk=low: apply auto
# Entre 60 et 80 OU risk != low: human review


def decide_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Nœud Decide - Détermine l'action basée sur l'analyse.

    Règles de décision:
    1. score < 60 → skip (candidature trop risquée)
    2. score >= 80 AND risk_level == "low" → apply direct
    3. Sinon → human_review (validation requise)

    Args:
        state: État actuel avec match_result.

    Returns:
        Mise à jour avec decision.
    """
    match_result: MatchResult = state.get("match_result")
    current_job = state.get("current_job")
    daily_apps = state.get("daily_applications", 0)
    max_apps = state.get("max_daily_applications", 20)

    if not match_result:
        logger.warning(" Pas de résultat d'analyse - skip")
        return {
            "decision": "skip",
            **mark_job_processed(state, current_job.id if current_job else "unknown"),
            **update_stats(state, skipped=1),
        }

    if not current_job:
        return {"decision": "skip"}

    score = match_result.score
    risk = match_result.risk_level

    logger.info(f" Décision pour: {current_job.title}")
    logger.info(f"   Score: {score}/100 | Risk: {risk}")

    # Vérifier la limite quotidienne
    if daily_apps >= max_apps:
        logger.info(f"    Limite quotidienne atteinte ({daily_apps}/{max_apps})")
        return {
            "decision": "skip",
            "should_continue": False,
            **mark_job_processed(state, current_job.id),
        }

    # Règle 1: Score trop bas → SKIP
    if score < SCORE_THRESHOLD_SKIP:
        logger.info(f"    Score trop bas ({score} < {SCORE_THRESHOLD_SKIP}) → SKIP")
        return {
            "decision": "skip",
            **mark_job_processed(state, current_job.id),
            **update_stats(state, skipped=1),
        }

    # Règle 2: Excellent match + faible risque → APPLY AUTO
    if score >= SCORE_THRESHOLD_AUTO and risk == "low":
        logger.info(f"    Excellent match ({score} >= {SCORE_THRESHOLD_AUTO}, risk=low) → APPLY")
        return {
            "decision": "apply",
        }

    # Règle 3: Tout le reste → HUMAN REVIEW
    logger.info(f"    Match intermédiaire → HUMAN REVIEW requis")
    logger.info(f"   Raison: {'risk=' + risk if risk != 'low' else 'score < ' + str(SCORE_THRESHOLD_AUTO)}")

    return {
        "decision": "human_review",
        **update_stats(state, pending=1),
    }


def should_continue(state: Dict[str, Any]) -> Literal["continue", "end"]:
    """
    Condition: Doit-on continuer le traitement?

    Utilisé pour le routing conditionnel après pick_next_job.

    Args:
        state: État actuel.

    Returns:
        "continue" si on doit analyser le job courant.
        "end" si la queue est vide ou limite atteinte.
    """
    should_cont = state.get("should_continue", False)
    current_job = state.get("current_job")
    error = state.get("error")

    # Si erreur critique, arrêter
    if error and "Session" in str(error):
        logger.info(" Arrêt: Erreur de session")
        return "end"

    # Si flag explicite à False
    if not should_cont:
        logger.info(" Arrêt: should_continue=False")
        return "end"

    # Si pas de job courant (queue vide)
    if not current_job:
        logger.info(" Arrêt: Queue vide")
        return "end"

    return "continue"


def route_decision(state: Dict[str, Any]) -> Literal["skip", "human", "apply"]:
    """
    Routage conditionnel basé sur la décision.

    Utilisé pour les conditional_edges après le nœud decide.

    Args:
        state: État avec decision.

    Returns:
        Route vers le nœud approprié.
    """
    decision = state.get("decision", "skip")

    routing_map = {
        "skip": "skip",
        "apply": "apply",
        "human_review": "human",
    }

    route = routing_map.get(decision, "skip")
    logger.debug(f" Routing: decision={decision} → {route}")

    return route


def skip_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Nœud Skip - Marque le job comme ignoré.

    Simple passthrough qui log le skip et marque le job traité.
    """
    current_job = state.get("current_job")

    if current_job:
        logger.info(f" Skip: {current_job.title} @ {current_job.company}")
        return mark_job_processed(state, current_job.id)

    return {}
