"""
tamil_reflex — Tamil and Tanglish hearing for RCC's Reflex layer
================================================================

RCC's ImpulseDetector reads feeling from English keywords with regex ``\\b``
word boundaries. Two problems for Tamil:

1. It has no Tamil or Tanglish words, so "ரொம்ப சோகமா இருக்கேன்" scores zero.
2. Python's ``\\w`` does not count Tamil vowel signs (ா ி ு ் ...) as word
   characters, so ``\\b`` cuts Tamil words into pieces ("சோகமா" -> "ச", "கம").

This module adds a detector that keeps every English score exactly as the
original computes it, then adds scores from Tamil script and Tanglish words.

Tamil is agglutinative (சோகம், சோகமா, சோகமாக...), so Tamil words are matched
by stem at the start of a word. Tamil negation comes AFTER the word
("சந்தோஷமா இல்ல"), so negation is looked for in the next two words, and in
"-ல" endings like "முடியல".

Nothing in the original ``rcc`` package is changed. Use ``install(rcc)`` to
swap the detector into a running ReflexCoreContinuum, and ``uninstall(rcc)``
to put the original back (useful before pickling, so old scripts can still
load the state).

Written by Mithra, for Vishnu Vaidyanathan's RCC.
"""
from __future__ import annotations

import re

from rcc.core.reflex import ImpulseDetector, _NEGATION_PATTERNS
from rcc.types import EmotionClass

# A Tamil word: letters, vowel signs and virama of the Tamil block.
# A Tanglish/English word: ASCII letters and apostrophes.
_TOKEN = re.compile(r"[஀-௿]+|[a-z']+")
_TAMIL_CHAR = re.compile(r"[஀-௿]")

# ---------------------------------------------------------------------------
# Lexicon. Each entry is (stem, weight). Tamil stems match at the start of a
# Tamil word. Tanglish stems of 5+ letters match at the start of a word;
# shorter ones must match the whole word, so "enna" does not catch "ennala".
# ---------------------------------------------------------------------------
TAMIL_WORDS: dict[EmotionClass, list[tuple[str, float]]] = {
    EmotionClass.SAD: [
        ("சோக", 1.0), ("வருத்த", 1.0), ("கவலை", 1.0), ("கவல", 0.9),
        ("அழு", 1.1), ("அழுக", 1.1), ("துக்க", 1.2), ("தனிமை", 1.1),
        ("வேதனை", 1.2), ("ஏக்க", 0.9), ("கஷ்ட", 0.9), ("கஸ்ட", 0.9),
        ("மனசு சரியில்ல", 1.2), ("மிஸ்", 0.7), ("உடைஞ்சு", 1.0),
    ],
    EmotionClass.HAPPY: [
        ("சந்தோஷ", 1.0), ("சந்தோச", 1.0), ("மகிழ்", 1.0), ("ஆனந்த", 1.1),
        ("குஷி", 1.0), ("அருமை", 0.9), ("சூப்பர்", 0.8), ("செம்ம", 0.8),
        ("பிடிச்சிருக்கு", 0.9), ("பிடிக்கும்", 0.8),
    ],
    EmotionClass.TIRED: [
        ("சோர்வ", 1.0), ("சோர்ந்து", 1.0), ("களைப்", 1.0), ("களைச்சு", 1.0),
        ("அசதி", 1.0), ("தூக்கமா", 0.9), ("தூக்கம் வருது", 1.0),
        ("டயர்ட்", 1.0), ("முடியல", 0.6),
    ],
    EmotionClass.FRUSTRATED: [
        ("கோப", 1.1), ("எரிச்ச", 0.9), ("கடுப்", 1.0), ("ஆத்திர", 1.3),
        ("வெறுப்", 1.1), ("வெறுத்து", 1.1), ("டென்ஷன்", 0.9),
    ],
    EmotionClass.FUNNY: [
        ("சிரிப்", 1.0), ("சிரிச்", 1.0), ("சிரிக்க", 1.0), ("காமெடி", 1.0),
        ("ஜோக்", 1.0), ("கலாய்", 0.9), ("மொக்க", 0.6),
    ],
    EmotionClass.CALM: [
        ("அமைதி", 1.0), ("நிம்மதி", 1.1), ("சாந்த", 1.0), ("பொறுமை", 0.8),
    ],
    EmotionClass.CURIOUS: [
        ("ஏன்", 0.6), ("எப்படி", 0.5), ("என்ன", 0.5), ("ஆர்வ", 1.0),
        ("தெரிஞ்சுக்க", 0.9), ("தெரிந்துகொள்", 0.9), ("சொல்லு", 0.6),
    ],
    EmotionClass.GRATEFUL: [
        ("நன்றி", 1.1),
    ],
}

TANGLISH_WORDS: dict[EmotionClass, list[tuple[str, float]]] = {
    EmotionClass.SAD: [
        ("sogam", 1.0), ("sogama", 1.0), ("varutham", 1.0), ("kavalai", 1.0),
        ("kavala", 0.9), ("azhuga", 1.1), ("azhudhen", 1.1), ("azhuthen", 1.1),
        ("thukkam", 1.2), ("thanimai", 1.1), ("vedhanai", 1.2),
        ("kashtam", 0.9), ("kastam", 0.9), ("kashtama", 0.9),
    ],
    EmotionClass.HAPPY: [
        ("santhosham", 1.0), ("sandhosham", 1.0), ("santhoshama", 1.0),
        ("magizhchi", 1.0), ("anandham", 1.1), ("kushi", 1.0),
        ("jolly", 0.9), ("arumai", 0.9), ("semma", 0.8), ("super", 0.8),
    ],
    EmotionClass.TIRED: [
        ("sorvu", 1.0), ("sorva", 1.0), ("kalaippu", 1.0), ("kalaipa", 1.0),
        ("asathi", 1.0), ("thookama", 0.9), ("mudiyala", 0.6),
    ],
    EmotionClass.FRUSTRATED: [
        ("kobam", 1.1), ("kopam", 1.1), ("kobama", 1.1), ("erichal", 0.9),
        ("kaduppu", 1.0), ("kadupa", 1.0), ("aathiram", 1.3),
        ("veruppu", 1.1), ("tension", 0.9),
    ],
    EmotionClass.FUNNY: [
        ("sirippu", 1.0), ("sirichen", 1.0), ("siruchen", 1.0),
        ("sirikka", 1.0), ("comedy", 1.0), ("kalaai", 0.9), ("mokka", 0.6),
    ],
    EmotionClass.CALM: [
        ("amaidhi", 1.0), ("amaithi", 1.0), ("nimmadhi", 1.1),
        ("nimmathi", 1.1), ("saantham", 1.0), ("porumai", 0.8),
    ],
    EmotionClass.CURIOUS: [
        ("yen", 0.6), ("eppadi", 0.5), ("enna", 0.5), ("aarvam", 1.0),
        ("sollu", 0.6),
    ],
    EmotionClass.GRATEFUL: [
        ("nandri", 1.1), ("nanri", 1.1),
    ],
}

# Intensity words. The strongest one found wins, as in the original.
TAMIL_MODIFIERS: dict[str, float] = {
    "ரொம்பவே": 1.4, "ரொம்ப": 1.3, "மிகவும்": 1.3, "செம்ம": 1.3,
    "கொஞ்சம்": 0.7, "லேசா": 0.6,
    "rombave": 1.4, "romba": 1.3, "rombo": 1.3, "migavum": 1.3,
    "semma": 1.3, "konjam": 0.7, "lesa": 0.6,
}

# Negation words that come AFTER the feeling word in Tamil.
_TAMIL_NEGATION_STARTS = ("இல்ல", "கிடையாது", "illa", "ille", "kidaiyathu",
                          "kedayathu")
_NEGATION_LOOKAHEAD = 2   # words after the feeling word


def _tokens(text_lower: str) -> list[str]:
    return _TOKEN.findall(text_lower)


def _is_tamil(word: str) -> bool:
    return bool(_TAMIL_CHAR.match(word))


def _stem_hits(stem: str, tokens: list[str]) -> list[int]:
    """Return the index of every token that this stem matches."""
    words = stem.split()
    n = len(words)
    hits = []
    for i in range(len(tokens) - n + 1):
        window = tokens[i:i + n]
        ok = True
        for j, (w, t) in enumerate(zip(words, window)):
            last = j == n - 1
            if _is_tamil(w):
                good = t.startswith(w) if last else t == w
            elif len(w) >= 5 and last:
                good = t.startswith(w)
            else:
                good = t == w
            if not good:
                ok = False
                break
        if ok:
            hits.append(i + n - 1)
    return hits


def _negated_after(tokens: list[str], idx: int) -> bool:
    """Tamil negation: the next word(s) start with இல்ல/illa, or the word itself
    ends in the negative "-ல" form (முடியல, பிடிக்கல)."""
    for t in tokens[idx + 1: idx + 1 + _NEGATION_LOOKAHEAD]:
        if t.startswith(_TAMIL_NEGATION_STARTS):
            return True
    word = tokens[idx]
    # "-கல" / "-யல" endings are the spoken negative past ("I didn't ...").
    # முடியல itself is listed as a tired word, so don't flip it.
    if word.endswith(("கல", "யல")) and not word.startswith("முடிய"):
        return True
    return False


class TamilAwareImpulseDetector(ImpulseDetector):
    """ImpulseDetector that also hears Tamil script and Tanglish.

    English scoring is untouched: the parent's scores are computed first and
    Tamil/Tanglish scores are added on top, so a pure-English message gives
    exactly the same result as the original detector.
    """

    def detect(self, text, turn=0, timestamp=0.0):
        self._last_tamil_negated = False
        sig = super().detect(text, turn=turn, timestamp=timestamp)
        if self._last_tamil_negated and not sig.tone_markers.negated:
            # Rebuild with the negation flag, the same way the parent does.
            tokens = text.lower().split()
            scores = self._score_emotions(text.lower(), tokens)
            mult = self._extract_modifier(tokens)
            sig.emotional_vector = self._build_vector(scores, mult, True)
            sig.tone_markers = self._build_tone_markers(scores, True)
        return sig

    def _extract_modifier(self, tokens):
        mult = super()._extract_modifier(tokens)
        for t in _tokens(" ".join(tokens)):
            if t in TAMIL_MODIFIERS:
                m = TAMIL_MODIFIERS[t]
                # The original keeps the largest multiplier; a softener like
                # கொஞ்சம் only applies when nothing stronger is present.
                if m >= 1.0:
                    mult = max(mult, m)
                elif mult == 1.0:
                    mult = m
        return mult

    def _score_emotions(self, text_lower, tokens):
        scores = super()._score_emotions(text_lower, tokens)
        toks = _tokens(text_lower)
        for table in (TAMIL_WORDS, TANGLISH_WORDS):
            for emotion, entries in table.items():
                for stem, weight in entries:
                    for idx in _stem_hits(stem, toks):
                        neg = _negated_after(toks, idx)
                        if neg:
                            self._last_tamil_negated = True
                        scores[emotion] += weight * (-0.5 if neg else 1.0)
        return scores


def install(rcc) -> None:
    """Swap the Tamil-aware detector into a ReflexCoreContinuum, keeping its
    running message-length average."""
    old = rcc.reflex.impulse_detector
    new = TamilAwareImpulseDetector()
    new._avg_len = getattr(old, "_avg_len", new._avg_len)
    rcc.reflex.impulse_detector = new


def uninstall(rcc) -> None:
    """Put the original ImpulseDetector back (before pickling the state)."""
    old = rcc.reflex.impulse_detector
    plain = ImpulseDetector()
    plain._avg_len = getattr(old, "_avg_len", plain._avg_len)
    rcc.reflex.impulse_detector = plain


__all__ = ["TamilAwareImpulseDetector", "install", "uninstall",
           "TAMIL_WORDS", "TANGLISH_WORDS", "TAMIL_MODIFIERS"]
