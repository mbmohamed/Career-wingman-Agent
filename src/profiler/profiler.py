"""
Profiler principal pour Career Wingman.

Orchestre le processus complet de création de profil:
1. Parsing du CV (PDF/DOCX)
2. Extraction structurée via GPT-4o
3. Collecte interactive des préférences
4. Validation et sauvegarde
"""

from pathlib import Path
from typing import Optional

from src.config import settings, PROJECT_ROOT
from src.profiler.schemas import UserProfile, Preferences
from src.profiler.parser import extract_text, get_cv_metadata
from src.profiler.extractor import extract_profile_from_text
from src.profiler.preferences import collect_preferences, quick_preferences
from src.utils.logging_config import get_logger

logger = get_logger("profiler")


# Chemin par défaut pour le profil sauvegardé
DEFAULT_PROFILE_PATH = PROJECT_ROOT / "data" / "profiles" / "profile.json"
DEFAULT_CVS_PATH = PROJECT_ROOT / "data" / "cvs"


class Profiler:
    """
    Gestionnaire de profil utilisateur.

    Cette classe orchestre tout le processus de création et gestion
    du profil utilisateur pour l'agent Career Wingman.

    Attributes:
        profile_path: Chemin vers le fichier de profil JSON.
        profile: Instance UserProfile chargée.

    Example:
        >>> profiler = Profiler()
        >>> profiler.create_from_cv("mon_cv.pdf")
        >>> print(profiler.profile.summary())
    """

    def __init__(self, profile_path: Optional[Path] = None) -> None:
        """
        Initialise le profiler.

        Args:
            profile_path: Chemin pour sauvegarder le profil (optionnel).
        """
        self.profile_path = profile_path or DEFAULT_PROFILE_PATH
        self._profile: Optional[UserProfile] = None

        # Créer les répertoires si nécessaire
        self.profile_path.parent.mkdir(parents=True, exist_ok=True)
        DEFAULT_CVS_PATH.mkdir(parents=True, exist_ok=True)

        logger.info(f"Profiler initialisé (path: {self.profile_path})")

    @property
    def profile(self) -> UserProfile:
        """Retourne le profil chargé."""
        if self._profile is None:
            if self.profile_path.exists():
                self._profile = self.load_profile()
            else:
                raise RuntimeError(
                    "Aucun profil chargé. Utilisez create_from_cv() ou load_profile()."
                )
        return self._profile

    @property
    def has_profile(self) -> bool:
        """Vérifie si un profil existe."""
        return self.profile_path.exists() or self._profile is not None

    def create_from_cv(
        self,
        cv_path: Path | str,
        interactive_preferences: bool = True,
        save: bool = True,
    ) -> UserProfile:
        """
        Crée un profil complet à partir d'un CV.

        Processus:
        1. Parse le CV (PDF/DOCX → texte)
        2. Extrait les informations via GPT-4o
        3. Collecte les préférences (si interactive)
        4. Sauvegarde le profil

        Args:
            cv_path: Chemin vers le fichier CV.
            interactive_preferences: Si True, demande les préférences en CLI.
            save: Si True, sauvegarde automatiquement le profil.

        Returns:
            UserProfile créé et validé.

        Example:
            >>> profiler = Profiler()
            >>> profile = profiler.create_from_cv("cv.pdf")
            >>> print(f"Bonjour {profile.identity.first_name}!")
        """
        path = Path(cv_path)
        
        print("\n" + "=" * 60)
        print(" CRÉATION DU PROFIL CAREER WINGMAN")
        print("=" * 60 + "\n")

        # Étape 1: Parser le CV
        logger.info(f" Étape 1/4: Parsing du CV {path.name}")
        print(f" Lecture du CV: {path.name}")
        
        cv_text = extract_text(path)
        metadata = get_cv_metadata(path)
        
        print(f"    {len(cv_text)} caractères extraits\n")

        # Étape 2: Extraction GPT-4o
        logger.info(" Étape 2/4: Extraction via GPT-4o")
        print(" Analyse du CV par l'IA...")
        
        profile = extract_profile_from_text(cv_text)
        profile.cv_source_path = str(path.absolute())
        
        print(f"    Profil créé pour {profile.identity.first_name} {profile.identity.last_name}")
        print(f"    {len(profile.skills_matrix)} compétences détectées")
        print(f"    {len(profile.experience)} expériences\n")

        # Étape 3: Préférences
        logger.info(" Étape 3/4: Configuration des préférences")
        
        if interactive_preferences:
            profile.preferences = collect_preferences(profile.preferences)
        else:
            print(" Préférences: utilisation des valeurs par défaut\n")

        # Étape 4: Sauvegarde
        if save:
            logger.info(f" Étape 4/4: Sauvegarde dans {self.profile_path}")
            print(f" Sauvegarde du profil...")
            
            profile.to_json_file(self.profile_path)
            
            print(f"    Profil sauvegardé: {self.profile_path}\n")

        self._profile = profile

        # Résumé final
        print("=" * 60)
        print(" PROFIL CRÉÉ AVEC SUCCÈS!")
        print("=" * 60)
        print(profile.summary())
        print("=" * 60 + "\n")

        return profile

    def load_profile(self) -> UserProfile:
        """
        Charge un profil existant depuis le fichier JSON.

        Returns:
            UserProfile chargé.

        Raises:
            FileNotFoundError: Si le fichier n'existe pas.
        """
        if not self.profile_path.exists():
            raise FileNotFoundError(
                f"Profil introuvable: {self.profile_path}. "
                "Créez-en un avec create_from_cv()."
            )

        logger.info(f" Chargement du profil depuis {self.profile_path}")
        
        self._profile = UserProfile.from_json_file(self.profile_path)
        
        logger.info(f" Profil chargé: {self._profile.summary()}")
        return self._profile

    def update_preferences(self, preferences: Optional[Preferences] = None) -> UserProfile:
        """
        Met à jour les préférences du profil.

        Args:
            preferences: Nouvelles préférences (ou collecte interactive si None).

        Returns:
            Profil mis à jour.
        """
        if preferences is None:
            preferences = collect_preferences(self.profile.preferences)
        
        self.profile.preferences = preferences
        self.profile.to_json_file(self.profile_path)
        
        logger.info(" Préférences mises à jour")
        return self.profile

    def display_profile(self) -> None:
        """Affiche le profil de manière lisible."""
        p = self.profile
        
        print("\n" + "=" * 60)
        print(" PROFIL UTILISATEUR")
        print("=" * 60)
        
        print(f"\n Identité:")
        print(f"   Nom: {p.identity.first_name} {p.identity.last_name}")
        print(f"   Email: {p.identity.email}")
        if p.identity.phone:
            print(f"   Téléphone: {p.identity.phone}")
        if p.identity.location:
            print(f"   Localisation: {p.identity.location}")
        
        print(f"\n Top Compétences:")
        for skill in p.get_top_skills(5):
            print(f"   • {skill.name} ({skill.level}, {skill.years} ans)")
        
        print(f"\n Expériences ({len(p.experience)}):")
        for exp in p.experience[:3]:
            current = " " if exp.is_current else ""
            print(f"   • {exp.title} @ {exp.company}{current}")
        
        print(f"\n Formation ({len(p.education)}):")
        for edu in p.education[:2]:
            print(f"   • {edu}")
        
        print(f"\n Préférences de recherche:")
        print(f"   Remote: {', '.join(p.preferences.remote_policy)}")
        if p.preferences.min_salary:
            print(f"   Salaire min: {p.preferences.min_salary}€")
        if p.preferences.keywords:
            print(f"   Mots-clés: {', '.join(p.preferences.keywords)}")
        
        print("\n" + "=" * 60 + "\n")

    def export_for_llm(self) -> str:
        """
        Exporte le profil dans un format optimisé pour les prompts LLM.

        Returns:
            Texte structuré du profil.
        """
        p = self.profile
        
        skills_str = ", ".join(
            f"{s.name} ({s.level})" for s in p.get_top_skills(10)
        )
        
        experience_str = "\n".join(
            f"- {e.title} @ {e.company}" for e in p.experience[:5]
        )
        
        return f"""
PROFIL CANDIDAT:
Nom: {p.identity.first_name} {p.identity.last_name}
Email: {p.identity.email}

COMPÉTENCES PRINCIPALES:
{skills_str}

EXPÉRIENCES RÉCENTES:
{experience_str}

POINTS FORTS:
{chr(10).join('- ' + h for h in p.experience_highlights[:5])}

PRÉFÉRENCES:
- Télétravail: {', '.join(p.preferences.remote_policy)}
- Salaire minimum: {p.preferences.min_salary or 'Flexible'}€
- Localisations: {', '.join(p.preferences.preferred_locations) or 'Flexible'}
"""


def create_sample_cv() -> Path:
    """
    Crée un CV exemple pour les tests.

    Returns:
        Chemin vers le CV exemple créé.
    """
    sample_path = DEFAULT_CVS_PATH / "sample_cv.txt"
    
    sample_content = """
ALEX DUPONT
Développeur Full Stack | Python & JavaScript

 alex.dupont@email.com
 +33 6 12 34 56 78
 linkedin.com/in/alexdupont
 Paris, France

---

COMPÉTENCES TECHNIQUES

Langages: Python (5 ans), JavaScript (4 ans), TypeScript (2 ans), SQL (4 ans)
Frameworks: Django, FastAPI, React, Node.js, LangChain
DevOps: Docker, Kubernetes, CI/CD, AWS, GCP
Bases de données: PostgreSQL, MongoDB, Redis
Outils: Git, Linux, Terraform

---

EXPÉRIENCE PROFESSIONNELLE

Développeur Full Stack Senior | TechCorp Paris | 2022 - Présent
- Développement d'une plateforme SaaS avec 50k utilisateurs
- Architecture microservices avec Python/FastAPI et React
- Réduction de 40% des temps de réponse API
- Mise en place de pipelines CI/CD (GitHub Actions)

Développeur Backend | StartupAI Lyon | 2020 - 2022
- Développement d'un chatbot IA avec LangChain et GPT-4
- Optimisation des requêtes SQL (-60% latence)
- Intégration d'APIs tierces (Stripe, SendGrid)

Développeur Junior | WebAgency Marseille | 2018 - 2020
- Création de sites web WordPress et React
- Développement de plugins personnalisés
- Support client et maintenance

---

FORMATION

Master Informatique | Université Paris-Saclay | 2018
Spécialisation: Intelligence Artificielle et Big Data

Licence Informatique | Université Lyon 1 | 2016

---

LANGUES

Français: Natif
Anglais: Courant (C1)
Espagnol: Intermédiaire (B1)

---

CERTIFICATIONS

AWS Solutions Architect Associate | 2023
Google Cloud Professional Data Engineer | 2022
"""
    
    sample_path.parent.mkdir(parents=True, exist_ok=True)
    sample_path.write_text(sample_content.strip(), encoding="utf-8")
    
    logger.info(f" CV exemple créé: {sample_path}")
    return sample_path
