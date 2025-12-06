"""
Parser de CV pour Career Wingman.

Extrait le texte brut des fichiers PDF et DOCX.
Ce texte sera ensuite structuré par GPT-4o.
"""

from pathlib import Path
from typing import Optional

from src.utils.logging_config import get_logger

logger = get_logger("profiler.parser")


def extract_text_from_pdf(file_path: Path) -> str:
    """
    Extrait le texte d'un fichier PDF.

    Args:
        file_path: Chemin vers le fichier PDF.

    Returns:
        Texte brut extrait du PDF.

    Raises:
        FileNotFoundError: Si le fichier n'existe pas.
        ValueError: Si le PDF ne contient pas de texte extractible.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier PDF introuvable: {file_path}")

    logger.info(f" Extraction du PDF: {file_path.name}")

    try:
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        text_parts: list[str] = []

        for i, page in enumerate(reader.pages):
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
                logger.debug(f"  Page {i + 1}: {len(page_text)} caractères")

        full_text = "\n".join(text_parts)

        if not full_text.strip():
            raise ValueError(
                f"Le PDF {file_path.name} ne contient pas de texte extractible. "
                "Il s'agit peut-être d'un scan (image)."
            )

        logger.info(f" PDF extrait: {len(full_text)} caractères")
        return full_text

    except ImportError:
        logger.error(" pypdf non installé. Exécutez: pip install pypdf")
        raise
    except Exception as e:
        logger.error(f" Erreur extraction PDF: {e}")
        raise


def extract_text_from_docx(file_path: Path) -> str:
    """
    Extrait le texte d'un fichier DOCX.

    Args:
        file_path: Chemin vers le fichier DOCX.

    Returns:
        Texte brut extrait du DOCX.

    Raises:
        FileNotFoundError: Si le fichier n'existe pas.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"Fichier DOCX introuvable: {file_path}")

    logger.info(f" Extraction du DOCX: {file_path.name}")

    try:
        from docx import Document

        doc = Document(str(file_path))
        text_parts: list[str] = []

        # Extraire les paragraphes
        for para in doc.paragraphs:
            if para.text.strip():
                text_parts.append(para.text)

        # Extraire les tableaux (souvent utilisés dans les CVs)
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    text_parts.append(row_text)

        full_text = "\n".join(text_parts)

        if not full_text.strip():
            logger.warning(f" Le DOCX {file_path.name} semble vide")

        logger.info(f" DOCX extrait: {len(full_text)} caractères")
        return full_text

    except ImportError:
        logger.error(" python-docx non installé. Exécutez: pip install python-docx")
        raise
    except Exception as e:
        logger.error(f" Erreur extraction DOCX: {e}")
        raise


def extract_text(file_path: Path | str) -> str:
    """
    Extrait le texte d'un CV (détection automatique du format).

    Supporte les formats:
    - PDF (.pdf)
    - Word (.docx)

    Args:
        file_path: Chemin vers le fichier CV.

    Returns:
        Texte brut extrait du CV.

    Raises:
        ValueError: Si le format n'est pas supporté.
        FileNotFoundError: Si le fichier n'existe pas.

    Example:
        >>> text = extract_text("mon_cv.pdf")
        >>> print(text[:100])
    """
    path = Path(file_path) if isinstance(file_path, str) else file_path

    if not path.exists():
        raise FileNotFoundError(f"Fichier introuvable: {path}")

    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return extract_text_from_pdf(path)
    elif suffix in (".docx", ".doc"):
        if suffix == ".doc":
            logger.warning(
                " Format .doc ancien détecté. Conversion en .docx recommandée."
            )
        return extract_text_from_docx(path)
    else:
        raise ValueError(
            f"Format de fichier non supporté: {suffix}. "
            "Formats acceptés: .pdf, .docx"
        )


def get_cv_metadata(file_path: Path | str) -> dict:
    """
    Récupère les métadonnées basiques d'un CV.

    Args:
        file_path: Chemin vers le fichier CV.

    Returns:
        Dictionnaire avec les métadonnées.
    """
    path = Path(file_path) if isinstance(file_path, str) else file_path

    return {
        "filename": path.name,
        "format": path.suffix.lower(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "path": str(path.absolute()),
    }
