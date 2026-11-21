"""Run the untouched supplied evaluator through a local JSON-mode Ollama bridge.

Evaluation is a separate process and is never called by the answering agent.
The bridge changes transport/JSON encoding only, not judge prompts or answers.
"""
import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.request
from finance_agent.agent import ROOT,PACKAGE,dump,visible_content


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--split',choices=['train','test'],default='train')
    parser.add_argument('--predictions',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--limit',type=int,default=0)
    args=parser.parse_args()
    config=json.loads((PACKAGE/'local_model.json').read_text('utf-8'));calls=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            if self.path!='/v1/chat/completions':self.send_error(404);return
            started=time.perf_counter()
            try:
                incoming=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                payload=dict(model=config['model'],messages=incoming['messages'],stream=False,think=False,
                    format='json',keep_alive='15m',options=dict(temperature=0,seed=2026,
                        num_ctx=config['num_ctx'],num_predict=2048))
                request=urllib.request.Request(config['base_url']+'/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
                with urllib.request.urlopen(request,timeout=55) as response:native=json.load(response)
                content=visible_content(native['message'].get('content',''))
                # Fail explicitly if generation is truncated or does not follow the judge schema.
                parsed=json.loads(content)
                if native.get('done_reason')=='length':raise ValueError('Judge output truncated')
                if parsed.get('context_quality') not in ['CORRECT_INFO','INCORRECT_INFO','INSUFFICIENT_INFO']:raise ValueError('Judge returned invalid context_quality')
                calls.append(dict(status='completed',elapsed_seconds=time.perf_counter()-started,
                    prompt_tokens=native.get('prompt_eval_count'),completion_tokens=native.get('eval_count'),judgment=parsed))
                envelope=dict(choices=[dict(message=dict(role='assistant',content=content),finish_reason='stop')])
                body=json.dumps(envelope).encode();self.send_response(200)
                self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            except Exception as exc:
                calls.append(dict(status='failed',error=str(exc),elapsed_seconds=time.perf_counter()-started))
                self.send_error(502,'Local JSON judge failed')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    command=[sys.executable,'-X','utf8',str(ROOT/'FinanceQA/FinanceQA/evaluation_only/evaluate.py'),
        '--split',args.split,'--predictions',str(args.predictions),'--output',str(args.output),
        '--judge-url',f'http://127.0.0.1:{server.server_port}/v1/chat/completions','--model',config['model']]
    if args.limit:command+=['--limit',str(args.limit)]
    try:completed=subprocess.run(command,check=False)
    finally:server.shutdown();server.server_close();thread.join(timeout=5)
    dump(args.output.with_suffix('.transport.json'),dict(model=config['model'],think=False,format='json',
        original_evaluator_modified=False,prompts_modified=False,adapter='loopback-only temporary server; stopped after evaluation',calls=calls))
    if completed.returncode:raise SystemExit(completed.returncode)


if __name__=='__main__':main()
