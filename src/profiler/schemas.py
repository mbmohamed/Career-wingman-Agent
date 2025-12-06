"""
Schémas Pydantic pour le profil utilisateur.

Ces modèles définissent la structure de données du profil
qui sera utilisé pour le matching et le remplissage de formulaires.
Basé sur le Cahier des Charges v1.0.
"""

from datetime import date
from typing import List, Optional, Literal
from pathlib import Path

from pydantic import BaseModel, Field, EmailStr, field_validator


class Identity(BaseModel):
    """Informations d'identité de l'utilisateur."""

    first_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Prénom",
    )
    last_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Nom de famille",
    )
    email: EmailStr = Field(
        ...,
        description="Adresse email professionnelle",
    )
    phone: Optional[str] = Field(
        default=None,
        description="Numéro de téléphone (format international)",
    )
    linkedin_url: Optional[str] = Field(
        default=None,
        description="URL du profil LinkedIn",
    )
    location: Optional[str] = Field(
        default=None,
        description="Ville, Pays",
    )
    
    @field_validator("phone", mode="before")
    @classmethod
    def clean_phone(cls, v: Optional[str]) -> Optional[str]:
        """Nettoie le numéro de téléphone."""
        if v is None:
            return None
        # Garder uniquement les chiffres et le +
        cleaned = "".join(c for c in v if c.isdigit() or c == "+")
        return cleaned if cleaned else None


SkillLevel = Literal["Beginner", "Intermediate", "Advanced", "Expert"]


class Skill(BaseModel):
    """Compétence technique avec niveau d'expertise."""

    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Nom de la compétence (ex: Python, Docker)",
    )
    level: SkillLevel = Field(
        default="Intermediate",
        description="Niveau de maîtrise",
    )
    years: int = Field(
        default=0,
        ge=0,
        le=50,
        description="Années d'expérience",
    )
    
    def __str__(self) -> str:
        return f"{self.name} ({self.level}, {self.years}y)"


class Education(BaseModel):
    """Formation académique."""

    degree: str = Field(
        ...,
        description="Diplôme obtenu (ex: Master Informatique)",
    )
    institution: str = Field(
        ...,
        description="École ou université",
    )
    year: Optional[int] = Field(
        default=None,
        ge=1950,
        le=2030,
        description="Année d'obtention",
    )
    field_of_study: Optional[str] = Field(
        default=None,
        description="Domaine d'études",
    )
    
    def __str__(self) -> str:
        year_str = f" ({self.year})" if self.year else ""
        return f"{self.degree} - {self.institution}{year_str}"


class Experience(BaseModel):
    """Expérience professionnelle."""

    title: str = Field(
        ...,
        description="Titre du poste",
    )
    company: str = Field(
        ...,
        description="Nom de l'entreprise",
    )
    start_date: Optional[str] = Field(
        default=None,
        description="Date de début (format: YYYY-MM ou YYYY)",
    )
    end_date: Optional[str] = Field(
        default=None,
        description="Date de fin (None si poste actuel)",
    )
    description: Optional[str] = Field(
        default=None,
        description="Description des responsabilités",
    )
    highlights: List[str] = Field(
        default_factory=list,
        description="Points forts / réalisations",
    )
    
    @property
    def is_current(self) -> bool:
        """Vérifie si c'est le poste actuel."""
        return self.end_date is None
    
    def __str__(self) -> str:
        current = " (Current)" if self.is_current else ""
        return f"{self.title} @ {self.company}{current}"


RemotePolicy = Literal["Remote", "Hybrid", "On-site"]


class Preferences(BaseModel):
    """Préférences de recherche d'emploi."""

    remote_policy: List[RemotePolicy] = Field(
        default_factory=lambda: ["Remote", "Hybrid"],
        description="Politiques de télétravail acceptées",
    )
    min_salary: Optional[int] = Field(
        default=None,
        ge=0,
        description="Salaire minimum annuel (€)",
    )
    max_salary: Optional[int] = Field(
        default=None,
        ge=0,
        description="Salaire maximum souhaité (€)",
    )
    blacklisted_companies: List[str] = Field(
        default_factory=list,
        description="Entreprises à éviter",
    )
    preferred_locations: List[str] = Field(
        default_factory=list,
        description="Villes/régions préférées",
    )
    job_types: List[str] = Field(
        default_factory=lambda: ["CDI", "Full-time"],
        description="Types de contrat acceptés",
    )
    keywords: List[str] = Field(
        default_factory=list,
        description="Mots-clés pour la recherche (postes ciblés)",
    )


class UserProfile(BaseModel):
    """
    Profil complet de l'utilisateur.
    
    Structure principale utilisée par l'agent pour:
    - Matcher les offres d'emploi
    - Remplir les formulaires Easy Apply
    - Générer des réponses personnalisées
    """

    identity: Identity = Field(
        ...,
        description="Informations d'identité",
    )
    skills_matrix: List[Skill] = Field(
        default_factory=list,
        description="Matrice des compétences",
    )
    experience: List[Experience] = Field(
        default_factory=list,
        description="Expériences professionnelles",
    )
    experience_highlights: List[str] = Field(
        default_factory=list,
        description="Points forts extraits des expériences",
    )
    education: List[Education] = Field(
        default_factory=list,
        description="Formations académiques",
    )
    languages: List[str] = Field(
        default_factory=lambda: ["Français", "Anglais"],
        description="Langues parlées",
    )
    preferences: Preferences = Field(
        default_factory=Preferences,
        description="Préférences de recherche",
    )
    cv_source_path: Optional[str] = Field(
        default=None,
        description="Chemin du CV source",
    )
    raw_cv_text: Optional[str] = Field(
        default=None,
        description="Texte brut du CV (pour référence)",
    )
    
    def get_skills_by_level(self, level: SkillLevel) -> List[Skill]:
        """Retourne les compétences d'un niveau donné."""
        return [s for s in self.skills_matrix if s.level == level]
    
    def get_top_skills(self, n: int = 5) -> List[Skill]:
        """Retourne les N compétences principales (Expert/Advanced)."""
        priority = {"Expert": 0, "Advanced": 1, "Intermediate": 2, "Beginner": 3}
        sorted_skills = sorted(
            self.skills_matrix,
            key=lambda s: (priority.get(s.level, 4), -s.years),
        )
        return sorted_skills[:n]
    
    def has_skill(self, skill_name: str) -> bool:
        """Vérifie si l'utilisateur possède une compétence."""
        skill_lower = skill_name.lower()
        return any(s.name.lower() == skill_lower for s in self.skills_matrix)
    
    def total_years_experience(self) -> int:
        """Calcule le nombre total d'années d'expérience."""
        # Estimation basée sur les compétences
        if self.skills_matrix:
            return max(s.years for s in self.skills_matrix)
        return 0
    
    def summary(self) -> str:
        """Génère un résumé du profil."""
        top_skills = ", ".join(s.name for s in self.get_top_skills(3))
        return (
            f"{self.identity.first_name} {self.identity.last_name} | "
            f"{len(self.skills_matrix)} skills | "
            f"Top: {top_skills}"
        )
    
    def to_json_file(self, path: Path) -> None:
        """Sauvegarde le profil en JSON."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")
    
    @classmethod
    def from_json_file(cls, path: Path) -> "UserProfile":
        """Charge le profil depuis un fichier JSON."""
        return cls.model_validate_json(path.read_text(encoding="utf-8"))
