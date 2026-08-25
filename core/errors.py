"""Eccezioni applicative chiare e gestibili dalla UI."""


class AppError(Exception):
    """Errore base dell'applicazione."""


class ValidationError(AppError):
    """Errore nei dati inseriti dall'utente."""


class NotFoundError(AppError):
    """Errore sollevato quando un record richiesto non esiste."""

