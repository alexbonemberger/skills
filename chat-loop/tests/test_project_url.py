import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"runtime"))
import unittest, tempfile, sqlite3, re
from pathlib import Path
from contextlib import closing
from validate import conversation, Invalid, CONVERSATION_URL
from registry import select, register
from test_registry import obs, URL
PROJECT='https://chatgpt.com/g/g-p-'+'a'*32+'-example-project/c/test-123'
class TestProjectURL(unittest.TestCase):
    def test_project(self): self.assertEqual(conversation(PROJECT),PROJECT)
    def test_no_slug(self): self.assertEqual(conversation(PROJECT.replace('-example-project','')),PROJECT.replace('-example-project',''))
    def test_regular(self): self.assertEqual(conversation(URL),URL)
    def test_no_implicit_alias(self):
        o=obs();o['rows'][0]['url']=PROJECT
        with self.assertRaises(Invalid): select(o,URL)
    def test_exact_project_registration(self):
        o=obs();o['rows'][0]['url']=PROJECT
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'r.sqlite';register(p,'test',PROJECT,o)
            with closing(sqlite3.connect(p)) as c:self.assertEqual(c.execute('select url from chats').fetchone()[0],PROJECT)
    def test_foreign_project(self):
        o=obs();o['rows'][0]['url']=PROJECT
        with self.assertRaises(Invalid):select(o,PROJECT.replace('a'*32,'b'*32))
    def test_malformed(self):
        for u in [PROJECT+'/',PROJECT+'?q=1',PROJECT+'#fragment',PROJECT+'\n',PROJECT.replace('chatgpt.com','chatgpt.com.evil'),PROJECT.replace('https:','http:'),PROJECT.replace('/g/g-p-','/g/g-'),PROJECT.replace('a'*32,'a'*31),PROJECT.replace('-example-project','-%2F'),PROJECT.replace('chatgpt.com','user@chatgpt.com'),PROJECT.replace('chatgpt.com','chatgpt.com:443')]:
            with self.subTest(u=u),self.assertRaises(Invalid):conversation(u)
    def test_uia_patterns_parity(self):
        source=(Path(__file__).resolve().parents[1]/'runtime'/'Observe-Edge.ps1').read_text(encoding='utf-8-sig')
        pattern=CONVERSATION_URL.pattern
        self.assertIn("-cmatch '^"+pattern.removeprefix('https://')+r"\z'",source)
        self.assertIn("-cnotmatch '^"+pattern+r"\z'",source)
if __name__=='__main__': unittest.main()
