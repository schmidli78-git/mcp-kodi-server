"""Response model and enums shared by all tools."""

from enum import Enum

from pydantic import BaseModel


class GenericResponse(BaseModel):
    """Uniform tool response: success flag, human-readable message, optional data."""

    success: bool
    message: str
    data: dict | None = None


def ok(message: str, data: dict | None = None) -> GenericResponse:
    """Build a successful response."""
    return GenericResponse(success=True, message=message, data=data)


def fail(message: str, data: dict | None = None) -> GenericResponse:
    """Build a failed response."""
    return GenericResponse(success=False, message=message, data=data)


class InputCommand(str, Enum):
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    SELECT = "select"
    BACK = "back"
    HOME = "home"
    INFO = "info"
    CONTEXT_MENU = "contextmenu"
    PAGE_UP = "pageup"
    PAGE_DOWN = "pagedown"
    ASPECT_RATIO = "aspectratio"
    TOGGLE_FULLSCREEN = "togglefullscreen"


class PlaybackAction(str, Enum):
    PLAY_PAUSE = "play_pause"
    STOP = "stop"
    NEXT = "next"
    PREVIOUS = "previous"


class LibrarySection(str, Enum):
    MOVIES = "movies"
    TV_SHOWS = "tvshows"


class TvSection(str, Enum):
    EPG = "tvguide"
    RECORDINGS = "tvrecordings"
    CHANNELS = "tvchannels"
    RADIO = "radiochannels"
