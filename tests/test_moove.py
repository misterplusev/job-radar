import unittest
from types import SimpleNamespace
from unittest.mock import patch
from jobradar.providers.teamtailor import TeamtailorProvider


class MooveTests(unittest.TestCase):
    def test_must_agree_by_requisition(self):
        item = b"<item><title>AV Support | Phoenix</title><link>https://careers.moove.io/jobs/82-av</link></item>"
        rss = SimpleNamespace(content=b"<rss><channel>" + item + b"</channel></rss>")
        for id in ["82","83"]:
            xml = ("<urlset><url><loc>https://careers.moove.io/jobs/"+id+"-av</loc></url></urlset>").encode()
            with patch("jobradar.providers.teamtailor.http_get",side_effect=[rss,SimpleNamespace(content=xml)]):
                if id=="83":
                    with self.assertRaises(ValueError):
                        TeamtailorProvider("moove").fetch("test")
                else:
                    self.assertEqual(TeamtailorProvider("moove").fetch("test")[0].location,"Phoenix")

    def test_multiple_named_locations(self):
        link = "https://careers.moove.io/jobs/82-av"
        item = f"""<rss xmlns:t="https://teamtailor.com/locations"><item><title>AV</title><link>{link}</link>
            <t:locations><t:location><t:city>Phoenix</t:city><t:country>US</t:country></t:location>
            <t:location><t:name>Las Vegas</t:name></t:location></t:locations></item></rss>"""
        inputs = [SimpleNamespace(content=body.encode()) for body in (item, f"<urlset><loc>{link}</loc></urlset>")]
        with patch("jobradar.providers.teamtailor.http_get", side_effect=inputs):
            self.assertEqual(TeamtailorProvider("moove").fetch("test")[0].location, "Phoenix, US / Las Vegas")
