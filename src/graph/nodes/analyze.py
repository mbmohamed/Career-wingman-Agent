"""
Nœud Analyze - Matching CV vs Offre via GPT-4o.

Ce nœud utilise l'IA pour analyser la compatibilité
entre le profil utilisateur et une offre d'emploi.
"""

from typing import Dict, Any
import json

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from src.config import settings
from src.graph.schemas import MatchResult, JobPost
from src.graph.nodes.utils import update_stats
from src.profiler.schemas import UserProfile
from src.utils.logging_config import get_logger

logger = get_logger("graph.nodes.analyze")


# ============================================================
# PROMPT SYSTÈME POUR L'ANALYSE
# ============================================================

ANALYSIS_SYSTEM_PROMPT = """Tu es un expert en recrutement et matching de candidatures.

MISSION:
Analyse la compatibilité entre le profil candidat et l'offre d'emploi.
Sois HONNÊTE et PRÉCIS. Ne surestime pas le score.

MÉTHODOLOGIE D'ANALYSE:

1. HARD REQUIREMENTS (éliminatoires):
   - Années d'expérience minimum
   - Diplômes spécifiques requis
   - Certifications obligatoires
   - Autorisations de travail/visa
   - Langues obligatoires

2. COMPÉTENCES TECHNIQUES:
   - Compare skills demandés vs skills candidat
   - Note le niveau requis vs niveau candidat
   - Identifie les gaps critiques

3. SOFT REQUIREMENTS (nice-to-have):
   - Expérience dans le secteur
   - Stack technique préférée
   - Culture d'entreprise

SCORING (0-100):
- 0-30:  Clairement non qualifié (hard requirements non satisfaits)
- 30-50: Qualification faible (gaps majeurs)
- 50-60: Qualification limite (pourrait fonctionner mais risqué)
- 60-75: Bon match (quelques gaps mineurs)
- 75-85: Très bon match (profil solide)
- 85-100: Excellent match (dépasse les attentes)

NIVEAU DE RISQUE:
- "high": Hard requirements non satisfaits OU gaps majeurs
- "medium": Quelques gaps ou incertitudes
- "low": Profil solide, confiant dans le match

RÉPONSE JSON OBLIGATOIRE:
{
  "score": <int 0-100>,
  "hard_requirements_met": <bool>,
  "missing_requirements": ["<requirement>", ...],
  "matching_skills": ["<skill>", ...],
  "missing_skills": ["<skill>", ...],
  "reasoning": "<explication en 2-3 phrases>",
  "suggested_answer": "<réponse à 'Pourquoi ce poste?' si score >= 60, sinon null>",
  "risk_level": "low" | "medium" | "high",
  "risk_factors": ["<facteur>", ...]
}

IMPORTANT:
- Si score >= 60, génère une réponse personnalisée pour "Pourquoi ce poste?"
- La réponse doit être professionnelle et spécifique au poste
- Maximum 100 mots pour suggested_answer
- Réponds UNIQUEMENT en JSON valide, sans markdown"""


def _build_analysis_prompt(job: JobPost, profile: UserProfile) -> str:
    """
    Construit le prompt d'analyse pour GPT-4o.

    Args:
        job: Offre d'emploi à analyser.
        profile: Profil du candidat.

    Returns:
        Prompt formaté.
    """
    # Formater les skills du candidat
    skills_str = "\n".join(
        f"  - {s.name}: {s.level} ({s.years} ans)"
        for s in profile.skills_matrix
    )

    # Formater les expériences
    exp_str = "\n".join(
        f"  - {e.title} @ {e.company}"
        for e in profile.experience[:5]
    )

    # Formater les highlights
    highlights_str = "\n".join(
        f"  - {h}" for h in profile.experience_highlights[:5]
    )

    return f"""
=== OFFRE D'EMPLOI ===
Titre: {job.title}
Entreprise: {job.company}
Localisation: {job.location}
Type: {job.remote_type or "Non spécifié"}

Description:
{job.description or "Description non disponible"}

=== PROFIL CANDIDAT ===
Nom: {profile.identity.first_name} {profile.identity.last_name}

Compétences:
{skills_str}

Expériences récentes:
{exp_str}

Points forts:
{highlights_str}

Langues: {', '.join(profile.languages)}

Préférences:
- Télétravail accepté: {', '.join(profile.preferences.remote_policy)}
- Salaire minimum: {profile.preferences.min_salary or 'Flexible'}

=== FIN DES DONNÉES ===

Analyse cette offre et retourne le JSON de matching.
"""


def analyze_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Nœud Analyze - Compare le profil avec l'offre courante.

    Ce nœud:
    1. Récupère l'offre courante et le profil
    2. Construit un prompt Chain-of-Thought
    3. Appelle GPT-4o pour l'analyse
    4. Parse et valide le résultat JSON

    Args:
        state: État actuel du graphe.

    Returns:
        Mise à jour avec match_result.
    """
    current_job = state.get("current_job")
    user_profile = state.get("user_profile")

    if not current_job:
        logger.warning(" Pas d'offre courante à analyser")
        return {
            "match_result": None,
            "error": "Pas d'offre à analyser",
        }

    if not user_profile:
        logger.error(" Profil utilisateur manquant")
        return {
            "match_result": None,
            "error": "Profil utilisateur manquant",
        }

    logger.info(f" Analyse: {current_job.summary()}")

    try:
        # Créer le LLM
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY non configurée")

        llm = ChatOpenAI(
            model=settings.openai_model,
            temperature=0.1,  # Déterministe pour l'analyse
            api_key=settings.openai_api_key,
        )

        # Construire le prompt
        analysis_prompt = _build_analysis_prompt(current_job, user_profile)

        # Appeler le LLM
        messages = [
            SystemMessage(content=ANALYSIS_SYSTEM_PROMPT),
            HumanMessage(content=analysis_prompt),
        ]

        response = llm.invoke(messages)
        content = response.content

        # Nettoyer la réponse JSON
        if isinstance(content, str):
            content = content.strip()
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()

        # Parser le JSON
        data = json.loads(content)

        # Créer le MatchResult
        match_result = MatchResult(
            score=data.get("score", 0),
            hard_requirements_met=data.get("hard_requirements_met", True),
            missing_requirements=data.get("missing_requirements", []),
            matching_skills=data.get("matching_skills", []),
            missing_skills=data.get("missing_skills", []),
            reasoning=data.get("reasoning", "Analyse non disponible"),
            suggested_answer=data.get("suggested_answer"),
            risk_level=data.get("risk_level", "medium"),
            risk_factors=data.get("risk_factors", []),
        )

        logger.info(f" Analyse terminée: {match_result.summary()}")

        return {
            "match_result": match_result,
            "error": None,
            **update_stats(state, analyzed=1),
        }

    except json.JSONDecodeError as e:
        error_msg = f"Erreur parsing JSON LLM: {e}"
        logger.error(f" {error_msg}")
        # Créer un résultat par défaut
        return {
            "match_result": MatchResult(
                score=50,
                reasoning="Erreur lors de l'analyse automatique",
                risk_level="high",
                risk_factors=["Échec de l'analyse LLM"],
            ),
            "error": error_msg,
            **update_stats(state, analyzed=1, errors=1, error_msg=error_msg),
        }

    except Exception as e:
        error_msg = f"Erreur analyse: {str(e)}"
        logger.error(f" {error_msg}")
        return {
            "match_result": None,
            "error": error_msg,
            **update_stats(state, errors=1, error_msg=error_msg),
        }


def analyze_node_mock(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Version mock pour les tests (sans appel API).

    Génère un résultat d'analyse fictif basé sur le titre du poste.
    """
    current_job = state.get("current_job")

    if not current_job:
        return {"match_result": None, "error": "Pas d'offre"}

    logger.info(f" Analyse MOCK: {current_job.summary()}")

    # Score fictif basé sur des heuristiques simples
    title_lower = current_job.title.lower()

    if "senior" in title_lower or "5+" in current_job.description.lower():
        score = 45  # Trop senior
        risk = "high"
        reasoning = "Poste senior - expérience insuffisante probable"
    elif "junior" in title_lower or "entry" in title_lower:
        score = 85  # Bon match
        risk = "low"
        reasoning = "Poste junior - profil adapté"
    else:
        score = 70  # Match standard
        risk = "medium"
        reasoning = "Profil potentiellement compatible"

    match_result = MatchResult(
        score=score,
        hard_requirements_met=score >= 50,
        missing_requirements=["Expérience sénior"] if score < 50 else [],
        matching_skills=["Python", "FastAPI"],
        missing_skills=["Kubernetes"] if score < 80 else [],
        reasoning=reasoning,
        suggested_answer="Je suis passionné par ce poste car..." if score >= 60 else None,
        risk_level=risk,
        risk_factors=["Score limite"] if risk != "low" else [],
    )

    logger.info(f" Analyse MOCK: Score {score}/100")

    return {
        "match_result": match_result,
        "error": None,
        **update_stats(state, analyzed=1),
    }
