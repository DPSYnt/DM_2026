"""Unit/integration checks with an explicitly simulated model, never experiment answers."""
import json
import unittest
from unittest.mock import patch
from pathlib import Path
from finance_agent.agent import (ROOT,FinanceTools,ModelClient,arithmetic,solve,visible_content)


class SimulatedModel:
    """Tests loop mechanics and error recovery only. Not an actual language model."""
    def __init__(self):self.step=0
    def complete(self,messages,tools):
        self.step+=1
        if self.step==1:
            message={'role':'assistant','content':None,'tool_calls':[{'id':'call_1','type':'function',
                'function':{'name':'calculate','arguments':'{"expression":"1/0"}'}}]}
        elif self.step==2:
            assert 'ZeroDivisionError' in messages[-1]['content']
            message={'role':'assistant','content':None,'tool_calls':[{'id':'call_2','type':'function',
                'function':{'name':'calculate','arguments':'{"expression":"120/100"}'}}]}
        else:message={'role':'assistant','content':'SIMULATED UNIT TEST: ratio = 1.2'}
        return {'choices':[{'message':message}],'usage':{'prompt_tokens':1,'completion_tokens':1}}


class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifacts=ROOT/'output/financeqa/artifacts'
        cls.workspace=ROOT/'FinanceQA/FinanceQA/agent_workspace'
    def setUp(self):self.tools=FinanceTools(self.workspace,self.artifacts,'1640147')
    def tearDown(self):self.tools.close()
    def test_arithmetic_rejects_code(self):
        for expr in ['__import__("os")','2**1000000','open("x")','[1][0]']:
            with self.assertRaises(ValueError):arithmetic(expr)
    def test_sql_is_read_only(self):
        for sql in ['DELETE FROM companies WHERE cik=:cik','SELECT * FROM companies','PRAGMA table_info(companies)']:
            with self.assertRaises(ValueError):self.tools.sql_query(sql)
    def test_company_scope_in_chunk_reader(self):
        other=self.tools.index.execute('SELECT id FROM chunks WHERE cik<>? LIMIT 1',('1640147',)).fetchone()[0]
        with self.assertRaises(ValueError):self.tools.read_chunk(other)
    def test_report_source_is_a_filename(self):
        with self.assertRaisesRegex(ValueError,'actual filename'):
            self.tools.search_reports('revenue',source='annual')
        self.assertTrue(self.tools.search_reports('revenue',source='snow-20250131.htm'))
    def test_actual_tool_execution_and_recovery(self):
        answer,log=solve({'question_id':'UNIT-TEST','company_cik':'1640147','question':'Simulated mechanics test'},
                         self.tools,SimulatedModel(),'improved')
        self.assertIn('SIMULATED',answer)
        self.assertEqual(log['tool_calls'],2)
        self.assertFalse(log['events'][0]['ok'])
        self.assertEqual(log['events'][1]['result']['value'],1.2)
    def test_native_ollama_message_conversion(self):
        import io
        captured={}
        def request(url,timeout):
            captured['endpoint']=url.full_url
            captured['payload']=json.loads(url.data)
            self.assertNotIn('Authorization',url.headers)
            return io.BytesIO(json.dumps({'message':{'role':'assistant','content':'',
                'tool_calls':[{'function':{'name':'calculate','arguments':{'expression':'2+2'}}}]},
                'prompt_eval_count':12,'eval_count':4,'done_reason':'stop'}).encode())
        messages=[{'role':'assistant','content':None,'tool_calls':[{'id':'first','type':'function',
            'function':{'name':'calculate','arguments':'{"expression":"1+1"}'}}]},
            {'role':'tool','tool_call_id':'first','name':'calculate','content':'{"value":2}'}]
        with patch('urllib.request.urlopen',side_effect=request):
            result=ModelClient('http://127.0.0.1:11434','unused-key','test-model',provider='ollama').complete(messages,[])
        self.assertEqual(captured['endpoint'],'http://127.0.0.1:11434/api/chat')
        payload=captured['payload']
        self.assertFalse(payload['think'])
        self.assertEqual(payload['options']['num_ctx'],16384)
        self.assertEqual(payload['messages'][0]['tool_calls'][0]['function']['arguments'],{'expression':'1+1'})
        self.assertEqual(payload['messages'][1]['tool_name'],'calculate')
        self.assertEqual(result['usage']['total_tokens'],16)
        self.assertEqual(json.loads(result['choices'][0]['message']['tool_calls'][0]['function']['arguments']),{'expression':'2+2'})
    def test_reasoning_content_is_not_delivered(self):
        self.assertEqual(visible_content('private text</think>\n20'),'20')
        self.assertEqual(visible_content('<think>unfinished'),'')
        self.assertEqual(visible_content('Final answer.'),'Final answer.')


if __name__=='__main__':unittest.main()
