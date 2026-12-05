"""Tests for rcc.core.tamil_reflex.

Run from the repo root:  python3 -m unittest discover -s tests -v
"""
import os
import pickle
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rcc import ReflexCoreContinuum  # noqa: E402
from rcc.core.reflex import ImpulseDetector  # noqa: E402
from rcc.core.tamil_reflex import (  # noqa: E402
    TamilAwareImpulseDetector, install, uninstall,
)
from rcc.types import EmotionClass  # noqa: E402

ENGLISH = [
    "I'm feeling a bit tired today",
    "haha that was hilarious, thank you so much",
    "I am not happy with this at all",
    "I'm really frustrated and angry, ugh",
    "I miss my grandmother, I feel so lonely",
    "Tell me why the sky is blue, I'm curious",
    "Just breathe. Calm and quiet.",
    "The vadai fell down",
    "ok",
    "Can't you do it",
    "You can do anything with the tools you have, read and learn",
    "I am extremely excited and overjoyed!!!",
]


def detect(detector, text):
    sig = detector.detect(text, turn=1, timestamp=1.0)
    v = sig.emotional_vector
    return (round(v.valence, 9), round(v.arousal, 9), round(v.intensity, 9),
            v.emotion_class, round(v.confidence, 9), sig.tone_markers,
            round(sig.pace_indicator, 9))


class EnglishUnchanged(unittest.TestCase):
    """A pure-English message must give exactly what the original gives."""

    def test_detector_identical_on_english(self):
        plain, tamil = ImpulseDetector(), TamilAwareImpulseDetector()
        for text in ENGLISH:   # same order, so the running length average matches
            with self.subTest(text=text):
                self.assertEqual(detect(plain, text), detect(tamil, text))

    def test_full_pipeline_identical_on_english(self):
        a = ReflexCoreContinuum(session_id="a")
        b = ReflexCoreContinuum(session_id="b")
        install(b)
        for text in ENGLISH:
            oa, ob = a.process(text), b.process(text)
            with self.subTest(text=text):
                self.assertAlmostEqual(oa.metrics.echo, ob.metrics.echo, places=9)
                self.assertEqual(oa.metrics.ripple_trend, ob.metrics.ripple_trend)
                self.assertEqual(oa.metrics.conscience_level, ob.metrics.conscience_level)
                self.assertEqual(oa.virtue.output_tone, ob.virtue.output_tone)
                self.assertAlmostEqual(a.echo.state.valence, b.echo.state.valence, places=9)


class HearsTamil(unittest.TestCase):

    def setUp(self):
        self.d = TamilAwareImpulseDetector()

    def vec(self, text):
        return self.d.detect(text, turn=1, timestamp=1.0).emotional_vector

    def test_original_hears_nothing(self):
        v = ImpulseDetector().detect("ரொம்ப சோகமா இருக்கேன்").emotional_vector
        self.assertEqual(v.emotion_class, EmotionClass.NEUTRAL)

    def test_tamil_sad(self):
        v = self.vec("ரொம்ப சோகமா இருக்கேன்")
        self.assertEqual(v.emotion_class, EmotionClass.SAD)
        self.assertLess(v.valence, 0)

    def test_tamil_happy(self):
        v = self.vec("இன்னைக்கு ரொம்ப சந்தோஷமா இருக்கு")
        self.assertEqual(v.emotion_class, EmotionClass.HAPPY)
        self.assertGreater(v.valence, 0)

    def test_tanglish(self):
        self.assertEqual(self.vec("romba kashtama iruku").emotion_class, EmotionClass.SAD)
        self.assertEqual(self.vec("semma jolly da").emotion_class, EmotionClass.HAPPY)
        self.assertEqual(self.vec("enaku kobama iruku").emotion_class, EmotionClass.FRUSTRATED)
        self.assertEqual(self.vec("romba nandri").emotion_class, EmotionClass.GRATEFUL)
        self.assertEqual(self.vec("thookama iruku, sorvaa iruken").emotion_class, EmotionClass.TIRED)

    def test_more_tamil_classes(self):
        self.assertEqual(self.vec("எனக்கு கோபமா வருது").emotion_class, EmotionClass.FRUSTRATED)
        self.assertEqual(self.vec("ரொம்ப சோர்வா இருக்கு").emotion_class, EmotionClass.TIRED)
        self.assertEqual(self.vec("மனசுக்கு நிம்மதியா இருக்கு").emotion_class, EmotionClass.CALM)
        self.assertEqual(self.vec("ரொம்ப நன்றி").emotion_class, EmotionClass.GRATEFUL)
        self.assertEqual(self.vec("செம்ம காமெடி, சிரிச்சு சிரிச்சு").emotion_class, EmotionClass.FUNNY)

    def test_word_not_cut_in_pieces(self):
        # அழகு (beauty) must not be read as அழு (cry)
        self.assertNotEqual(self.vec("அழகு").emotion_class, EmotionClass.SAD)

    def test_negation_after_word(self):
        plain = self.vec("சந்தோஷமா இருக்கு").valence
        neg = self.vec("சந்தோஷமா இல்ல").valence
        self.assertGreater(plain, 0)
        self.assertLess(neg, plain)

    def test_tanglish_negation(self):
        self.assertLess(self.vec("santhoshama illa").valence,
                        self.vec("santhoshama iruku").valence)

    def test_modifier_raises_intensity(self):
        soft = self.vec("சோகமா இருக்கேன்").intensity
        strong = self.vec("ரொம்ப சோகமா இருக்கேன்").intensity
        self.assertGreater(strong, soft)

    def test_short_tanglish_needs_whole_word(self):
        # "enna" is curious, but "ennala" (because of me) is not
        self.assertEqual(self.vec("ennala").emotion_class, EmotionClass.NEUTRAL)

    def test_mixed_english_and_tamil(self):
        v = self.vec("I am so tired, romba sorvaa iruku")
        self.assertEqual(v.emotion_class, EmotionClass.TIRED)


class StateFiles(unittest.TestCase):

    def test_uninstall_pickles_as_plain(self):
        r = ReflexCoreContinuum(session_id="p")
        install(r)
        r.process("ரொம்ப சோகமா இருக்கேன்")
        avg = r.reflex.impulse_detector._avg_len
        uninstall(r)
        self.assertIs(type(r.reflex.impulse_detector), ImpulseDetector)
        self.assertEqual(r.reflex.impulse_detector._avg_len, avg)
        r2 = pickle.loads(pickle.dumps(r))
        self.assertIs(type(r2.reflex.impulse_detector), ImpulseDetector)


if __name__ == "__main__":
    unittest.main()
