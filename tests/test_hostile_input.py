import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from opportunity_radar import parsers
from opportunity_radar.models import SourceSpec
from opportunity_radar.parsers import SourceError, parse_bytes, parse_source, plain_text

ITEM = "<item><title>{}</title><link>{}</link><description>{}</description></item>"
def rss(*items): return ("<rss version='2.0'><channel>" + "".join(items) + "</channel></rss>").encode()


class BadInputTests(unittest.TestCase):
    def fails(self, data, fmt="rss"):
        self.assertEqual(parse_bytes(data, fmt), [])
        with self.assertRaises(SourceError) as caught: parse_bytes(data, fmt, strict=True)
        return str(caught.exception)

    def test_entity_bomb_is_refused(self):
        levels = "".join(f'<!ENTITY e{n} "{("&e%d;" % (n-1)) * 10}">' for n in range(1, 10))
        bomb = f'<!DOCTYPE rss [<!ENTITY e0 "x">{levels}]><rss><channel><item><title>&e9;</title><link>https://example.org/</link></item></channel></rss>'
        started = time.monotonic()
        for data in (bomb.encode(), bomb.encode("utf-16")): self.assertIn("entity", self.fails(data))
        self.assertLess(time.monotonic() - started, 5)

    def test_external_entity_is_refused(self):
        self.assertIn("entity", self.fails(b'<!DOCTYPE rss [<!ENTITY x SYSTEM "file:///etc/hosts">]><rss><channel><item><title>&x;</title><link>https://example.org/</link></item></channel></rss>'))

    def test_malformed_payloads(self):
        self.fails(b"<rss><broken>"); self.fails(b""); self.fails(b"<html><body>Not found</body></html>")
        self.fails(b"{", "json"); self.fails(b'{"message": "gone"}', "json"); self.fails(b"[" * 200000, "json"); self.fails(b"<rss/>", "csv")

    def test_empty_feed_is_not_an_error(self): self.assertEqual(parse_bytes(b"<rss><channel/></rss>", "rss", strict=True), [])

    def test_oversized_source_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "big.xml"; path.write_bytes(rss()); old = parsers.MAX_BYTES
            try:
                parsers.MAX_BYTES = 10
                with self.assertRaisesRegex(SourceError, "larger than"): parse_source(SourceSpec("s", "S", path.as_uri(), "rss"))
            finally: parsers.MAX_BYTES = old

    def test_other_schemes_are_refused(self):
        for url in ("ftp://example.org/x", "data:text/xml,<rss/>", "example.org/feed"):
            with self.assertRaises(SourceError): parse_source(SourceSpec("s", "S", url))

    def test_one_bad_link_does_not_lose_the_feed(self):
        rows = parse_bytes(rss(ITEM.format("Bad port", "https://example.org:port/", ""), ITEM.format("Script", "javascript:alert(1)", ""), ITEM.format("Good", "https://example.org/ok", "")), "rss", strict=True)
        self.assertEqual([x.title for x in rows], ["Good"])

    def test_hostile_markup_is_linear(self):
        started = time.monotonic()
        for text in ("<!--", "<a ", "<a href='", "<", "</", "<script>", "<a href=x>"):
            parse_bytes((text * 100000).encode(), "html", base="https://example.org/", strict=True); plain_text(text * 100000)
        self.assertLess(time.monotonic() - started, 20)

    def test_markup_and_control_characters_are_removed(self):
        self.assertEqual(plain_text("<p>Fund&nbsp;A &amp; B</p><script>x()</script>\x1b[31m<b>now</b> if a < b"), "Fund A & B [31mnow if a < b")


class LinkTests(unittest.TestCase):
    base = "https://example.org/calls/index.html"
    def test_relative_rss_atom_and_json_links(self):
        atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A</title><link rel="self" href="/self"/><link href="b.html"/></entry></feed>'
        for data, fmt, want in ((rss(ITEM.format("A", "/a", "")), "rss", "https://example.org/a"), (atom, "atom", "https://example.org/calls/b.html"), (b'[{"title":"A","url":"c"}]', "json", "https://example.org/calls/c")):
            self.assertEqual(parse_bytes(data, fmt, base=self.base)[0].url, want)

    def test_direct_calls_without_a_base_keep_relative_links(self):
        self.assertEqual(parsers.parse_rss(rss(ITEM.format("A", "/x", "")))[0].url, "/x")
        self.assertEqual(parsers.parse_json_feed(b'[{"title":"A","url":"x"}]')[0].url, "x")
        self.assertEqual(parsers.parse_rss(rss(ITEM.format("A", "javascript:x()", ""))), [])

    def test_relative_html_links(self):
        page = b'<a href="page.html">One</a><a HREF=two>Two</a><a href="../x?a=1&amp;b=2"><b>Three</b></a><a href="#top">Top</a><a href="mailto:a@example.org">Mail</a><a href="javascript:x()">JS</a><!-- <a href="/no">No</a> -->'
        self.assertEqual([(x.title, x.url) for x in parse_bytes(page, "html", base=self.base)],
                         [("One", "https://example.org/calls/page.html"), ("Two", "https://example.org/calls/two"), ("Three", "https://example.org/x?a=1&b=2")])

    def test_conference_and_api_json(self):
        row = parse_bytes(b'[{"name":"Conf","url":"https://example.org/c","startDate":"2027-05-01","city":"Paris","country":"France","cfpEndDate":"2027-01-15"}]', "json")[0]
        self.assertEqual((row.deadline, row.summary), ("2027-01-15", "Event: 2027-05-01; Paris, France"))
        row = parse_bytes(b'{"results":[{"id":7,"title":"Contest"}]}', "json", url_template="https://example.org/c/{id}/")[0]
        self.assertEqual(row.url, "https://example.org/c/7/")


if __name__ == "__main__": unittest.main()
