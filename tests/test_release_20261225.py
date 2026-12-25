import os, json, unittest, tempfile
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from jobradar.workday_identity import canonical_path,validate_board
from jobradar.workday_cooldown import deadline,record,retry_at
from jobradar.workday_http import WorkdayHTTP,WorkdayDeferred
from tools.record_evidence import to_rows

class Verification(unittest.TestCase):
    def test_consumer_preload_parity(self):
        for v in ['/job/%2E%2E/x','/job/a%0ab','/job/a%252fb','/job/foo%3fbar','/job/a%5cb','/job/','/job/x//y','/job/./x','/job/%zz']:
            self.assertIsNone(canonical_path(v),v)
        jobs=[dict(title='A',externalPath='/job/a'),dict(title='B',externalPath='/job/%61')]
        self.assertFalse(validate_board(dict(total=2,jobs=jobs)))
        good=dict(total=1,jobs=jobs[:1])
        self.assertTrue(validate_board(good))
        self.assertFalse(validate_board(dict(good,skipped_malformed=1,new_unreadable=1)))
        self.assertFalse(validate_board(dict(good,unidentified=1)))
        self.assertFalse(validate_board(dict(good,next_cursor='partial')))
        for f in ('workday_snapshot.py','workday_identity.py','workday_cooldown.py'):
            self.assertEqual((Path('jobradar')/f).read_text(),(Path('sportsbook/scripts/lib')/f).read_text())

    def test_previous_refusal_does_not_resend(self):
        host='example.wd5.myworkdayjobs.com'
        self.assertEqual(deadline('123',100),223)
        self.assertEqual(deadline(None,100),3700)
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,JOBRADAR_RETRY_DIR=root):
            record(host,'7200','429')
            prev=retry_at(host)
            record(host,'20','429')
            self.assertEqual(prev,retry_at(host))
            self.assertEqual(retry_at('other.wd5.myworkdayjobs.com'),0)
            with self.assertRaises(WorkdayDeferred):
                WorkdayHTTP(lambda *a,**kw:self.fail('must not send'),source='foo').request(
                  'POST','https://'+host+'/wday/cxs/example/site/jobs',json={'offset':0})
    def test_zero_success_and_hold(self):
        rows=to_rows({'s':{'provider_complete':True,'collected':0,'verified':True,'closure_authority':True},
                      'r':{'provider_complete':True,'collected':7,'verified':False,'closure_authority':False}},
                     'teams','123.1')
        self.assertEqual(rows[0]['collection'],'empty')
        self.assertEqual(rows[1]['collection'],'success')
        self.assertFalse(rows[1]['closure_authority'])
