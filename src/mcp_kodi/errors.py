"""Error types used across the server."""


class KodiError(RuntimeError):
    """Error reported by Kodi or while connecting to Kodi."""


class UserError(Exception):
    """Expected error (e.g. 'nothing is playing') with a message meant for the model."""
