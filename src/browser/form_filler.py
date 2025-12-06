"""
Easy Apply form filler for LinkedIn.

Handles multi-step form navigation and field filling.
"""

from typing import Optional, Dict, Any, List, Literal
from datetime import datetime

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout

from src.profiler.schemas import UserProfile
from src.browser.field_mapper import (
    get_field_value,
    answer_yes_no_question,
    select_dropdown_option,
    generate_text_answer,
)
from src.utils.delays import stochastic_delay, micro_pause
from src.utils.mouse import human_click
from src.utils.logging_config import get_logger

logger = get_logger("browser.form_filler")


# CSS Selectors for Easy Apply modal
MODAL_SELECTORS = [
    ".jobs-easy-apply-modal",
    "[data-test-modal-id='easy-apply-modal']",
    ".artdeco-modal--layer-default",
]

# Field selectors
INPUT_SELECTORS = [
    "input[type='text']:not([readonly])",
    "input[type='email']:not([readonly])",
    "input[type='tel']:not([readonly])",
    "input[type='number']:not([readonly])",
]

SELECT_SELECTORS = [
    "select:not([disabled])",
    "[data-test-select]",
]

TEXTAREA_SELECTORS = [
    "textarea:not([readonly])",
]

RADIO_SELECTORS = [
    "input[type='radio']",
    "[role='radio']",
]

CHECKBOX_SELECTORS = [
    "input[type='checkbox']",
    "[role='checkbox']",
]

# Button selectors
EASY_APPLY_BUTTON_SELECTORS = [
    "button.jobs-apply-button",
    ".jobs-apply-button--top-card",
    "button[aria-label*='Easy Apply']",
    "button[aria-label*='Postuler']",
]

NEXT_BUTTON_SELECTORS = [
    "button[aria-label*='next']",
    "button[aria-label*='Continue']",
    "button[aria-label*='Suivant']",
    "button[data-easy-apply-next-button]",
    ".artdeco-button--primary:has-text('Next')",
    ".artdeco-button--primary:has-text('Suivant')",
]

SUBMIT_BUTTON_SELECTORS = [
    "button[aria-label*='Submit']",
    "button[aria-label*='Soumettre']",
    "button[aria-label*='Envoyer']",
    "button:has-text('Submit application')",
    "button:has-text('Soumettre la candidature')",
]

CLOSE_BUTTON_SELECTORS = [
    "button[aria-label='Dismiss']",
    "button[aria-label='Fermer']",
    ".artdeco-modal__dismiss",
]


StepResult = Literal["next", "submit", "complete", "error"]


class EasyApplyFiller:
    """
    Handles LinkedIn Easy Apply form filling.
    
    Navigates through multi-step forms, fills fields based
    on user profile, and handles common questions.
    """
    
    def __init__(
        self,
        page: Page,
        profile: UserProfile,
        suggested_answer: Optional[str] = None,
        dry_run: bool = False,
    ) -> None:
        """
        Initialize the form filler.
        
        Args:
            page: Playwright page with job posting open.
            profile: User profile for field values.
            suggested_answer: Pre-generated answer for "Why this role?".
            dry_run: If True, don't actually submit.
        """
        self.page = page
        self.profile = profile
        self.suggested_answer = suggested_answer
        self.dry_run = dry_run
        self.step_count = 0
        self.max_steps = 10  # Safety limit
    
    def _find_element(self, selectors: List[str]) -> Optional[Any]:
        """Find first matching element from selector list."""
        for selector in selectors:
            try:
                element = self.page.query_selector(selector)
                if element and element.is_visible():
                    return element
            except Exception:
                continue
        return None
    
    def _wait_for_modal(self, timeout: int = 5000) -> bool:
        """Wait for Easy Apply modal to appear."""
        for selector in MODAL_SELECTORS:
            try:
                self.page.wait_for_selector(selector, timeout=timeout)
                logger.debug(f"Modal found with selector: {selector}")
                return True
            except PlaywrightTimeout:
                continue
        logger.warning("Easy Apply modal not found")
        return False
    
    def open_easy_apply(self) -> bool:
        """
        Click the Easy Apply button to open the modal.
        
        Returns:
            True if modal opened successfully.
        """
        logger.info("Opening Easy Apply modal...")
        
        button = self._find_element(EASY_APPLY_BUTTON_SELECTORS)
        if not button:
            logger.error("Easy Apply button not found")
            return False
        
        try:
            human_click(self.page, button)
            micro_pause()
            
            if self._wait_for_modal():
                logger.info("Easy Apply modal opened")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to open Easy Apply: {e}")
            return False
    
    def _get_field_label(self, field) -> str:
        """Extract the label for a form field."""
        try:
            # Try aria-label
            label = field.get_attribute("aria-label")
            if label:
                return label
            
            # Try associated label element
            field_id = field.get_attribute("id")
            if field_id:
                label_elem = self.page.query_selector(f"label[for='{field_id}']")
                if label_elem:
                    return label_elem.text_content() or ""
            
            # Try parent label
            parent_label = field.evaluate(
                "el => el.closest('label')?.textContent"
            )
            if parent_label:
                return parent_label
            
            # Try placeholder
            placeholder = field.get_attribute("placeholder")
            if placeholder:
                return placeholder
            
            # Try name attribute
            name = field.get_attribute("name")
            if name:
                return name
            
            return ""
            
        except Exception:
            return ""
    
    def _fill_text_field(self, field, label: str) -> bool:
        """Fill a text input field."""
        value = get_field_value(label, self.profile)
        
        if not value:
            logger.debug(f"No value for field: {label}")
            return False
        
        try:
            # Clear existing value
            field.fill("")
            micro_pause()
            
            # Type with human-like delays
            field.type(value, delay=50)
            logger.debug(f"Filled '{label}' with '{value[:20]}...'")
            return True
            
        except Exception as e:
            logger.error(f"Failed to fill field '{label}': {e}")
            return False
    
    def _fill_select_field(self, field, label: str) -> bool:
        """Fill a dropdown/select field."""
        try:
            # Get options
            options = field.query_selector_all("option")
            option_texts = [o.text_content() for o in options if o.text_content()]
            
            if not option_texts:
                return False
            
            # Determine best option
            best_option = select_dropdown_option(label, option_texts, self.profile)
            
            if best_option:
                field.select_option(label=best_option)
                logger.debug(f"Selected '{best_option}' for '{label}'")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Failed to fill select '{label}': {e}")
            return False
    
    def _fill_radio_group(self, question: str) -> bool:
        """Handle yes/no radio button questions."""
        answer = answer_yes_no_question(question, self.profile)
        
        if not answer:
            logger.debug(f"No answer for radio question: {question}")
            return False
        
        try:
            # Find radio buttons in current context
            radios = self.page.query_selector_all("input[type='radio']")
            
            for radio in radios:
                label = self._get_field_label(radio)
                label_lower = label.lower()
                
                if answer == "yes" and ("yes" in label_lower or "oui" in label_lower):
                    human_click(self.page, radio)
                    logger.debug(f"Selected YES for: {question[:30]}...")
                    return True
                    
                if answer == "no" and ("no" in label_lower or "non" in label_lower):
                    human_click(self.page, radio)
                    logger.debug(f"Selected NO for: {question[:30]}...")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"Failed to fill radio: {e}")
            return False
    
    def _fill_textarea(self, field, label: str) -> bool:
        """Fill a textarea field."""
        # Check if this is a "why" question
        if "why" in label.lower() and self.suggested_answer:
            value = self.suggested_answer
        else:
            value = generate_text_answer(label, self.profile)
        
        if not value:
            logger.debug(f"No answer for textarea: {label}")
            return False
        
        try:
            field.fill("")
            micro_pause()
            field.type(value, delay=30)
            logger.debug(f"Filled textarea '{label[:20]}...'")
            return True
            
        except Exception as e:
            logger.error(f"Failed to fill textarea: {e}")
            return False
    
    def fill_current_step(self) -> int:
        """
        Fill all fields in the current form step.
        
        Returns:
            Number of fields filled.
        """
        filled_count = 0
        
        # Fill text inputs
        for selector in INPUT_SELECTORS:
            try:
                fields = self.page.query_selector_all(selector)
                for field in fields:
                    if not field.is_visible():
                        continue
                    label = self._get_field_label(field)
                    if label and self._fill_text_field(field, label):
                        filled_count += 1
                        micro_pause()
            except Exception:
                continue
        
        # Fill selects
        for selector in SELECT_SELECTORS:
            try:
                fields = self.page.query_selector_all(selector)
                for field in fields:
                    if not field.is_visible():
                        continue
                    label = self._get_field_label(field)
                    if label and self._fill_select_field(field, label):
                        filled_count += 1
                        micro_pause()
            except Exception:
                continue
        
        # Fill textareas
        for selector in TEXTAREA_SELECTORS:
            try:
                fields = self.page.query_selector_all(selector)
                for field in fields:
                    if not field.is_visible():
                        continue
                    label = self._get_field_label(field)
                    if label and self._fill_textarea(field, label):
                        filled_count += 1
                        micro_pause()
            except Exception:
                continue
        
        logger.info(f"Filled {filled_count} fields in step {self.step_count + 1}")
        return filled_count
    
    def click_next_or_submit(self) -> StepResult:
        """
        Click the next or submit button.
        
        Returns:
            "next" if more steps, "submit" if final, "error" if failed.
        """
        stochastic_delay(mu=0.5, sigma=0.2)
        
        # Check for submit button first
        submit_btn = self._find_element(SUBMIT_BUTTON_SELECTORS)
        if submit_btn:
            if self.dry_run:
                logger.info("[DRY RUN] Would click Submit")
                return "complete"
            
            try:
                human_click(self.page, submit_btn)
                stochastic_delay(mu=2.0, sigma=0.5)
                logger.info("Clicked Submit button")
                return "submit"
            except Exception as e:
                logger.error(f"Failed to click Submit: {e}")
                return "error"
        
        # Try next button
        next_btn = self._find_element(NEXT_BUTTON_SELECTORS)
        if next_btn:
            try:
                human_click(self.page, next_btn)
                stochastic_delay(mu=1.0, sigma=0.3)
                logger.info("Clicked Next button")
                return "next"
            except Exception as e:
                logger.error(f"Failed to click Next: {e}")
                return "error"
        
        logger.warning("No Next or Submit button found")
        return "error"
    
    def close_modal(self) -> None:
        """Close the Easy Apply modal."""
        close_btn = self._find_element(CLOSE_BUTTON_SELECTORS)
        if close_btn:
            try:
                human_click(self.page, close_btn)
                micro_pause()
            except Exception:
                pass
    
    def complete_application(self) -> bool:
        """
        Complete the entire Easy Apply process.
        
        Returns:
            True if application submitted successfully.
        """
        logger.info("Starting Easy Apply completion...")
        
        if not self.open_easy_apply():
            return False
        
        while self.step_count < self.max_steps:
            self.step_count += 1
            logger.info(f"Processing step {self.step_count}...")
            
            # Fill current step
            stochastic_delay(mu=1.0, sigma=0.3)
            self.fill_current_step()
            
            # Move to next step
            result = self.click_next_or_submit()
            
            if result == "complete":
                logger.info("Application completed (dry run)")
                return True
                
            if result == "submit":
                # Wait for confirmation
                stochastic_delay(mu=2.0, sigma=0.5)
                logger.info("Application submitted successfully")
                return True
                
            if result == "error":
                logger.error("Failed to advance form")
                self.close_modal()
                return False
            
            # Wait for next step to load
            stochastic_delay(mu=1.5, sigma=0.4)
        
        logger.error(f"Exceeded max steps ({self.max_steps})")
        self.close_modal()
        return False
