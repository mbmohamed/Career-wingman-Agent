"""
Field mapping for Easy Apply forms.

Maps form field labels to UserProfile data.
"""

from typing import Optional, List, Dict, Any
import re

from src.profiler.schemas import UserProfile
from src.utils.logging_config import get_logger

logger = get_logger("browser.field_mapper")


# Field label patterns mapped to profile attributes
FIELD_PATTERNS: Dict[str, List[str]] = {
    # Contact info
    "first_name": ["first name", "prenom", "given name", "firstname"],
    "last_name": ["last name", "nom", "surname", "family name", "lastname"],
    "email": ["email", "e-mail", "courriel", "mail"],
    "phone": ["phone", "telephone", "tel", "mobile", "cell", "numero"],
    
    # Location
    "city": ["city", "ville", "location", "localisation"],
    "address": ["address", "adresse", "street"],
    "postal_code": ["postal", "zip", "code postal"],
    "country": ["country", "pays"],
    
    # Professional
    "linkedin": ["linkedin", "profil linkedin"],
    "website": ["website", "portfolio", "site web"],
    "current_title": ["current title", "titre actuel", "job title"],
    "current_company": ["current company", "entreprise actuelle", "employer"],
    
    # Experience
    "years_experience": [
        "years of experience", "annees", "experience",
        "how many years", "combien d'annees"
    ],
    
    # Education
    "degree": ["degree", "diplome", "education level"],
    "school": ["school", "university", "ecole", "universite"],
    
    # Salary
    "salary_expectation": ["salary", "salaire", "compensation", "remuneration"],
}


# Yes/No question patterns
YES_PATTERNS = [
    r"authorized to work",
    r"eligible to work",
    r"legally authorized",
    r"droit de travailler",
    r"are you 18",
    r"avez-vous 18",
    r"do you have a valid",
    r"possess.*driver.*license",
]

NO_PATTERNS = [
    r"require.*sponsorship",
    r"need.*visa",
    r"besoin.*visa",
]


def normalize_label(label: str) -> str:
    """Normalize a field label for matching."""
    return label.lower().strip().replace("*", "").replace(":", "")


def detect_field_type(label: str) -> Optional[str]:
    """
    Detect which profile field matches a form label.
    
    Args:
        label: The form field label text.
        
    Returns:
        Field type name or None if no match.
    """
    normalized = normalize_label(label)
    
    for field_type, patterns in FIELD_PATTERNS.items():
        for pattern in patterns:
            if pattern in normalized:
                logger.debug(f"Field '{label}' matched to '{field_type}'")
                return field_type
    
    return None


def get_field_value(label: str, profile: UserProfile) -> Optional[str]:
    """
    Get the appropriate value from profile for a form field.
    
    Args:
        label: The form field label.
        profile: User profile with data.
        
    Returns:
        Value to fill or None if no match.
    """
    field_type = detect_field_type(label)
    
    if not field_type:
        logger.debug(f"No mapping for field: {label}")
        return None
    
    # Map field types to profile data
    value_map = {
        "first_name": profile.identity.first_name,
        "last_name": profile.identity.last_name,
        "email": profile.identity.email,
        "phone": profile.identity.phone,
        "city": profile.identity.location,
        "linkedin": profile.identity.linkedin_url,
        "years_experience": str(profile.total_years_experience()),
        "current_title": (
            profile.experience[0].title if profile.experience else None
        ),
        "current_company": (
            profile.experience[0].company if profile.experience else None
        ),
        "degree": (
            profile.education[0].degree if profile.education else None
        ),
        "school": (
            profile.education[0].institution if profile.education else None
        ),
        "salary_expectation": (
            str(profile.preferences.min_salary) 
            if profile.preferences.min_salary else None
        ),
    }
    
    value = value_map.get(field_type)
    
    if value:
        logger.debug(f"Field '{label}' -> '{field_type}' = '{value[:20]}...'")
    
    return value


def answer_yes_no_question(question: str, profile: UserProfile) -> Optional[str]:
    """
    Determine yes/no answer for common questions.
    
    Args:
        question: The question text.
        profile: User profile for context.
        
    Returns:
        "yes", "no", or None if unknown.
    """
    question_lower = question.lower()
    
    # Check YES patterns
    for pattern in YES_PATTERNS:
        if re.search(pattern, question_lower, re.IGNORECASE):
            logger.debug(f"Question matched YES pattern: {pattern}")
            return "yes"
    
    # Check NO patterns
    for pattern in NO_PATTERNS:
        if re.search(pattern, question_lower, re.IGNORECASE):
            logger.debug(f"Question matched NO pattern: {pattern}")
            return "no"
    
    return None


def select_dropdown_option(
    question: str,
    options: List[str],
    profile: UserProfile,
) -> Optional[str]:
    """
    Select the best dropdown option based on profile.
    
    Args:
        question: The question/label text.
        options: Available dropdown options.
        profile: User profile.
        
    Returns:
        Best matching option or None.
    """
    question_lower = question.lower()
    
    # Years of experience
    if "experience" in question_lower or "years" in question_lower:
        years = profile.total_years_experience()
        for opt in options:
            # Match ranges like "3-5 years"
            match = re.search(r"(\d+)", opt)
            if match:
                opt_years = int(match.group(1))
                if opt_years <= years:
                    return opt
        # Default to first numeric option
        return options[0] if options else None
    
    # Education level
    if "education" in question_lower or "degree" in question_lower:
        if profile.education:
            degree = profile.education[0].degree.lower()
            for opt in options:
                if any(d in opt.lower() for d in ["master", "bac+5", "msc"]):
                    if "master" in degree:
                        return opt
                if any(d in opt.lower() for d in ["bachelor", "licence", "bac+3"]):
                    if "licence" in degree or "bachelor" in degree:
                        return opt
    
    # Default: first option
    if options:
        return options[0]
    
    return None


def generate_text_answer(question: str, profile: UserProfile) -> Optional[str]:
    """
    Generate a text answer for open questions.
    
    For common questions, returns profile-based answers.
    For unknown questions, returns None (needs GPT).
    
    Args:
        question: The question text.
        profile: User profile.
        
    Returns:
        Answer text or None.
    """
    question_lower = question.lower()
    
    # "Why this role?" - use suggested_answer if available
    if "why" in question_lower and ("role" in question_lower or "position" in question_lower):
        # This should come from MatchResult.suggested_answer
        return None
    
    # Cover letter
    if "cover letter" in question_lower or "lettre de motivation" in question_lower:
        return None  # Too complex, skip or use GPT
    
    # Availability / start date
    if "start" in question_lower or "available" in question_lower:
        return "Immediately" if "when" in question_lower else "Yes"
    
    return None
