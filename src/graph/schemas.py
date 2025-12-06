"""
Schémas Pydantic pour le graphe LangGraph.

Définit les structures de données pour:
- JobPost: Offre d'emploi scrapée
- MatchResult: Résultat d'analyse CV vs Offre
- SessionStats: Statistiques de session
"""

from datetime import datetime
from typing import Optional, List, Literal

from pydantic import BaseModel, Field


RiskLevel = Literal["low", "medium", "high"]


class JobPost(BaseModel):
    """
    Représente une offre d'emploi LinkedIn scrapée.

    Contient toutes les informations extraites d'une job card
    et de la page détaillée de l'offre.
    """

    # Identifiants
    id: str = Field(
        ...,
        description="ID unique LinkedIn (data-job-id)",
    )
    url: str = Field(
        ...,
        description="URL complète de l'offre",
    )

    # Informations principales
    title: str = Field(
        ...,
        description="Titre du poste",
    )
    company: str = Field(
        ...,
        description="Nom de l'entreprise",
    )
    location: str = Field(
        default="Non spécifié",
        description="Localisation du poste",
    )

    # Détails
    remote_type: Optional[str] = Field(
        default=None,
        description="Remote/Hybrid/On-site",
    )
    description: str = Field(
        default="",
        description="Description complète du poste",
    )
    requirements: Optional[str] = Field(
        default=None,
        description="Exigences extraites",
    )

    # Type de candidature
    easy_apply: bool = Field(
        default=True,
        description="Bouton Easy Apply disponible",
    )
    external_apply_url: Optional[str] = Field(
        default=None,
        description="URL externe si pas Easy Apply",
    )

    # Métadonnées
    posted_date: Optional[str] = Field(
        default=None,
        description="Date de publication (relative ou absolue)",
    )
    applicants_count: Optional[str] = Field(
        default=None,
        description="Nombre de candidats",
    )
    salary_info: Optional[str] = Field(
        default=None,
        description="Informations salariales si disponibles",
    )

    # Timestamps
    scraped_at: datetime = Field(
        default_factory=datetime.now,
        description="Timestamp de scraping",
    )

    def __str__(self) -> str:
        return f"{self.title} @ {self.company} ({self.location})"

    def summary(self) -> str:
        """Résumé concis pour affichage."""
        remote = f" [{self.remote_type}]" if self.remote_type else ""
        return f"{self.title} @ {self.company}{remote} - {self.location}"


class MatchResult(BaseModel):
    """
    Résultat de l'analyse de compatibilité CV vs Offre.

    Produit par le nœud Analyze après appel à GPT-4o.
    """

    # Score global
    score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Score de compatibilité (0-100)",
    )

    # Analyse des requirements
    hard_requirements_met: bool = Field(
        default=True,
        description="Les hard requirements sont-ils satisfaits?",
    )
    missing_requirements: List[str] = Field(
        default_factory=list,
        description="Requirements manquants",
    )

    # Matching skills
    matching_skills: List[str] = Field(
        default_factory=list,
        description="Compétences qui matchent",
    )
    missing_skills: List[str] = Field(
        default_factory=list,
        description="Compétences manquantes demandées",
    )

    # Raisonnement LLM
    reasoning: str = Field(
        ...,
        description="Explication du score par le LLM",
    )

    # Réponse générée
    suggested_answer: Optional[str] = Field(
        default=None,
        description="Réponse générée pour 'Pourquoi ce poste?'",
    )

    # Niveau de risque
    risk_level: RiskLevel = Field(
        default="medium",
        description="Niveau de risque de la candidature",
    )
    risk_factors: List[str] = Field(
        default_factory=list,
        description="Facteurs de risque identifiés",
    )

    def is_good_match(self) -> bool:
        """Vérifie si c'est un bon match (score >= 60)."""
        return self.score >= 60

    def requires_human_review(self) -> bool:
        """Vérifie si une validation humaine est nécessaire."""
        return (
            self.score < 80
            or self.risk_level != "low"
            or not self.hard_requirements_met
        )

    def summary(self) -> str:
        """Résumé pour affichage."""
        risk_emoji = {"low": "", "medium": "", "high": ""}
        return (
            f"Score: {self.score}/100 {risk_emoji[self.risk_level]} | "
            f"Skills: {len(self.matching_skills)} matching, {len(self.missing_skills)} missing"
        )


class SessionStats(BaseModel):
    """
    Statistiques d'une session d'exécution de l'agent.
    """

    session_start: datetime = Field(
        default_factory=datetime.now,
        description="Début de la session",
    )
    session_end: Optional[datetime] = Field(
        default=None,
        description="Fin de la session",
    )

    # Compteurs
    jobs_scraped: int = Field(default=0, description="Offres scrapées")
    jobs_analyzed: int = Field(default=0, description="Offres analysées")
    jobs_applied: int = Field(default=0, description="Candidatures envoyées")
    jobs_skipped: int = Field(default=0, description="Offres ignorées")
    jobs_pending_review: int = Field(default=0, description="En attente de validation")

    # Erreurs
    errors_count: int = Field(default=0, description="Nombre d'erreurs")
    last_error: Optional[str] = Field(default=None, description="Dernière erreur")

    def duration_seconds(self) -> float:
        """Durée de la session en secondes."""
        end = self.session_end or datetime.now()
        return (end - self.session_start).total_seconds()

    def summary(self) -> str:
        """Résumé des statistiques."""
        duration = self.duration_seconds() / 60  # en minutes
        return (
            f" Session: {duration:.1f}min | "
            f"Scraped: {self.jobs_scraped} | "
            f"Analyzed: {self.jobs_analyzed} | "
            f"Applied: {self.jobs_applied} | "
            f"Skipped: {self.jobs_skipped}"
        )


class HumanReviewRequest(BaseModel):
    """
    Requête de validation humaine pour le HITL.

    Envoyée quand l'agent a besoin d'une approbation.
    """

    job: JobPost
    analysis: MatchResult
    message: str = Field(
        default="Validation requise pour cette candidature",
    )
    suggested_action: Literal["apply", "skip"] = Field(
        default="apply",
        description="Action suggérée par l'agent",
    )

    def display(self) -> str:
        """Affichage formaté pour le terminal."""
        return f"""
{'=' * 60}
 VALIDATION HUMAINE REQUISE
{'=' * 60}

 Offre: {self.job.summary()}
 URL: {self.job.url}

 Analyse:
   Score: {self.analysis.score}/100
   Risk: {self.analysis.risk_level}
   
 Raisonnement:
   {self.analysis.reasoning}

{' Missing: ' + ', '.join(self.analysis.missing_requirements) if self.analysis.missing_requirements else ''}

 Skills Match: {', '.join(self.analysis.matching_skills[:5])}

 Suggestion agent: {self.suggested_action.upper()}

{'=' * 60}
Actions: [A]pprove  [S]kip  [B]lacklist company
{'=' * 60}
"""


class HumanReviewResponse(BaseModel):
    """
    Réponse de l'utilisateur à une requête de validation.
    """

    action: Literal["approve", "skip", "blacklist"] = Field(
        ...,
        description="Action choisie par l'utilisateur",
    )
    notes: Optional[str] = Field(
        default=None,
        description="Notes optionnelles",
    )
