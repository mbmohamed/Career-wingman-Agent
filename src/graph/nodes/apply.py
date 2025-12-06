"""
Node Apply - Easy Apply form submission.

Handles real form filling using the EasyApplyFiller class.
"""

from typing import Dict, Any
from datetime import datetime

from src.graph.schemas import JobPost, MatchResult
from src.graph.nodes.utils import mark_job_processed, update_stats
from src.browser.manager import BrowserManager
from src.browser.form_filler import EasyApplyFiller
from src.profiler.schemas import UserProfile
from src.utils.delays import stochastic_delay
from src.utils.logging_config import get_logger

logger = get_logger("graph.nodes.apply")


def apply_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Apply Node - Submit an Easy Apply application.
    
    Process:
    1. Open browser and navigate to job URL
    2. Click Easy Apply button
    3. Fill form fields from profile
    4. Submit application
    
    Args:
        state: Graph state with current_job and user_profile.
        
    Returns:
        Updated state with application_status.
    """
    current_job: JobPost = state.get("current_job")
    user_profile: UserProfile = state.get("user_profile")
    match_result: MatchResult = state.get("match_result")
    daily_apps = state.get("daily_applications", 0)
    max_apps = state.get("max_daily_applications", 20)
    
    if not current_job:
        logger.warning("No job to apply to")
        return {
            "application_status": "failed",
            "error": "No current job",
        }
    
    if not user_profile:
        logger.error("User profile missing")
        return {
            "application_status": "failed",
            "error": "User profile required",
        }
    
    # Check daily limit
    if daily_apps >= max_apps:
        logger.info(f"Daily limit reached ({daily_apps}/{max_apps})")
        return {
            "application_status": "skipped",
            "should_continue": False,
            **mark_job_processed(state, current_job.id),
        }
    
    logger.info(f"Applying to: {current_job.title} @ {current_job.company}")
    
    # Check Easy Apply availability
    if not current_job.easy_apply:
        logger.warning("Job does not support Easy Apply - skipping")
        return {
            "application_status": "skipped",
            **mark_job_processed(state, current_job.id),
            **update_stats(state, skipped=1),
        }
    
    # Get suggested answer from analysis
    suggested_answer = None
    if match_result and match_result.suggested_answer:
        suggested_answer = match_result.suggested_answer
    
    try:
        # Initialize browser
        browser_manager = BrowserManager()
        page = browser_manager.launch(restore_auth=True)
        
        # Verify authentication
        if not browser_manager.is_logged_in():
            logger.error("LinkedIn session expired")
            browser_manager.close()
            return {
                "application_status": "failed",
                "error": "Session expired - run test_phase1.py --mode=login",
                **mark_job_processed(state, current_job.id),
                **update_stats(state, errors=1, error_msg="Session expired"),
            }
        
        # Navigate to job page
        logger.info(f"Navigating to: {current_job.url}")
        browser_manager.navigate(current_job.url)
        stochastic_delay(mu=2.0, sigma=0.5)
        
        # Initialize form filler
        filler = EasyApplyFiller(
            page=page,
            profile=user_profile,
            suggested_answer=suggested_answer,
            dry_run=False,
        )
        
        # Complete application
        success = filler.complete_application()
        
        # Close browser
        browser_manager.close()
        
        if success:
            logger.info("Application submitted successfully")
            return {
                "application_status": "submitted",
                "daily_applications": daily_apps + 1,
                **mark_job_processed(state, current_job.id),
                **update_stats(state, applied=1),
            }
        else:
            logger.error("Application failed")
            return {
                "application_status": "failed",
                **mark_job_processed(state, current_job.id),
                **update_stats(state, errors=1, error_msg="Form submission failed"),
            }
            
    except Exception as e:
        logger.error(f"Application error: {e}")
        return {
            "application_status": "failed",
            "error": str(e),
            **mark_job_processed(state, current_job.id),
            **update_stats(state, errors=1, error_msg=str(e)),
        }


def apply_node_dry_run(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Dry-run mode: Log intent without submitting.
    
    Opens the form but doesn't click submit.
    Useful for testing the flow.
    """
    current_job = state.get("current_job")
    user_profile = state.get("user_profile")
    match_result = state.get("match_result")
    daily_apps = state.get("daily_applications", 0)
    
    if not current_job:
        return {"application_status": "skipped"}
    
    logger.info("=" * 60)
    logger.info("DRY RUN - Application NOT submitted")
    logger.info("=" * 60)
    logger.info(f"Job: {current_job.title} @ {current_job.company}")
    logger.info(f"URL: {current_job.url}")
    
    if match_result:
        logger.info(f"Score: {match_result.score}/100")
        logger.info(f"Suggested answer: {match_result.suggested_answer or 'N/A'}")
    
    if user_profile:
        logger.info(f"Profile: {user_profile.identity.first_name} {user_profile.identity.last_name}")
    
    logger.info("=" * 60)
    
    return {
        "application_status": "dry_run",
        "daily_applications": daily_apps + 1,
        **mark_job_processed(state, current_job.id),
        **update_stats(state, applied=1),
    }


def apply_node_with_browser(
    state: Dict[str, Any],
    browser_manager: BrowserManager,
) -> Dict[str, Any]:
    """
    Apply node variant that receives an existing browser instance.
    
    Used when the browser is already open from scout phase.
    
    Args:
        state: Graph state.
        browser_manager: Existing browser manager instance.
        
    Returns:
        Updated state.
    """
    current_job = state.get("current_job")
    user_profile = state.get("user_profile")
    match_result = state.get("match_result")
    daily_apps = state.get("daily_applications", 0)
    
    if not current_job or not user_profile:
        return {"application_status": "failed", "error": "Missing data"}
    
    if not current_job.easy_apply:
        return {
            "application_status": "skipped",
            **mark_job_processed(state, current_job.id),
        }
    
    try:
        page = browser_manager.page
        
        # Navigate to job
        browser_manager.navigate(current_job.url)
        stochastic_delay(mu=2.0, sigma=0.5)
        
        # Get suggested answer
        suggested_answer = None
        if match_result:
            suggested_answer = match_result.suggested_answer
        
        # Fill and submit
        filler = EasyApplyFiller(
            page=page,
            profile=user_profile,
            suggested_answer=suggested_answer,
            dry_run=False,
        )
        
        success = filler.complete_application()
        
        if success:
            return {
                "application_status": "submitted",
                "daily_applications": daily_apps + 1,
                **mark_job_processed(state, current_job.id),
                **update_stats(state, applied=1),
            }
        else:
            return {
                "application_status": "failed",
                **mark_job_processed(state, current_job.id),
                **update_stats(state, errors=1),
            }
            
    except Exception as e:
        logger.error(f"Apply error: {e}")
        return {
            "application_status": "failed",
            "error": str(e),
            **mark_job_processed(state, current_job.id),
        }

