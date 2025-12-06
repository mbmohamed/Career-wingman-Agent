"""
Extracteur de profil via GPT-4o pour Career Wingman.

Transforme le texte brut du CV en profil structuré
en utilisant un prompt Chain-of-Thought.
"""

import json
from typing import Optional

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from src.config import settings
from src.profiler.schemas import (
    UserProfile,
    Identity,
    Skill,
    Education,
    Experience,
    Preferences,
)
from src.utils.logging_config import get_logger

logger = get_logger("profiler.extractor")


# Prompt système pour l'extraction structurée
EXTRACTION_SYSTEM_PROMPT = """Tu es un expert RH spécialisé dans l'analyse de CVs. 
Ton rôle est d'extraire les informations d'un CV et de les structurer en JSON.

INSTRUCTIONS:
1. Analyse attentivement le CV fourni
2. Extrais TOUTES les informations pertinentes
3. Estime le niveau des compétences techniques:
   - Beginner: < 1 an ou mentionné brièvement
   - Intermediate: 1-3 ans ou projets significatifs
   - Advanced: 3-5 ans ou expertise démontrée  
   - Expert: > 5 ans ou reconnaissance dans le domaine
4. Retourne un JSON strictement conforme au schéma

SCHÉMA JSON ATTENDU:
{
  "identity": {
    "first_name": "string",
    "last_name": "string",
    "email": "string (format email)",
    "phone": "string ou null (format +33...)",
    "linkedin_url": "string ou null",
    "location": "string ou null"
  },
  "skills_matrix": [
    {"name": "string", "level": "Beginner|Intermediate|Advanced|Expert", "years": number}
  ],
  "experience": [
    {
      "title": "string",
      "company": "string", 
      "start_date": "string (YYYY-MM) ou null",
      "end_date": "string (YYYY-MM) ou null si poste actuel",
      "description": "string ou null",
      "highlights": ["string"]
    }
  ],
  "experience_highlights": ["string (points forts clés du CV)"],
  "education": [
    {
      "degree": "string",
      "institution": "string",
      "year": number ou null,
      "field_of_study": "string ou null"
    }
  ],
  "languages": ["string"]
}

RÈGLES:
- Si une information n'est pas présente, utilise null ou une liste vide
- Pour les compétences, inclus les langages, frameworks, outils, soft skills techniques
- Les highlights doivent être des réalisations mesurables quand possible
- Réponds UNIQUEMENT avec le JSON, sans markdown ni explication"""


def create_llm(model: Optional[str] = None, temperature: float = 0.1) -> ChatOpenAI:
    """
    Crée une instance du modèle LLM.

    Args:
        model: Nom du modèle (défaut: config).
        temperature: Température pour la génération (0.1 = déterministe).

    Returns:
        Instance ChatOpenAI configurée.
    """
    if not settings.openai_api_key:
        raise ValueError(
            "OPENAI_API_KEY non configuré. "
            "Ajoutez-la dans le fichier .env"
        )

    return ChatOpenAI(
        model=model or settings.openai_model,
        temperature=temperature,
        api_key=settings.openai_api_key,
    )


def extract_profile_from_text(
    cv_text: str,
    model: Optional[str] = None,
) -> UserProfile:
    """
    Extrait un profil structuré à partir du texte du CV.

    Utilise GPT-4o avec un prompt Chain-of-Thought pour
    analyser le CV et le structurer en JSON Pydantic.

    Args:
        cv_text: Texte brut du CV.
        model: Modèle à utiliser (défaut: gpt-4o).

    Returns:
        UserProfile validé par Pydantic.

    Raises:
        ValueError: Si l'extraction échoue.

    Example:
        >>> text = extract_text("cv.pdf")
        >>> profile = extract_profile_from_text(text)
        >>> print(profile.identity.first_name)
    """
    logger.info(" Extraction du profil via GPT-4o...")

    if len(cv_text.strip()) < 50:
        raise ValueError("Le texte du CV est trop court pour être analysé.")

    # Limiter la taille du texte (tokens)
    max_chars = 15000  # ~3750 tokens
    if len(cv_text) > max_chars:
        logger.warning(f" CV tronqué de {len(cv_text)} à {max_chars} caractères")
        cv_text = cv_text[:max_chars]

    try:
        llm = create_llm(model, temperature=0.1)

        messages = [
            SystemMessage(content=EXTRACTION_SYSTEM_PROMPT),
            HumanMessage(content=f"Voici le CV à analyser:\n\n{cv_text}"),
        ]

        response = llm.invoke(messages)
        content = response.content

        # Nettoyer la réponse (enlever les balises markdown si présentes)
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
        logger.debug(f"Réponse LLM (premiers 500 chars): {content[:500]}")
        data = json.loads(content)

        # Créer le profil avec valeurs par défaut pour les champs manquants
        profile_data = {
            "identity": data.get("identity", {}),
            "skills_matrix": data.get("skills_matrix", []),
            "experience": data.get("experience", []),
            "experience_highlights": data.get("experience_highlights", []),
            "education": data.get("education", []),
            "languages": data.get("languages", ["Français"]),
            "preferences": Preferences(),  # Sera rempli interactivement
            "raw_cv_text": cv_text[:5000],  # Garder une partie pour référence
        }

        profile = UserProfile(**profile_data)

        logger.info(
            f" Profil extrait: {profile.identity.first_name} {profile.identity.last_name}, "
            f"{len(profile.skills_matrix)} compétences"
        )

        return profile

    except json.JSONDecodeError as e:
        logger.error(f" Erreur parsing JSON: {e}")
        raise ValueError(f"GPT-4o n'a pas retourné un JSON valide: {e}")
    except Exception as e:
        logger.error(f" Erreur extraction: {e}")
        raise


def enhance_profile_with_context(
    profile: UserProfile,
    additional_context: str,
) -> UserProfile:
    """
    Enrichit un profil avec du contexte supplémentaire.

    Utile pour ajouter des informations non présentes dans le CV
    (projets GitHub, portfolio, etc.).

    Args:
        profile: Profil existant.
        additional_context: Texte additionnel à analyser.

    Returns:
        Profil enrichi.
    """
    logger.info(" Enrichissement du profil...")

    # Pour l'instant, on concatène et ré-extrait
    combined_text = f"""
    PROFIL EXISTANT:
    {profile.model_dump_json(indent=2)}
    
    INFORMATIONS ADDITIONNELLES:
    {additional_context}
    """

    # Ré-extraire avec le contexte combiné
    return extract_profile_from_text(combined_text)
