"""Centralized logging for exceptions handled by the application."""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.configs.paths import resolve_data_dir


LOG_PATH = resolve_data_dir() / "logs" / "error_log.txt"
LOGGER_NAME = "hupomnemata"
MAX_LOG_BYTES = 1_000_000
LOG_BACKUP_COUNT = 3
_FORMATTER = logging.Formatter("%(asctime)s %(levelname)s %(message)s")


def _create_file_handler(log_path: Path) -> logging.Handler:
    """Cria o handler rotativo, criando o diretório de dados se necessário."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_path,
        maxBytes=MAX_LOG_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(_FORMATTER)
    return handler


def _create_stderr_handler() -> logging.Handler:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(_FORMATTER)
    return handler


def configure_flet_logging() -> None:
    """Persiste erros não tratados de eventos do Flet em ``logs/flet.log``."""
    logger = logging.getLogger("flet")
    logger.setLevel(logging.INFO)
    log_path = (LOG_PATH.parent / "flet.log").resolve()
    if any(
        isinstance(handler, logging.FileHandler)
        and Path(handler.baseFilename).resolve() == log_path
        for handler in logger.handlers
    ):
        return
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    )
    logger.addHandler(handler)


def log_exception(context: str, error: Exception) -> None:
    """Write a handled exception and its traceback to the central log.

    O log mora no diretório de dados do usuário. Se esse diretório não for
    gravável (instalação empacotada/read-only), cai para ``stderr`` em vez de
    derrubar o fluxo que já está tratando um erro.
    """
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.ERROR)
    logger.propagate = False

    log_path = Path(LOG_PATH).resolve()
    has_file_handler = any(
        isinstance(handler, RotatingFileHandler)
        and Path(handler.baseFilename).resolve() == log_path
        for handler in logger.handlers
    )
    if not has_file_handler:
        try:
            logger.addHandler(_create_file_handler(log_path))
        except OSError:
            has_stderr_handler = any(
                getattr(handler, "_hupomnemata_stderr", False)
                for handler in logger.handlers
            )
            if not has_stderr_handler:
                fallback = _create_stderr_handler()
                fallback._hupomnemata_stderr = True
                logger.addHandler(fallback)

    logger.error(
        "%s: %s",
        context,
        error,
        exc_info=(type(error), error, error.__traceback__),
    )
    for handler in logger.handlers:
        handler.flush()
