"""Headless Streamlit smoke/integration test with a synthetic workbook."""
import unittest
from streamlit.testing.v1 import AppTest
from test_core import fixture
from modules.data_loader import load_xlsx
from modules.design import assignment_table

class UI(unittest.TestCase):
    def test_landing_and_results(self):
        at=AppTest.from_file('../app.py',default_timeout=60).run()
        self.assertEqual(len(at.exception),0)
        d,m=load_xlsx(fixture()); a=assignment_table(d); a['group']=a.treatment; a['batch']=a.recording
        at.session_state['df']=d; at.session_state['defs']=m; at.session_state['assign']=a
        at.session_state['fingerprints']={'synthetic':'test'}; at.session_state['revision']=1; at.session_state['saved_settings']={'end':4,'bin_min':1,'schedule':'0, 2, Light\n2, 4, Dark','batch_mode':True}
        at.run()
        self.assertEqual(len(at.exception),0)
        next(b for b in at.button if b.label=='Run analysis').click().run(timeout=60)
        self.assertEqual(len(at.exception),0)
        self.assertFalse(list(at.error),str(list(at.error)))
        self.assertIn('output',at.session_state)
        self.assertEqual(at.session_state['output']['complete'],12)
        self.assertTrue(at.session_state['output']['pdf'].startswith(b'%PDF'))
