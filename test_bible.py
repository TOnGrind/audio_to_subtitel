import threading
import unittest
from urllib.request import Request, urlopen
import json
import bible
from live import Display, ThreadingHTTPServer


class Verses(unittest.TestCase):
    def test_misheard_books_and_followups(self):
        reader = bible.Bible()
        self.addCleanup(reader.db.close)
        self.assertIsNone(reader.lookup("8 bis 16."))
        for raw, expected in [
            ("1.Mose Kapitel 12", "Genesis 12"),
            ("8 bis 16.", "Genesis 12:8–16"),
            ("Erste Mussel 12, 8 bis 16.", "Genesis 12:8–16"),
            ("Erste muss seit 12, 8 bis 9.", "Genesis 12:8–9"),
            ("Zweites Buch Mose Kapitel zwölf", "Exodus 12"),
            ("acht bis sechzehn", "Exodus 12:8–16"),
            ("Johanes 3,16", "John 3:16"),
            ("Erster Korinter 13,13", "1 Corinthians 13:13"),
        ]:
            with self.subTest(raw=raw):
                result = reader.lookup(raw)
                self.assertEqual(result["ref"],expected)
                self.assertTrue(result["standalone"])
        self.assertFalse(reader.lookup("Wir lesen heute Johannes 3,16.")["standalone"])
        self.assertIsNone(reader.lookup("Wir arbeiten von 8 bis 16 Uhr."))
        self.assertIsNone(reader.lookup("8 bis 16."))
        self.assertIsNone(reader.lookup("Er muss seit 12 Uhr warten."))
        self.assertIsNone(reader.lookup("Johanes 90,100"))
        reader.lookup("1. Mose 12")
        reader.follow_until = 0
        self.assertIsNone(reader.lookup("8 bis 16."))
        self.assertIn("error",reader.lookup("1. Mose 12,8 bis 99"))

    def test_retrieval(self):
        reader = bible.Bible()
        self.addCleanup(reader.db.close)
        self.addCleanup(reader.index.db.close)
        self.assertEqual(len(reader.de_names),66)
        for book,name in reader.de_names.items():
            self.assertEqual(reader.parse(name+" 1,1"),(book+" 1","1",None))
        for text,ref in [
            ("Erste Tesalonicha 3, 5","1 Thessalonians 3:5"),
            ("Erster Samuhel 3,10","1 Samuel 3:10"),
            ("Denn so sehr hat Gott die Welt geliebt","John 3:16"),
            ("Der Herr ist mein Hirte mir wird nichts mangeln","Psalms 23:1"),
            ("Ich bin der Weg und die Wahrheit und das Leben","John 14:6"),
        ]:
            self.assertEqual(reader.lookup(text,listen=True)["ref"],ref)
        for text in ["Wir gehen heute gemeinsam in die Kirche",
                     "Unser Vater der du bist im Himmel geheiligt werde dein Name",
                     "Ich bin nicht der Weg und die Wahrheit und das Leben"]:
            self.assertIsNone(reader.lookup(text,listen=True,review=True))
        self.assertIsNone(reader.lookup("Denn so sehr hat",listen=True))
        self.assertEqual(reader.lookup("Gott die Welt geliebt",listen=True)["ref"],"John 3:16")

    def test_service(self):
        with bible.Service() as service, ThreadingHTTPServer(("127.0.0.1",0),Display) as server:
            server.bible = service
            threading.Thread(target=server.serve_forever,daemon=True).start()
            origin = f"http://127.0.0.1:{server.server_port}"
            def lookup(text):
                data = json.dumps(text).encode()
                req = Request(origin+"/verse",data,headers={"Origin":origin,"Content-Type":"application/json"})
                with urlopen(req,timeout=45) as result:
                    self.assertEqual(result.status,204)
                return json.load(urlopen(origin+"/verse"))
            try:
                self.assertIn("For God so loved",lookup("Wir lesen Johannes drei sechzehn.")["rows"][0])
                group = lookup("Johannes 3,16–18")
                self.assertEqual(group["deChapter"],"Johannes 3")
                self.assertEqual(len(group["german"]),3)
                self.assertEqual(len(group["rows"]),3)
                self.assertIn("Denn so sehr hat Gott",group["german"][0])
                self.assertIn("For God so loved",group["rows"][0])
                self.assertEqual(len(lookup("Psalm 23")["german"]),6)
                self.assertTrue(lookup("Psalm 51")["different"])
                lookup("Johannes 3,16")
                self.assertIsNone(service.lookup("Guten Morgen und herzlich willkommen."))
                self.assertEqual(service.last["ref"],"John 3:16")
                self.assertEqual(lookup("Vers 17")["ref"],"John 3:17")
                self.assertEqual(lookup("Erster Korinther dreizehn dreizehn")["ref"],"1 Corinthians 13:13")
                self.assertEqual(len(lookup("4. Mose 6,24–26")["rows"]),3)
                self.assertIn("error",lookup("1. Korinther 16,24 bis 25"))
                self.assertTrue(lookup("1. Mose 1,1")["rows"][0].startswith("In the beginning"))
                self.assertIn("shepherd",lookup("Psalm 23,1")["rows"][0])
                self.assertIn("Bibelstelle",urlopen(origin).read().decode())
                started, release = threading.Event(), threading.Event()

                class SlowModel:
                    def choose(self,prompt):
                        started.set()
                        return release.wait(5)

                self.assertIsNone(service.lookup(
                    "Gott hat die Menschen so sehr geliebt dass er seinen Sohn gab",
                    listen=True,model=SlowModel()))
                self.assertTrue(started.wait(2))
                lookup("Johannes 14,6")
                release.set()
                import time
                for _ in range(100):
                    if not service.checking:
                        break
                    time.sleep(.01)
                self.assertFalse(service.checking)
                self.assertEqual(service.last["ref"],"John 14:6")
            finally:
                server.shutdown()


if __name__ == "__main__":
    unittest.main()
