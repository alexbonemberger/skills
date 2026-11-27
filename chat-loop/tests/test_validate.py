import copy, json, sys, unittest, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'runtime'))
from validate import validate, parse_flow, parse_txt, Invalid

class ContractTests(unittest.TestCase):
    def setUp(self): self.flow=json.loads((ROOT/'examples/flow.json').read_text())
    def check(self): return parse_flow(json.dumps(self.flow))
    def reject(self):
        with self.assertRaises(Invalid): self.check()
    def test_examples(self):
        self.assertEqual(validate(ROOT/'examples/linear.txt')['prompts'],2)
        self.assertEqual(validate(ROOT/'examples/flow.json')['steps'],3)
    def test_crlf(self): self.assertEqual(parse_txt('a\r\n---PROMPT---\r\nb')['prompts'],2)
    def test_empty_prompt(self):
        with self.assertRaises(Invalid): parse_txt('a\n---PROMPT---\n ')
    def test_unknown_chat(self): self.flow['steps'][0]['chat']='rogue'; self.reject()
    def test_duplicate_id(self): self.flow['steps'][1]['id']='01'; self.reject()
    def test_duplicate_chat(self): self.flow['chats'][1]['id']='arquiteto'; self.reject()
    def test_unknown_route(self): self.flow['steps'][0]['next']='99'; self.reject()
    def test_recovery_route(self): self.assertEqual(self.check()['steps'],3)
    def test_missing_attempt_limit(self): del self.flow['steps'][0]['maxAttempts']; self.reject()
    def test_bool_as_int(self): self.flow['settings']['maxTotalMessages']=True; self.reject()
    def test_disabled_expansion(self): self.flow['settings']['allowDynamicSteps']=False; self.reject()
    def test_arbitrary_registration_policy(self): self.flow['settings']['registerExistingDuringExecution']=True; self.reject()
    def test_existing(self):
        self.flow['chats'][0]['initialization']={'mode':'existing','conversationUrl':'https://chatgpt.com/c/example'}; self.assertEqual(self.check()['logicalChats'],2)
    def test_duplicate_conversation(self):
        i={'mode':'existing','conversationUrl':'https://chatgpt.com/c/example'}
        for c in self.flow['chats']: c['initialization']=i
        self.reject()
    def test_foreign_origin(self): self.flow['chats'][0]['initialization']={'mode':'existing','conversationUrl':'https://chatgpt.com.evil/c/example'}; self.reject()
    def test_duplicate_json_key(self):
        with self.assertRaises(Invalid): parse_flow('{"version":"1.0","version":"2.0"}')
    def test_unreachable(self): self.flow['steps'][1]['on']['BUILD_ERROR']='END'; self.reject()
    def test_no_end(self): self.flow['steps'][1]['on']['PASS']='01'; self.reject()
    def test_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'x.txt'; p.write_bytes(b'\xff')
            with self.assertRaises(UnicodeDecodeError): validate(p)
if __name__=='__main__': unittest.main()
