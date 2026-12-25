import unittest
from unittest.mock import Mock, patch
from jobradar.providers.pinpoint import PinpointProvider

URL = 'https://impulsespace.pinpointhq.com/en/postings/9fc85d8f-ac39-4d27-80b4-ee848b15966e'
HTML = f'<h2>1 Open positions</h2><a href="{URL}"><span>Program Manager</span><span>Redondo Beach</span></a>'


class ImpulseSpace(unittest.TestCase):
    def test_native_site_owns_inventory(self):
        with patch('jobradar.providers.pinpoint.http_get', side_effect=[Mock(content=HTML.encode()), OSError()]):
            row, = PinpointProvider('impulsespace').fetch('test')
        self.assertEqual((row.company, row.url, row.title), ('Impulse Space',URL,'Program Manager'))

    def test_fail_closed(self):
        for body in [HTML.replace('1 Open','2 Open'), HTML+HTML, HTML.replace('impulsespace.','other.')]:
            with patch('jobradar.providers.pinpoint.http_get', return_value=Mock(content=body.encode())):
                with self.assertRaises(ValueError):
                    PinpointProvider('impulsespace').fetch('test')
