"""
Techniques anti-détection pour Career Wingman.

Applique des modifications au contexte Playwright pour
masquer les signatures de bot et imiter un navigateur réel.
"""

import random
from typing import Dict, List, Any

from playwright.sync_api import BrowserContext

from src.utils.logging_config import get_logger

logger = get_logger("browser.stealth")


# User-Agents réalistes (Chrome sur différents OS)
USER_AGENTS: List[str] = [
    # Windows Chrome
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    # macOS Chrome
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    # Linux Chrome
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]


# Résolutions d'écran communes
VIEWPORTS: List[Dict[str, int]] = [
    {"width": 1920, "height": 1080},
    {"width": 1680, "height": 1050},
    {"width": 1536, "height": 864},
    {"width": 1440, "height": 900},
    {"width": 1366, "height": 768},
]


# Script d'injection pour masquer les propriétés de bot
STEALTH_SCRIPT = """
// Masquer navigator.webdriver
Object.defineProperty(navigator, 'webdriver', {
    get: () => undefined,
    configurable: true
});

// Masquer les propriétés Playwright/Puppeteer
delete navigator.__proto__.webdriver;

// Simuler les plugins (un vrai navigateur en a)
Object.defineProperty(navigator, 'plugins', {
    get: () => {
        const plugins = [
            {
                name: 'Chrome PDF Plugin',
                description: 'Portable Document Format',
                filename: 'internal-pdf-viewer',
                length: 1
            },
            {
                name: 'Chrome PDF Viewer',
                description: '',
                filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai',
                length: 1
            },
            {
                name: 'Native Client',
                description: '',
                filename: 'internal-nacl-plugin',
                length: 2
            }
        ];
        plugins.item = (i) => plugins[i];
        plugins.namedItem = (name) => plugins.find(p => p.name === name);
        plugins.refresh = () => {};
        return plugins;
    },
    configurable: true
});

// Simuler les langues
Object.defineProperty(navigator, 'languages', {
    get: () => ['fr-FR', 'fr', 'en-US', 'en'],
    configurable: true
});

// Masquer l'absence de permission
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => (
    parameters.name === 'notifications' ?
        Promise.resolve({ state: Notification.permission }) :
        originalQuery(parameters)
);

// Simuler un vrai canvas (anti fingerprinting basique)
const originalGetContext = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function(type, attributes) {
    const context = originalGetContext.call(this, type, attributes);
    if (type === '2d' && context) {
        const originalGetImageData = context.getImageData;
        context.getImageData = function(...args) {
            const imageData = originalGetImageData.apply(this, args);
            // Ajouter un bruit imperceptible pour éviter le fingerprinting exact
            for (let i = 0; i < imageData.data.length; i += 4) {
                imageData.data[i] = imageData.data[i] ^ (Math.random() < 0.01 ? 1 : 0);
            }
            return imageData;
        };
    }
    return context;
};

// Masquer le chrome automation
window.chrome = {
    runtime: {},
    loadTimes: function() {
        return {
            requestTime: Date.now() * 0.001,
            startLoadTime: Date.now() * 0.001 - 0.5,
            commitLoadTime: Date.now() * 0.001 - 0.3,
            finishDocumentLoadTime: Date.now() * 0.001 - 0.1,
            finishLoadTime: Date.now() * 0.001,
            firstPaintTime: Date.now() * 0.001 - 0.4,
            firstPaintAfterLoadTime: 0,
            navigationType: 'Other',
            wasFetchedViaSpdy: false,
            wasNpnNegotiated: false,
            npnNegotiatedProtocol: 'http/1.1',
            wasAlternateProtocolAvailable: false,
            connectionInfo: 'http/1.1'
        };
    },
    csi: function() {
        return {
            onloadT: Date.now(),
            startE: Date.now() - 500,
            pageT: 500
        };
    },
    app: {
        isInstalled: false,
        InstallState: {
            DISABLED: 'disabled',
            INSTALLED: 'installed',
            NOT_INSTALLED: 'not_installed'
        },
        RunningState: {
            CANNOT_RUN: 'cannot_run',
            READY_TO_RUN: 'ready_to_run',
            RUNNING: 'running'
        }
    }
};

// Éviter la détection via outerWidth/outerHeight
Object.defineProperty(window, 'outerWidth', {
    get: () => window.innerWidth + 8,
    configurable: true
});
Object.defineProperty(window, 'outerHeight', {
    get: () => window.innerHeight + 100,
    configurable: true
});

console.log('[Stealth] Anti-detection measures applied');
"""


def get_random_user_agent() -> str:
    """Retourne un User-Agent aléatoire réaliste."""
    return random.choice(USER_AGENTS)


def get_random_viewport() -> Dict[str, int]:
    """Retourne une résolution d'écran aléatoire réaliste."""
    return random.choice(VIEWPORTS)


def get_stealth_args() -> List[str]:
    """
    Retourne les arguments Chromium pour le mode stealth.

    Ces arguments désactivent certaines fonctionnalités qui
    trahissent l'automatisation.
    """
    return [
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
        "--disable-background-timer-throttling",
        "--disable-backgrounding-occluded-windows",
        "--disable-renderer-backgrounding",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-popup-blocking",
        # Ces flags améliorent les performances
        "--disable-extensions",
        "--disable-dev-shm-usage",
        "--disable-gpu",  # Peut être retiré si GPU disponible
    ]


def apply_stealth(context: BrowserContext) -> None:
    """
    Applique les techniques anti-bot au contexte Playwright.

    Injecte des scripts JavaScript qui masquent les signatures
    typiques de l'automatisation (webdriver, plugins, etc.).

    Args:
        context: Contexte navigateur Playwright.

    Example:
        >>> context = browser.new_context()
        >>> apply_stealth(context)
        >>> page = context.new_page()
    """
    try:
        # Injecter le script stealth dans toutes les frames
        context.add_init_script(STEALTH_SCRIPT)
        logger.info(" Scripts anti-détection injectés")
    except Exception as e:
        logger.warning(f" Échec injection stealth: {e}")


def get_context_options() -> Dict[str, Any]:
    """
    Retourne les options de contexte pour un profil réaliste.

    Ces options configurent le contexte Playwright pour
    imiter un utilisateur réel.

    Returns:
        Dictionnaire d'options pour browser.new_context().
    """
    viewport = get_random_viewport()
    user_agent = get_random_user_agent()

    options: Dict[str, Any] = {
        "viewport": viewport,
        "user_agent": user_agent,
        "locale": "fr-FR",
        "timezone_id": "Europe/Paris",
        "geolocation": {"latitude": 48.8566, "longitude": 2.3522},  # Paris
        "permissions": ["geolocation"],
        "color_scheme": "light",
        "device_scale_factor": 1,
        # Simuler un écran réel
        "screen": {
            "width": viewport["width"],
            "height": viewport["height"],
        },
        # Accepter les cookies (comportement normal)
        "accept_downloads": True,
        # Ignorer les erreurs HTTPS (dev uniquement)
        "ignore_https_errors": False,
    }

    logger.debug(
        f"Context options: viewport={viewport['width']}x{viewport['height']}, "
        f"UA={user_agent[:50]}..."
    )

    return options
