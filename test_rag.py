import time
import unittest
import wave
import numpy as np
from correction import Correction
from tuning import settings
from speech import phrases, load, recognize
from pathlib import Path


class Identity:
    def translate(self, text):
        return text


class Tests(unittest.TestCase):
    def setUp(self):
        self.c = Correction("balanced")
        self.addCleanup(self.c.close)

    def test_examples(self):
        for source, target in [
            ("Unsere Gemeinde feiert heute Gottesdienst.", "Unsere Gemeinde feiert heute Gottesdienst."),
            ("Die Gemeinde repariert die Straße.", "Die Gemeinde repariert die Straße."),
            ("Jesus betet im Garten Gasse Mane.", "Jesus betet im Garten Gethsemane."),
            ("Wir gehen durch die Gasse Mane.", "Wir gehen durch die Gasse Mane."),
            ("Wir segnen euch im Nahmen des Herrn.", "Wir segnen euch im Namen des Herrn."),
            ("Wir feiern das Abend Mahl und brechen das Brot.", "Wir feiern das Abendmahl und brechen das Brot."),
            ("Vierter Mose sechs vierundzwanzig bis sechsundzwanzig", "4. Mose 6,24–26"),
            ("Erster Korinther dreizehn dreizehn", "1. Korinther 13,13"),
            ("Johannes drei sechzehn", "Johannes 3,16")
        ]:
            with self.subTest(source=source):
                self.assertEqual(self.c.apply(source,Identity())[0],target)
        self.assertEqual(self.c.apply("Johannes drei sechzehn",Identity())[1],"John 3:16")

    def test_spoken_phrases(self):
        for text in ("Im Land des Hirn.", "Im Normandis hier.", "Im Normen des Hirn."):
            self.assertEqual(self.c.apply(text,Identity()),
                             ("Im Namen des Herrn.", "In the name of the Lord."))
        for spelling in ("behütte","behüte","behüthe"):
            self.assertEqual(self.c.apply(f"Der Herr segne und {spelling} euch.",Identity()),
                             ("Der Herr segne und behüte euch.", "May the Lord bless you and keep you."))
        for text in ("Im Land des Herrn.", "Im Namen des Volkes.", "und zwar drei.",
                     "Der Herr segne und behüte dich.", "Der Herr segne und behüte euch nicht."):
            self.assertEqual(self.c.apply(text,Identity())[0],text)

    def test_reference(self):
        from unittest.mock import patch
        with patch("builtins.print") as warning:
            self.assertEqual(self.c.apply("1. Corinthians 16, 23 bis 24",Identity()),
                             ("1. Korinther 16,23–24","1 Corinthians 16:23–24"))
            warning.assert_not_called()
            self.assertEqual(self.c.apply("1. Corinthians 16, 24 bis 25",Identity()),
                             ("1. Korinther 16,24–25","1 Corinthians 16:24–25"))
            warning.assert_called_once()

    def test_search(self):
        hits = self.c.search.context("Der Herr ist mein Hirte mir wird nichts mangeln","",3)
        self.assertEqual(hits[0][0],19)
        self.assertLessEqual(len(hits),3)
        self.assertEqual(self.c.search.english(19,"shepherd want")[0],"Psalms")
        samples=[]
        for _ in range(31):
            start=time.perf_counter()
            self.c.apply("Wir lesen im ersten Korintherbrief.",Identity())
            samples.append(1000*(time.perf_counter()-start))
        print("Median / P95 (ms)",np.percentile(samples,[50,95]))

    @unittest.skipUnless(Path("models/test.wav").exists(), "Test-WAV fehlt")
    def test_audio(self):
        with wave.open("models/test.wav") as f:
            blocks=[b.ljust(3200,bytes(1)) for b in iter(lambda:f.readframes(1600),b"")]+[bytes(3200)]*12
        chunks = list(phrases(blocks,settings(clip_seconds=2.4)))
        self.assertGreater(len(chunks),1)
        self.assertTrue(chunks[1][1])
        np.testing.assert_array_equal(chunks[0][0][-6400:],chunks[1][0][:6400])
        self.assertLessEqual(max(len(a) for a,_ in chunks),38400)


if __name__ == "__main__":
    unittest.main()
