"""
Construction du graphe StateGraph principal.

Ce module assemble tous les nœuds et edges pour créer
l'agent Career Wingman complet avec LangGraph.
"""

from typing import Optional, Dict, Any
from datetime import datetime
from pathlib import Path

from langgraph.graph import StateGraph, END

try:
    from langgraph_checkpoint_sqlite import SqliteSaver
except ImportError:
    # Fallback for older versions
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
    except ImportError:
        SqliteSaver = None

from src.config import PROJECT_ROOT
from src.graph.state import AgentState, create_initial_state
from src.graph.nodes.scout import scout_node, scout_node_mock
from src.graph.nodes.analyze import analyze_node, analyze_node_mock
from src.graph.nodes.decide import decide_node, route_decision, should_continue, skip_node
from src.graph.nodes.human import human_review_node
from src.graph.nodes.apply import apply_node, apply_node_dry_run
from src.graph.nodes.utils import pick_next_job_node
from src.profiler.schemas import UserProfile
from src.utils.logging_config import get_logger, setup_logging

logger = get_logger("graph")


# Chemin par défaut pour la base de données des checkpoints
DEFAULT_CHECKPOINT_DB = PROJECT_ROOT / "data" / "checkpoints.db"


def build_career_agent(
    use_mock: bool = False,
    dry_run: bool = True,
    checkpoint_path: Optional[Path] = None,
) -> StateGraph:
    """
    Construit le graphe StateGraph de l'agent Career Wingman.

    Architecture du graphe:
    ```
    scout  pick  [continue?]  analyze  decide  [route]
                                                     
                     END                    skip/human/apply
                                                    
                                            pick  pick
    ```

    Args:
        use_mock: Si True, utilise les nœuds mock (sans API/navigateur).
        dry_run: Si True, utilise apply_node_dry_run (pas de vraie soumission).
        checkpoint_path: Chemin vers la DB SQLite pour la persistence.

    Returns:
        Graphe compilé prêt à l'exécution.
    """
    logger.info(" Construction du graphe LangGraph...")

    # Créer le graphe avec le state type
    workflow = StateGraph(AgentState)

    # ============================================================
    # SÉLECTION DES NŒUDS (mock vs réel)
    # ============================================================

    _scout = scout_node_mock if use_mock else scout_node
    _analyze = analyze_node_mock if use_mock else analyze_node
    _apply = apply_node_dry_run if dry_run else apply_node

    # ============================================================
    # AJOUT DES NŒUDS
    # ============================================================

    workflow.add_node("scout", _scout)
    workflow.add_node("pick", pick_next_job_node)
    workflow.add_node("analyze", _analyze)
    workflow.add_node("decide", decide_node)
    workflow.add_node("skip", skip_node)
    workflow.add_node("human_review", human_review_node)
    workflow.add_node("apply", _apply)

    # ============================================================
    # DÉFINITION DES EDGES
    # ============================================================

    # Point d'entrée: toujours commencer par scout
    workflow.set_entry_point("scout")

    # scout  pick (toujours)
    workflow.add_edge("scout", "pick")

    # pick  [conditionnel]  analyze ou END
    workflow.add_conditional_edges(
        "pick",
        should_continue,
        {
            "continue": "analyze",
            "end": END,
        }
    )

    # analyze  decide (toujours)
    workflow.add_edge("analyze", "decide")

    # decide  [conditionnel]  skip, human, ou apply
    workflow.add_conditional_edges(
        "decide",
        route_decision,
        {
            "skip": "skip",
            "human": "human_review",
            "apply": "apply",
        }
    )

    # skip  pick (boucle pour le prochain job)
    workflow.add_edge("skip", "pick")

    # human_review  apply (si approuvé, la logique est dans le nœud)
    # NOTE: Le nœud human_review modifie decision, puis on route vers apply ou skip
    # Pour simplifier, on va directement vers apply et le nœud gère le skip en interne
    workflow.add_edge("human_review", "apply")

    # apply  pick (boucle pour le prochain job)
    workflow.add_edge("apply", "pick")

    # ============================================================
    # COMPILATION
    # ============================================================

    logger.info("Compiling graph...")
    
    # Note: Checkpointer disabled due to API version differences
    # Can be re-enabled when langgraph stabilizes
    compiled = workflow.compile()
    logger.info("Graph compiled successfully")

    return compiled


def run_agent_session(
    profile: UserProfile,
    keywords: Optional[list] = None,
    location: str = "France",
    max_applications: int = 20,
    use_mock: bool = False,
    dry_run: bool = True,
    thread_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Exécute une session complète de l'agent.

    Cette fonction:
    1. Crée l'état initial à partir du profil
    2. Compile le graphe
    3. Exécute le graphe jusqu'à END
    4. Retourne les statistiques finales

    Args:
        profile: Profil utilisateur chargé.
        keywords: Mots-clés de recherche (optionnel).
        location: Localisation de recherche.
        max_applications: Limite quotidienne.
        use_mock: Mode mock (sans API/navigateur).
        dry_run: Mode dry-run (pas de vraie soumission).
        thread_id: ID de thread pour la persistence.

    Returns:
        Dictionnaire avec les résultats de la session.

    Example:
        >>> profile = Profiler().load_profile()
        >>> results = run_agent_session(profile, keywords=["Python"])
        >>> print(results["stats"].summary())
    """
    setup_logging()
    
    print("\n" + "=" * 60)
    print(" CAREER WINGMAN - DÉMARRAGE SESSION")
    print("=" * 60)
    print(f"Profil: {profile.identity.first_name} {profile.identity.last_name}")
    print(f"Keywords: {keywords or profile.preferences.keywords or ['(default)']}")
    print(f"Location: {location}")
    print(f"Mode: {'MOCK' if use_mock else 'REAL'} | {'DRY-RUN' if dry_run else 'LIVE'}")
    print(f"Limite: {max_applications} candidatures/jour")
    print("=" * 60 + "\n")

    # Créer l'état initial
    initial_state = create_initial_state(
        user_profile=profile,
        keywords=keywords,
        location=location,
        max_applications=max_applications,
    )

    # Construire le graphe
    graph = build_career_agent(use_mock=use_mock, dry_run=dry_run)

    # Configuration de l'exécution
    # Always provide thread_id for checkpointer
    import uuid
    actual_thread_id = thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": actual_thread_id}}

    # Exécuter le graphe
    logger.info(" Démarrage de l'exécution du graphe...")

    try:
        final_state = None
        
        # Stream les événements pour voir la progression
        for event in graph.stream(initial_state, config):
            # Chaque event est un dict {node_name: output}
            for node_name, output in event.items():
                if output:
                    logger.debug(f"Node '{node_name}' completed")
                    final_state = {**initial_state, **output} if final_state is None else {**final_state, **output}

        # Récupérer les stats finales
        if final_state:
            stats = final_state.get("stats")
            if stats:
                stats.session_end = datetime.now()

            print("\n" + "=" * 60)
            print(" SESSION TERMINÉE - RÉSULTATS")
            print("=" * 60)
            if stats:
                print(stats.summary())
            print(f"Candidatures aujourd'hui: {final_state.get('daily_applications', 0)}")
            if final_state.get("error"):
                print(f" Dernière erreur: {final_state.get('error')}")
            print("=" * 60 + "\n")

            return {
                "success": True,
                "stats": stats,
                "final_state": final_state,
                "daily_applications": final_state.get("daily_applications", 0),
                "error": final_state.get("error"),
            }

        return {
            "success": False,
            "error": "Aucun état final retourné",
        }

    except KeyboardInterrupt:
        logger.info(" Session interrompue par l'utilisateur")
        return {
            "success": False,
            "error": "Interruption utilisateur",
        }

    except Exception as e:
        logger.error(f" Erreur session: {e}")
        return {
            "success": False,
            "error": str(e),
        }


def visualize_graph() -> None:
    """
    Affiche une représentation ASCII du graphe.

    Utile pour le debug et la documentation.
    """
    print("""
    
                        CAREER WINGMAN GRAPH                     
    
                                                                 
                                                      
         START                                                 
                                                      
                                                                
                                                                
            Scrape LinkedIn jobs                     
         SCOUT                                
                                                    
                                                              
                                                              
                                                    
         PICK              
                                                   
                                                             
       should_continue?                                       
                                                             
                                                   
        continue                        
                       END                               
                                      
                                                            
                                                            
            GPT-4o matching                       
        ANALYZE                                            
                                                  
                                                            
                                                            
            Score routing                         
        DECIDE                                             
                                                  
                                                            
       route_decision                                        
                                                            
                              
                                                         
                                                         
     SKIP HUMAN APPLY                                       
                                                         
                                   
                                                           
                      
                                                              
                                 
                                                                 
    
    
    Legend:
     SCOUT:  LinkedIn scraping (stealth navigation)
     PICK:   Select next job from queue
     ANALYZE: CV vs Job matching (GPT-4o)
     DECIDE: Route based on score (60/80 thresholds)
     SKIP:   Mark job as skipped
     HUMAN:  Human-in-the-Loop validation
     APPLY:  Submit application (Phase 4: form filling)
    """)
