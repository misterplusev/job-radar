import unittest
from unittest.mock import Mock
from providers import betr, betrivers, fanatics, fliff, novig, penn, sleeper

class MalformedProviderTests(unittest.TestCase):
    def _run(self, module, cls_name, payload, json_attr=None):
        resp = Mock()
        if json_attr is None:
            resp.json.return_value = payload
        elif json_attr == 'lever':
            resp.json.return_value = payload
        else:
            resp.json.return_value = payload
        resp.raise_for_status.return_value = None
        client = Mock(); client.get.return_value = resp
        old = module.session
        module.session = lambda: client
        try:
            return getattr(module, cls_name)().scrape()
        finally:
            module.session = old

    def test_lever_style_providers_reject_missing_fields(self):
        for mod, cls, company in ((betr,'BetrProvider','Betr'),(fliff,'FliffProvider','Fliff')):
            good=[{'text':'Engineer','hostedUrl':'https://example.invalid/1','categories':{'location':'Remote'},'descriptionPlain':'d'}]
            jobs=self._run(mod, cls, good)
            self.assertEqual(len(jobs),1); self.assertEqual(jobs[0].company, company)
            with self.assertRaises(ValueError):
                self._run(mod, cls, [{'hostedUrl':'https://example.invalid/1'}])
            with self.assertRaises(ValueError):
                self._run(mod, cls, [{'text':'Engineer'}])

    def test_greenhouse_style_providers_reject_missing_fields(self):
        for mod, cls, company in ((betrivers,'BetRiversProvider','BetRivers (Rush Street Interactive)'),(fanatics,'FanaticsProvider','Fanatics Betting & Gaming'),(penn,'PENNProvider','PENN Interactive (ESPN BET / theScore)')):
            good=[{'title':'Engineer','absolute_url':'https://example.invalid/1','content':'<p>d</p>'}]
            jobs=self._run(mod, cls, {'jobs':good})
            self.assertEqual(len(jobs),1); self.assertEqual(jobs[0].company, company)
            with self.assertRaises(ValueError):
                self._run(mod, cls, {'jobs':[{'absolute_url':'https://example.invalid/1'}]})
            with self.assertRaises(ValueError):
                self._run(mod, cls, {'jobs':[{'title':'Engineer'}]})

    def test_ashby_style_providers_reject_missing_identity_and_build_from_id(self):
        for mod, cls in ((novig,'NovigProvider'),(sleeper,'SleeperProvider')):
            good=[{'title':'Engineer','id':'abc','location':'Remote','descriptionPlain':'d'}]
            jobs=self._run(mod, cls, {'jobs':good})
            self.assertEqual(len(jobs),1); self.assertTrue(jobs[0].url.endswith('/abc'))
            hidden=self._run(mod, cls, {'jobs':[{'title':'Engineer','isListed':False}]})
            self.assertEqual(hidden,[])
            with self.assertRaises(ValueError):
                self._run(mod, cls, {'jobs':[{'id':'abc'}]})
            with self.assertRaises(ValueError):
                self._run(mod, cls, {'jobs':[{'title':'Engineer'}]})
