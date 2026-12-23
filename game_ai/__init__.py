"""Portable AI for games, NPCs and chat bots. Standard library only.

Service is the single entry point; bridge (JSON lines) and web (loopback HTTP) are
transports over it. Brain, Dialogue and the guard are usable directly from Python.
"""

from . import act, checkers
from .checkers import Context, Verdict
from .engine import Brain, GamePort
from .guard import RuleSet, check, claims_en, claims_ko, make_guard
from .live import Live
from .model import ChatModel
from .pack import Pack, PackError
from .policy import Actor, Offer, Option, candidates, population, route
from .remember import memory_service
from .service import Service, ServiceError
from .speech import Cue, Dialogue, Persona, Reply, Turn

__all__ = [
    "Service",
    "ServiceError",
    "make_guard",
    "RuleSet",
    "check",
    "claims_ko",
    "claims_en",
    "Brain",
    "GamePort",
    "Actor",
    "Offer",
    "Option",
    "candidates",
    "route",
    "population",
    "Dialogue",
    "Persona",
    "Cue",
    "Turn",
    "Reply",
    "Context",
    "Verdict",
    "checkers",
    "act",
    "ChatModel",
    "Live",
    "memory_service",
    "Pack",
    "PackError",
]
