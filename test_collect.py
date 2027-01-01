import unittest, json, tempfile, os
from unittest.mock import patch
from pathlib import Path
import collect as c

html = """<a class="card_rate_link" href="rateplan_view.do?no=23"><p class="title">테스트</p><ul class="desc"><li>7GB</li></ul>
<div class="price"><p>18,700원</p>월 10원<p class="ref">8개월 차부터 5,900원</p></div></a>""".encode()


class Tests(unittest.TestCase):
    def test_price(self):
        p = c.parse("joy", html)[0]
        self.assertEqual(
            (p["id"], p["fee"], p["after"]), ("joy:23", 10, "8개월 차부터 5,900원")
        )
        with self.assertRaises(ValueError):
            c.parse("ins", b"<html></html>")

    def test_fallback(self):
        with tempfile.TemporaryDirectory() as d, patch.object(
            c, "sites", {k: c.sites[k] for k in ["joy", "ins"]}
        ):
            wd = os.getcwd()
            try:
                os.chdir(d)
                with patch.object(c, "download", return_value=html), patch.object(
                    c.time, "time", return_value=100
                ):
                    c.collect()

                def update(url):
                    if "joytel" in url:
                        raise TimeoutError()
                    return html.replace(b"10", b"990")

                with patch.object(c, "download", update):
                    c.collect()
                data = json.loads(Path("feed.json").read_text())
                self.assertEqual(data["sources"]["조이텔"]["time"], 100000)
                self.assertEqual([p["fee"] for p in data["plans"]], [10, 990])
                self.assertEqual(
                    [p["detail"] for p in data["history"]], ["10원 → 990원"]
                )
            finally:
                os.chdir(wd)
