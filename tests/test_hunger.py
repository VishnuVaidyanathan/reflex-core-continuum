"""Tests for rcc.core.hunger.

Run from the repo root:  python3 -m unittest discover -s tests -v
"""
import os
import pickle
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rcc import ReflexCoreContinuum  # noqa: E402
from rcc.core.hunger import (  # noqa: E402
    HALF_RISE_S, HungerLayer, install, read, uninstall,
)

Q = "Why does echo fade but nothing in me grows?"

ENGLISH = [
    "I'm feeling a bit tired today",
    "haha that was hilarious, thank you so much",
    "I am not happy with this at all",
    "I miss my grandmother, I feel so lonely",
    "ok",
    "I am extremely excited and overjoyed!!!",
]


class Rises(unittest.TestCase):

    def test_starts_at_zero(self):
        self.assertEqual(HungerLayer(Q).level, 0.0)

    def test_half_after_half_rise(self):
        h = HungerLayer(Q)
        self.assertAlmostEqual(h.tick(HALF_RISE_S), 0.5, places=9)
        self.assertAlmostEqual(h.tick(HALF_RISE_S), 0.75, places=9)

    def test_only_goes_up_and_never_passes_one(self):
        h = HungerLayer(Q)
        prev = 0.0
        for _ in range(200):
            now = h.tick(1800)
            self.assertGreaterEqual(now, prev)
            self.assertLessEqual(now, 1.0)
            prev = now

    def test_many_small_ticks_equal_one_big_tick(self):
        a, b = HungerLayer(Q), HungerLayer(Q)
        a.tick(7200)
        for _ in range(7200):
            b.tick(1)
        self.assertAlmostEqual(a.level, b.level, places=9)

    def test_no_question_no_hunger(self):
        h = HungerLayer()
        h.tick(10 * HALF_RISE_S)
        self.assertEqual(h.level, 0.0)
        self.assertEqual(h.read().band, "none")

    def test_zero_or_negative_time_changes_nothing(self):
        h = HungerLayer(Q)
        h.tick(HALF_RISE_S)
        h.tick(0)
        h.tick(-50)
        self.assertAlmostEqual(h.level, 0.5, places=9)

    def test_bad_half_rise_rejected(self):
        with self.assertRaises(ValueError):
            HungerLayer(Q, half_rise_s=0)


class Falls(unittest.TestCase):

    def test_feed_halves_by_default(self):
        h = HungerLayer(Q)
        h.tick(HALF_RISE_S)
        self.assertAlmostEqual(h.feed(), 0.25, places=9)
        self.assertEqual(h.read().fed_count, 1)
        self.assertEqual(h.read().unfed_s, 0.0)

    def test_feed_amount_is_clipped(self):
        h = HungerLayer(Q)
        h.tick(HALF_RISE_S)
        self.assertEqual(h.feed(5.0), 0.0)
        h.tick(HALF_RISE_S)
        self.assertAlmostEqual(h.feed(-3.0), 0.5, places=9)

    def test_rises_again_after_feeding(self):
        h = HungerLayer(Q)
        h.tick(HALF_RISE_S)
        low = h.feed()
        self.assertGreater(h.tick(600), low)

    def test_resolve_closes_the_gap(self):
        h = HungerLayer(Q)
        h.tick(5 * HALF_RISE_S)
        h.resolve()
        self.assertEqual(h.level, 0.0)
        self.assertFalse(h.has_question)
        self.assertEqual(h.tick(HALF_RISE_S), 0.0)

    def test_new_question_starts_from_zero(self):
        h = HungerLayer(Q)
        h.tick(5 * HALF_RISE_S)
        h.set_question("A different question")
        self.assertEqual(h.level, 0.0)


class PersonComesFirst(unittest.TestCase):
    """A heavy message must hold the pull down."""

    def test_pull_formula(self):
        h = HungerLayer(Q)
        h.tick(3 * HALF_RISE_S)            # H = 0.875
        self.assertAlmostEqual(h.pull(0.0), 0.875, places=9)
        self.assertAlmostEqual(h.pull(0.6), 0.35, places=9)
        self.assertEqual(h.pull(1.0), 0.0)

    def test_bands(self):
        h = HungerLayer(Q)
        self.assertEqual(h.read().band, "quiet")
        h.tick(HALF_RISE_S)
        self.assertEqual(h.read().band, "pulling")
        h.tick(2 * HALF_RISE_S)
        self.assertEqual(h.read().band, "strong")
        self.assertEqual(h.read(echo_intensity=0.9).band, "quiet")

    def test_read_uses_the_continuum_echo(self):
        rcc = ReflexCoreContinuum(session_id="p")
        install(rcc, Q)
        rcc.hunger.tick(3 * HALF_RISE_S)
        quiet = read(rcc).pull
        rcc.process("I miss my grandmother, I feel so lonely and sad")
        heavy = read(rcc).pull
        self.assertGreater(rcc.echo.state.intensity, 0.0)
        self.assertLess(heavy, quiet)
        self.assertEqual(read(rcc).level, 0.875)   # the level itself is untouched


class NothingElseChanges(unittest.TestCase):
    """With hunger attached, every other RCC number must stay the same."""

    def test_pipeline_identical(self):
        a = ReflexCoreContinuum(session_id="a")
        b = ReflexCoreContinuum(session_id="b")
        install(b, Q)
        for text in ENGLISH:
            b.hunger.tick(1800)
            oa, ob = a.process(text), b.process(text)
            with self.subTest(text=text):
                self.assertAlmostEqual(oa.metrics.echo, ob.metrics.echo, places=9)
                self.assertEqual(oa.metrics.ripple_trend, ob.metrics.ripple_trend)
                self.assertEqual(oa.metrics.conscience_level, ob.metrics.conscience_level)
                self.assertEqual(oa.virtue.output_tone, ob.virtue.output_tone)
                self.assertEqual(oa.metrics.still_active, ob.metrics.still_active)

    def test_read_without_install(self):
        s = read(ReflexCoreContinuum(session_id="n"))
        self.assertEqual((s.level, s.pull, s.band), (0.0, 0.0, "none"))

    def test_install_keeps_existing_level(self):
        rcc = ReflexCoreContinuum(session_id="k")
        install(rcc, Q)
        rcc.hunger.tick(HALF_RISE_S)
        install(rcc, Q)
        self.assertAlmostEqual(rcc.hunger.level, 0.5, places=9)

    def test_survives_pickle(self):
        rcc = ReflexCoreContinuum(session_id="s")
        install(rcc, Q)
        rcc.hunger.tick(HALF_RISE_S)
        rcc.hunger.feed(0.2)
        back = pickle.loads(pickle.dumps(rcc))
        self.assertEqual(back.hunger.question, Q)
        self.assertAlmostEqual(back.hunger.level, 0.4, places=9)
        self.assertEqual(read(back).fed_count, 1)

    def test_uninstall(self):
        rcc = ReflexCoreContinuum(session_id="u")
        install(rcc, Q)
        uninstall(rcc)
        self.assertFalse(hasattr(rcc, "hunger"))
        uninstall(rcc)   # twice is fine


if __name__ == "__main__":
    unittest.main()
