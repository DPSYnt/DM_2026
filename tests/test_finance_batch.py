"""Regression tests for batch abstentions and supported native thinking mode."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from finance_agent.agent import ModelClient, ROOT, main


class BatchTests(unittest.TestCase):
    def test_generation_limit_is_explicit_abstention(self):
        fake_response = {'choices': [{'message': {'role': 'assistant', 'content': 'TRUNCATED'},
                                     'finish_reason': 'length'}],
                         'usage': {'prompt_tokens': 10, 'completion_tokens': 20, 'total_tokens': 30}}
        (ROOT / 'tmp').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as temporary:
            with patch('sys.argv', ['agent', 'run', '--split', 'train', '--limit', '1', '--output', temporary]), \
                 patch('finance_agent.agent.ModelClient') as model:
                model.return_value.complete.return_value = fake_response
                main()
            run = next((Path(temporary) / 'improved/train').iterdir())
            prediction = json.loads((run / 'predictions.json').read_text('utf-8'))[0]
            self.assertIn('system-recorded abstention', prediction['answer'])
            self.assertNotIn('TRUNCATED', prediction['answer'])
            summary = json.loads((run / 'summary.json').read_text('utf-8'))
            self.assertEqual((summary['questions'], summary['model_answers'], summary['abstentions']), (1, 0, 1))
            self.assertEqual(summary['usage']['total_tokens'], 30)
            log = json.loads((run / 'logs' / (prediction['question_id'] + '.json')).read_text('utf-8'))
            self.assertEqual(log['answer_origin'], 'system_abstention')

    def test_endpoint_failure_stops_batch(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as temporary:
            with patch('sys.argv', ['agent', 'run', '--split', 'train', '--limit', '1', '--output', temporary]), \
                 patch('finance_agent.agent.ModelClient') as model:
                model.return_value.complete.side_effect = RuntimeError('Model endpoint unavailable after three attempts')
                with self.assertRaisesRegex(RuntimeError, 'endpoint unavailable'):
                    main()
            run = next((Path(temporary) / 'improved/train').iterdir())
            self.assertTrue((run / 'failure.json').exists())
            self.assertFalse((run / 'predictions.json').exists())

    def test_native_thinking_is_enabled_and_not_saved(self):
        def respond(request, timeout):
            payload = json.loads(request.data)
            self.assertTrue(payload['think'])
            self.assertEqual(payload['options']['num_predict'], 8192)
            self.assertNotIn('/no_think', payload['messages'][0]['content'])
            return io.BytesIO(json.dumps({'message': {'role': 'assistant', 'content': '4',
                'thinking': 'PRIVATE_TEST_MARKER'}, 'done_reason': 'stop',
                'prompt_eval_count': 2, 'eval_count': 3}).encode())
        with patch('urllib.request.urlopen', side_effect=respond):
            result = ModelClient('http://127.0.0.1:11434', '', 'qwen3:4b',
                provider='ollama', think=True, num_predict=8192).complete(
                    [{'role': 'user', 'content': '2+2'}], [])
        self.assertNotIn('PRIVATE_TEST_MARKER', json.dumps(result))
        self.assertEqual(result['choices'][0]['message']['content'], '4')


if __name__ == '__main__':
    unittest.main()
