"""
Collecte interactive des préférences utilisateur.

Dialogue CLI pour récupérer les informations de préférences
qui ne sont pas présentes dans le CV.
"""

from typing import Optional, List

from src.profiler.schemas import Preferences, RemotePolicy
from src.utils.logging_config import get_logger

logger = get_logger("profiler.preferences")


def _prompt_input(prompt: str, default: Optional[str] = None) -> str:
    """Prompt avec valeur par défaut."""
    if default:
        prompt = f"{prompt} [{default}]: "
    else:
        prompt = f"{prompt}: "
    
    value = input(prompt).strip()
    return value if value else (default or "")


def _prompt_yes_no(prompt: str, default: bool = True) -> bool:
    """Prompt oui/non."""
    default_str = "O/n" if default else "o/N"
    response = input(f"{prompt} [{default_str}]: ").strip().lower()
    
    if not response:
        return default
    return response in ("o", "oui", "y", "yes", "1", "true")


def _prompt_choice(prompt: str, choices: List[str], allow_multiple: bool = True) -> List[str]:
    """Prompt avec choix multiples."""
    print(f"\n{prompt}")
    for i, choice in enumerate(choices, 1):
        print(f"  {i}. {choice}")
    
    if allow_multiple:
        print("  (Entrez les numéros séparés par des virgules, ex: 1,3)")
    
    response = input("Votre choix: ").strip()
    
    if not response:
        return []
    
    selected = []
    for part in response.split(","):
        try:
            idx = int(part.strip()) - 1
            if 0 <= idx < len(choices):
                selected.append(choices[idx])
        except ValueError:
            # Si ce n'est pas un nombre, on l'ajoute directement
            if part.strip():
                selected.append(part.strip())
    
    return selected


def _prompt_list(prompt: str, separator: str = ",") -> List[str]:
    """Prompt pour une liste de valeurs."""
    response = input(f"{prompt} (séparées par '{separator}'): ").strip()
    
    if not response:
        return []
    
    return [item.strip() for item in response.split(separator) if item.strip()]


def collect_preferences(existing: Optional[Preferences] = None) -> Preferences:
    """
    Collecte les préférences utilisateur de manière interactive.

    Dialogue CLI qui pose des questions sur:
    - Politique de télétravail
    - Attentes salariales
    - Entreprises à éviter
    - Localisations préférées
    - Mots-clés de recherche

    Args:
        existing: Préférences existantes à mettre à jour (optionnel).

    Returns:
        Objet Preferences rempli.

    Example:
        >>> prefs = collect_preferences()
        >>> print(prefs.remote_policy)
        ['Remote', 'Hybrid']
    """
    print("\n" + "=" * 60)
    print(" CONFIGURATION DES PRÉFÉRENCES DE RECHERCHE")
    print("=" * 60)
    print("Répondez aux questions suivantes pour personnaliser votre recherche.")
    print("Appuyez sur Entrée pour garder les valeurs par défaut.\n")

    # Valeurs existantes ou défauts
    defaults = existing or Preferences()

    # 1. Politique de télétravail
    remote_choices: List[RemotePolicy] = ["Remote", "Hybrid", "On-site"]
    current_remote = ", ".join(defaults.remote_policy) if defaults.remote_policy else "Remote, Hybrid"
    print(f"Politique actuelle: {current_remote}")
    
    remote_policy = _prompt_choice(
        "Quelle politique de télétravail acceptez-vous?",
        choices=remote_choices,
        allow_multiple=True,
    )
    
    if not remote_policy:
        remote_policy = defaults.remote_policy

    # 2. Salaire minimum
    current_salary = defaults.min_salary or "Non défini"
    print(f"\nSalaire minimum actuel: {current_salary}")
    
    salary_input = _prompt_input("Salaire annuel minimum souhaité ()")
    try:
        min_salary = int(salary_input) if salary_input else defaults.min_salary
    except ValueError:
        min_salary = defaults.min_salary
        print("   Valeur invalide, salaire minimum non défini")

    # 3. Entreprises blacklistées
    if defaults.blacklisted_companies:
        current_blacklist = ", ".join(defaults.blacklisted_companies)
        print(f"\nEntreprises actuellement blacklistées: {current_blacklist}")
    
    blacklisted = _prompt_list(
        "\nEntreprises à éviter (laisser vide pour aucune)"
    )
    
    if not blacklisted:
        blacklisted = defaults.blacklisted_companies

    # 4. Localisations préférées
    if defaults.preferred_locations:
        current_locations = ", ".join(defaults.preferred_locations)
        print(f"\nLocalisations actuelles: {current_locations}")
    
    locations = _prompt_list(
        "\nVilles/régions préférées (ex: Paris, Lyon, Remote)"
    )
    
    if not locations:
        locations = defaults.preferred_locations

    # 5. Mots-clés de recherche
    print("\n Les mots-clés définissent les postes que vous recherchez.")
    print("   Exemples: 'Python Developer', 'Data Engineer', 'Full Stack'")
    
    if defaults.keywords:
        current_keywords = ", ".join(defaults.keywords)
        print(f"   Mots-clés actuels: {current_keywords}")
    
    keywords = _prompt_list(
        "\nMots-clés pour la recherche LinkedIn"
    )
    
    if not keywords:
        keywords = defaults.keywords

    # 6. Types de contrat
    contract_types = ["CDI", "CDD", "Stage", "Alternance", "Freelance", "Full-time", "Part-time"]
    current_types = ", ".join(defaults.job_types) if defaults.job_types else "CDI, Full-time"
    print(f"\nTypes de contrat actuels: {current_types}")
    
    job_types = _prompt_choice(
        "Types de contrat acceptés?",
        choices=contract_types,
        allow_multiple=True,
    )
    
    if not job_types:
        job_types = defaults.job_types

    # Construire l'objet Preferences
    preferences = Preferences(
        remote_policy=remote_policy,  # type: ignore
        min_salary=min_salary,
        blacklisted_companies=blacklisted,
        preferred_locations=locations,
        keywords=keywords,
        job_types=job_types,
    )

    # Résumé
    print("\n" + "=" * 60)
    print(" PRÉFÉRENCES ENREGISTRÉES:")
    print("=" * 60)
    print(f"   Télétravail: {', '.join(preferences.remote_policy)}")
    print(f"   Salaire min: {preferences.min_salary or 'Non défini'}")
    print(f"   Blacklist: {', '.join(preferences.blacklisted_companies) or 'Aucune'}")
    print(f"   Localisations: {', '.join(preferences.preferred_locations) or 'Toutes'}")
    print(f"   Mots-clés: {', '.join(preferences.keywords) or 'À définir'}")
    print(f"   Contrats: {', '.join(preferences.job_types)}")
    print("=" * 60 + "\n")

    logger.info(" Préférences collectées avec succès")
    return preferences


def quick_preferences(
    remote: Optional[List[RemotePolicy]] = None,
    min_salary: Optional[int] = None,
    keywords: Optional[List[str]] = None,
    locations: Optional[List[str]] = None,
) -> Preferences:
    """
    Crée des préférences rapidement (sans dialogue interactif).

    Utile pour les tests ou la configuration programmatique.

    Args:
        remote: Politiques de télétravail acceptées.
        min_salary: Salaire minimum.
        keywords: Mots-clés de recherche.
        locations: Localisations préférées.

    Returns:
        Objet Preferences configuré.

    Example:
        >>> prefs = quick_preferences(
        ...     remote=["Remote"],
        ...     keywords=["Python", "Data Engineer"],
        ... )
    """
    return Preferences(
        remote_policy=remote or ["Remote", "Hybrid"],
        min_salary=min_salary,
        keywords=keywords or [],
        preferred_locations=locations or [],
    )
