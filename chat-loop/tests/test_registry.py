import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"runtime"))
import tempfile, unittest, sqlite3
from contextlib import closing
from pathlib import Path
from registry import select, register
from validate import Invalid
URL='https://chatgpt.com/c/test-123'
def obs():return {'status':'OBSERVED','windowErrors':0,'rows':[{'url':URL,'hwnd':1,'pid':2,'tab':'3.4','addressUnfocused':True,'selectedCount':1}]}
class TestRegistry(unittest.TestCase):
    def test_exact(self):self.assertEqual(select(obs(),URL)['pid'],2)
    def test_wrong(self):self.assertRaises(Invalid,select,obs(),URL+'x')
    def test_duplicate(self):
        o=obs();o['rows']*=2;self.assertRaises(Invalid,select,o,URL)
    def test_incomplete(self):
        o=obs();o['windowErrors']=1;self.assertRaises(Invalid,select,o,URL)
    def test_focus(self):
        o=obs();o['rows'][0]['addressUnfocused']=False;self.assertRaises(Invalid,select,o,URL)
    def test_missing_tab(self):
        o=obs();o['rows'][0]['tab']='';self.assertRaises(Invalid,select,o,URL)
    def test_bad_origin(self):self.assertRaises(Invalid,select,obs(),'https://example.com/c/test')
    def test_register_and_seal(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'r.sqlite';r=register(p,'test',URL,obs());self.assertEqual(r['generation'],1)
            self.assertRaises(Invalid,register,p,'other',URL,obs())
            with closing(sqlite3.connect(p)) as c:self.assertEqual(c.execute('select count(*) from events').fetchone()[0],1)
    def test_failed_no_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'r.sqlite';self.assertRaises(Invalid,register,p,'test',URL+'x',obs());self.assertFalse(p.exists())
if __name__=='__main__':unittest.main()
