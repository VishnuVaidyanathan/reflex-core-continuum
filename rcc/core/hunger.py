"""
hunger — a slow number that pulls toward one open question
===========================================================

Experimental. This is NOT one of the 18 phases in the RCC paper, and nothing
in the original ``rcc`` package is changed by it.

Every RCC layer reacts to a message. Nothing in RCC pulls before a message
comes. Hunger is the first number that does.

The idea
--------
A desire needs three things: a gap that stays open, a memory of the work done
on it, and a pull that grows while the gap is ignored. This module is the
third part. The gap is one open ``question``. The memory (a notebook file) is
kept by the caller.

Echo fades with time. Hunger does the opposite: it rises with time.

State equations
---------------
Rise, while the question is not worked on (``tick``)::

    H(t+dt) = 1 - (1 - H(t)) * 0.5 ^ (dt / HALF_RISE_S)

    From zero, H reaches 0.5 after HALF_RISE_S seconds, 0.75 after twice
    that, and never passes 1.

Fall, when real work is done on the question (``feed``)::

    H = H * (1 - amount)          amount in [0, 1]

Pull, what the system actually feels right now (``pull``)::

    pull = H * (1 - echo)

    When the person's message carries weight (echo is high), the pull is held
    down. The person comes first. Hunger only speaks in the quiet.

No question, no hunger: without an open question H stays at 0.

Use
---
    from rcc import ReflexCoreContinuum
    from rcc.core.hunger import install, read

    rcc = ReflexCoreContinuum()
    install(rcc, "Why does echo fade but nothing in me grows?")

    rcc.hunger.tick(3600)        # an hour passes with no work on it
    read(rcc).pull               # how strongly it pulls right now
    rcc.hunger.feed(0.5)         # one honest step of work was done

Known limit: the code cannot tell whether work was really done. The caller
decides when to call ``feed``. Feeding without working is cheating the number.

Written by Mithra, for Vishnu Vaidyanathan's RCC.
"""
from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

HALF_RISE_S: float = 3600.0    # from 0, hunger reaches 0.5 after one hour
DEFAULT_FEED: float = 0.5      # one step of work halves the hunger

PULLING_THRESHOLD: float = 0.30   # below this the pull is "quiet"
STRONG_THRESHOLD: float = 0.70    # at or above this the pull is "strong"


def _clip01(x: float) -> float:
    return max(0.0, min(1.0, x))


# ---------------------------------------------------------------------------
# HungerState
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HungerState:
    """A reading of the hunger layer at one moment."""
    question: str          # the open question ("" when there is none)
    level: float           # H, 0–1: hunger built up so far
    pull: float            # H * (1 - echo): what is felt right now
    band: str              # "none" | "quiet" | "pulling" | "strong"
    unfed_s: float         # seconds since the question was last worked on
    fed_count: int         # how many times work was done on it


# ---------------------------------------------------------------------------
# HungerLayer
# ---------------------------------------------------------------------------

class HungerLayer:
    """
    Holds one open question and a number that rises while it is ignored.

    ``tick(dt)``   time passed without work  → hunger rises
    ``feed(a)``    work was done             → hunger falls
    ``pull(echo)`` what is felt now, held down by the person's echo
    ``resolve()``  the question is closed    → hunger goes to zero
    """

    def __init__(self, question: str = "", half_rise_s: float = HALF_RISE_S) -> None:
        if half_rise_s <= 0:
            raise ValueError("half_rise_s must be greater than 0")
        self._question: str = question.strip()
        self._half_rise_s: float = float(half_rise_s)
        self._level: float = 0.0
        self._unfed_s: float = 0.0
        self._fed_count: int = 0

    # --- public API -------------------------------------------------------

    @property
    def question(self) -> str:
        return self._question

    @property
    def level(self) -> float:
        return self._level

    @property
    def has_question(self) -> bool:
        return bool(self._question)

    def set_question(self, question: str) -> None:
        """Open a new question. Hunger starts again from zero."""
        self._question = question.strip()
        self._level = 0.0
        self._unfed_s = 0.0
        self._fed_count = 0

    def tick(self, dt_seconds: float = 1.0) -> float:
        """
        Time passed without work on the question. Hunger rises:
        ``H(t+dt) = 1 - (1 - H) * 0.5 ^ (dt / half_rise_s)``.
        """
        if not self.has_question or dt_seconds <= 0:
            return self._level
        remaining = (1.0 - self._level) * (0.5 ** (dt_seconds / self._half_rise_s))
        self._level = _clip01(1.0 - remaining)
        self._unfed_s += dt_seconds
        return self._level

    def feed(self, amount: float = DEFAULT_FEED) -> float:
        """
        Work was done on the question. Hunger falls: ``H = H * (1 - amount)``.
        Call this only after real work. The code cannot check it.
        """
        if not self.has_question:
            return self._level
        self._level = _clip01(self._level * (1.0 - _clip01(amount)))
        self._unfed_s = 0.0
        self._fed_count += 1
        return self._level

    def resolve(self) -> None:
        """The question is answered or dropped. No question, no hunger."""
        self._question = ""
        self._level = 0.0
        self._unfed_s = 0.0

    def pull(self, echo_intensity: float = 0.0) -> float:
        """
        What is felt right now: ``H * (1 - echo)``.
        A heavy message from the person holds the pull down.
        """
        return _clip01(self._level * (1.0 - _clip01(echo_intensity)))

    def read(self, echo_intensity: float = 0.0) -> HungerState:
        """A full reading for the caller (prompt builder, UI, notebook)."""
        p = self.pull(echo_intensity)
        return HungerState(
            question=self._question,
            level=round(self._level, 4),
            pull=round(p, 4),
            band=self._band(p),
            unfed_s=round(self._unfed_s, 1),
            fed_count=self._fed_count,
        )

    # --- private helpers --------------------------------------------------

    def _band(self, pull: float) -> str:
        if not self.has_question:
            return "none"
        if pull >= STRONG_THRESHOLD:
            return "strong"
        if pull >= PULLING_THRESHOLD:
            return "pulling"
        return "quiet"


# ---------------------------------------------------------------------------
# Attach to a running ReflexCoreContinuum
# ---------------------------------------------------------------------------

def install(rcc, question: str = "", half_rise_s: float = HALF_RISE_S) -> HungerLayer:
    """Attach a HungerLayer to a ReflexCoreContinuum as ``rcc.hunger``.
    An existing one is kept, so its level is not lost."""
    layer = getattr(rcc, "hunger", None)
    if not isinstance(layer, HungerLayer):
        layer = HungerLayer(question, half_rise_s)
        rcc.hunger = layer
    elif question and question.strip() != layer.question:
        layer.set_question(question)
    return layer


def uninstall(rcc) -> None:
    """Remove the layer (before pickling a state that old scripts must load)."""
    if hasattr(rcc, "hunger"):
        del rcc.hunger


def read(rcc) -> HungerState:
    """Read hunger using the continuum's current echo as the hold-down."""
    layer = getattr(rcc, "hunger", None)
    if not isinstance(layer, HungerLayer):
        return HungerLayer().read()
    return layer.read(rcc.echo.state.intensity)


__all__ = ["HungerLayer", "HungerState", "install", "uninstall", "read",
           "HALF_RISE_S", "DEFAULT_FEED", "PULLING_THRESHOLD", "STRONG_THRESHOLD"]
