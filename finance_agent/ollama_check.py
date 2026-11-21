"""Inspect local Ollama and verify real inference plus an executed calculator call."""
import json
import argparse
from pathlib import Path
import time
import urllib.request
from finance_agent.agent import ModelClient,PACKAGE,ROOT,TOOLS,arithmetic,dump


def get(path):
    with urllib.request.urlopen('http://127.0.0.1:11434'+path,timeout=10) as response:return json.load(response)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--wait',type=int,default=0,help='Wait up to this many seconds for an in-progress model download')
    args=parser.parse_args()
    config=json.loads((PACKAGE/'local_model.json').read_text('utf-8'))
    version=get('/api/version');tags=get('/api/tags')
    print('Ollama:',version['version'],'models:',[m['name'] for m in tags['models']],flush=True)
    deadline=time.monotonic()+args.wait
    while not any(m['name']==config['model'] for m in tags['models']) and time.monotonic()<deadline:
        time.sleep(min(15,max(0,deadline-time.monotonic())))
        tags=get('/api/tags')
    if not any(m['name']==config['model'] for m in tags['models']):raise RuntimeError('Configured model has not finished downloading')
    client=ModelClient(config['base_url'],'',config['model'],timeout=config['timeout_seconds'],provider='ollama',
        num_ctx=config['num_ctx'],num_predict=config['num_predict'])
    request=urllib.request.Request(config['base_url']+'/api/show',data=json.dumps({'model':config['model']}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=20) as response:details=json.load(response)
    messages=[{'role':'system','content':'For arithmetic, call the calculate tool. After its result, answer concisely with the number.'},
        {'role':'user','content':'Use calculate to evaluate (120 / 100 - 1) * 100. What is the percentage growth?'}]
    tool=[t for t in TOOLS if t['function']['name']=='calculate']
    start=time.perf_counter();responses=[];events=[]
    for i in range(4):
        response=client.complete(messages,tool);responses.append(response)
        message=response['choices'][0]['message'];messages.append(message)
        if not message.get('tool_calls'):
            answer=message.get('content','')
            assert events and any(e['ok'] for e in events),'No successful real tool call'
            assert answer.strip() and '20' in answer,answer
            report=dict(status='passed',model=config['model'],ollama_version=version['version'],
                model_digest=next(m['digest'] for m in tags['models'] if m['name']==config['model']),
                capabilities=details.get('capabilities'),details=details.get('details'),configuration=config,
                real_model_called=True,tool_events=events,final_answer=answer,responses=responses,
                elapsed_seconds=time.perf_counter()-start,running_models=get('/api/ps'))
            dump(ROOT/'output/financeqa/ollama/smoke_test.json',report)
            print(json.dumps({k:report[k] for k in ['status','model','ollama_version','capabilities','final_answer','elapsed_seconds']},ensure_ascii=False,indent=2))
            return
        for call in message['tool_calls']:
            args=json.loads(call['function']['arguments'])
            assert call['function']['name']=='calculate'
            value=arithmetic(args['expression']);assert abs(value-20)<1e-8
            result={'expression':args['expression'],'value':value}
            events.append(dict(tool='calculate',arguments=args,result=result,ok=True))
            messages.append(dict(role='tool',name='calculate',tool_call_id=call['id'],content=json.dumps(result)))
    raise RuntimeError('Smoke test did not finish within 4 rounds')


if __name__=='__main__':main()
