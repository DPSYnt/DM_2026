"""Model-driven finance agent: prepare, freeze, run, or check local tools.

Uses a Chat Completions compatible HTTP endpoint, including local Ollama.
No credentials are saved. Reference/evaluation directories are never opened.
"""
from __future__ import annotations
import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
import math
import operator
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
PACKAGE=Path(__file__).resolve().parent
STOP=set('the a an and or of in on to for is are was were be how what which its company companies did does from with has have this that overall recent main primary'.split())


def dump(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ReportParser(HTMLParser):
    """Preserve paragraph/table row breaks; discard scripts, styles and XBRL headers."""
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','ix:header'):self.hidden+=1
        if not self.hidden and tag in ('p','div','tr','h1','h2','h3','br'):self.parts.append('\n')
        if not self.hidden and tag in ('td','th'):self.parts.append(' | ')
    def handle_endtag(self,tag):
        if tag in ('script','style','ix:header'):self.hidden=max(0,self.hidden-1)
        if not self.hidden and tag in ('p','div','tr','h1','h2','h3'):self.parts.append('\n')
    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)
    def text(self):
        lines=[re.sub(r'[ \t\r\f\v]+',' ',l).strip() for l in ''.join(self.parts).split('\n')]
        return '\n'.join(l for l in lines if l)


def prepare(workspace,artifacts):
    started=time.perf_counter();artifacts.mkdir(parents=True,exist_ok=True)
    target=artifacts/'reports.sqlite'
    if target.exists():raise FileExistsError('Prepared index already exists. Use a new artifacts directory to rebuild.')
    db=sqlite3.connect(target)
    db.execute('CREATE TABLE chunks(id INTEGER PRIMARY KEY,cik TEXT,source TEXT,ordinal INTEGER,text TEXT)')
    db.execute("CREATE VIRTUAL TABLE chunks_fts USING fts5(text,content='chunks',content_rowid='id')")
    counts={};manifest={}
    try:
        for path in sorted((workspace/'data/filings').glob('*/*.htm')):
            parser=ReportParser();parser.feed(path.read_text('utf-8',errors='replace'));text=parser.text()
            # Prefer line/paragraph boundaries and retain 200 characters of context.
            pieces=[];position=0
            while position<len(text):
                end=min(position+1800,len(text))
                if end<len(text):
                    boundary=text.rfind('\n',position+1100,end)
                    if boundary>position:end=boundary
                pieces.append(text[position:end])
                if end>=len(text):break
                position=max(position+1,end-200)
            source=str(path.relative_to(workspace/'data')).replace('\\','/')
            for i,piece in enumerate(pieces):
                cursor=db.execute('INSERT INTO chunks(cik,source,ordinal,text) VALUES(?,?,?,?)',(path.parent.name,source,i,piece))
                db.execute('INSERT INTO chunks_fts(rowid,text) VALUES(?,?)',(cursor.lastrowid,piece))
            counts[source]=len(pieces);manifest[source]=sha(path)
        db.execute('CREATE INDEX idx_company_chunks ON chunks(cik,source,ordinal)');db.commit()
    finally:db.close()
    dump(artifacts/'preparation.json',dict(files=manifest,chunks=counts,total_chunks=sum(counts.values()),
        database_sha256=sha(workspace/'data/finance.db'),elapsed_seconds=time.perf_counter()-started,
        builder_sha256=sha(__file__),index_sha256=sha(target),reference_answers_read=False))
    return counts


def arithmetic(expression):
    operators={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,
        ast.USub:operator.neg,ast.UAdd:operator.pos}
    if len(expression)>500:raise ValueError('Expression is too long')
    tree=ast.parse(expression,mode='eval')
    if len(list(ast.walk(tree)))>100:raise ValueError('Expression is too complex')
    def evaluate(node):
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):return node.value
        if isinstance(node,ast.BinOp) and type(node.op) in operators:return operators[type(node.op)](evaluate(node.left),evaluate(node.right))
        if isinstance(node,ast.UnaryOp) and type(node.op) in operators:return operators[type(node.op)](evaluate(node.operand))
        raise ValueError('Only finite numeric literals, +, -, *, /, and parentheses are allowed')
    result=evaluate(tree.body)
    if not math.isfinite(result):raise ValueError('Non-finite result')
    return result


class FinanceTools:
    def __init__(self,workspace,artifacts,cik,mode='improved'):
        self.workspace=workspace.resolve();self.artifacts=artifacts.resolve();self.cik=str(cik);self.mode=mode
        self.connection=sqlite3.connect((self.workspace/'data/finance.db').as_uri()+'?mode=ro',uri=True)
        self.connection.row_factory=sqlite3.Row
        self.connection.execute('PRAGMA query_only=ON')
        self.index=sqlite3.connect((self.artifacts/'reports.sqlite').as_uri()+'?mode=ro',uri=True)
        self.index.row_factory=sqlite3.Row
        self.memory=json.loads((PACKAGE/'memory.json').read_text('utf-8'))
        self.operations={'catalog':self.catalog,'discover_facts':self.discover_facts,'sql_query':self.sql_query,
            'search_reports':self.search_reports,'read_chunk':self.read_chunk,'calculate':self.calculate}
    def close(self):self.connection.close();self.index.close()
    def catalog(self):
        company=self.connection.execute('SELECT cik,name,fiscal_year_end FROM companies WHERE cik=?',(self.cik,)).fetchone()
        reports=self.index.execute('SELECT source,MIN(id) AS first_chunk,MAX(id) AS last_chunk,COUNT(*) AS chunks FROM chunks WHERE cik=? GROUP BY source',(self.cik,)).fetchall()
        return dict(company=dict(company) if company else None,reports=[dict(r) for r in reports],
            schema=(self.workspace/'data/schema.md').read_text('utf-8'),business_rules=(self.workspace/'data/business_rules.md').read_text('utf-8'))
    def discover_facts(self,query,limit=30):
        limit=min(max(int(limit),1),60)
        tokens=[t for t in re.findall(r'[a-zA-Z0-9]+',query.lower()) if t not in STOP][:12]
        if self.mode=='improved':
            for key,aliases in self.memory['aliases'].items():
                if key in query.lower():tokens.extend(a.lower() for a in aliases)
        tokens=list(dict.fromkeys(tokens)) or [query.lower()]
        clauses=' OR '.join('lower(fact_name) LIKE ?' for _ in tokens)
        rows=self.connection.execute('SELECT fact_name,unit,COUNT(*) AS records,MIN(end_date) AS first_end,MAX(end_date) AS last_end FROM financial_facts WHERE cik=? AND ('+clauses+') GROUP BY fact_name,unit ORDER BY records DESC LIMIT ?',
            [self.cik]+['%'+t+'%' for t in tokens]+[limit]).fetchall()
        return [dict(r) for r in rows]
    def sql_query(self,sql):
        if len(sql)>8000:raise ValueError('SQL too long')
        if not re.match(r'^\s*(SELECT|WITH)\b',sql,re.I):raise ValueError('Only SELECT/WITH queries allowed')
        if ':cik' not in sql:raise ValueError('Use the named parameter :cik to filter this company')
        if re.search(r'\b(attach|detach|pragma|load_extension|insert|update|delete|replace|drop|alter|create)\b',sql,re.I):raise ValueError('Unsupported SQL operation')
        # Query timeout prevents runaway cross joins or recursive CTEs.
        deadline=time.monotonic()+5
        self.connection.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
        try:
            cursor=self.connection.execute(sql,{'cik':self.cik});rows=cursor.fetchmany(101)
            return dict(rows=[dict(r) for r in rows[:100]],truncated=len(rows)>100)
        finally:self.connection.set_progress_handler(None,0)
    def search_reports(self,query,limit=6,source=''):
        if source:
            sources=[row[0] for row in self.index.execute('SELECT DISTINCT source FROM chunks WHERE cik=?',(self.cik,))]
            if not any(source.lower() in name.lower() for name in sources):
                raise ValueError('source must be an actual filename substring, not a report type. Omit source to search all reports. Available: '+', '.join(sources))
        words=[w for w in re.findall(r'[a-zA-Z0-9]+',query.lower()) if w not in STOP][:20]
        if not words:return []
        match=' OR '.join('"'+w+'"' for w in dict.fromkeys(words))
        rows=self.index.execute('SELECT c.id,c.source,c.ordinal,c.text,bm25(chunks_fts) AS rank FROM chunks_fts JOIN chunks c ON c.id=chunks_fts.rowid WHERE chunks_fts MATCH ? AND c.cik=? AND (?="" OR c.source LIKE ?) ORDER BY rank LIMIT ?',
            (match,self.cik,source,'%'+source+'%',min(max(int(limit),1),10))).fetchall()
        return [dict(r) for r in rows]
    def read_chunk(self,chunk_id,neighbors=1):
        row=self.index.execute('SELECT source,ordinal FROM chunks WHERE id=? AND cik=?',(int(chunk_id),self.cik)).fetchone()
        if row is None:raise ValueError('Chunk is absent or belongs to another company')
        n=min(max(int(neighbors),0),2)
        return [dict(r) for r in self.index.execute('SELECT id,source,ordinal,text FROM chunks WHERE cik=? AND source=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal',(self.cik,row['source'],row['ordinal']-n,row['ordinal']+n))]
    def calculate(self,expression):return dict(expression=expression,value=arithmetic(expression))
    def dispatch(self,name,arguments):
        if name not in self.operations:raise ValueError('Unknown tool')
        return self.operations[name](**arguments)


def tool_spec(name,description,properties,required):
    return dict(type='function',function=dict(name=name,description=description,
        parameters=dict(type='object',properties=properties,required=required,additionalProperties=False)))


TOOLS=[
    tool_spec('catalog','Resolve current company, local reports and public data rules.',{},[]),
    tool_spec('discover_facts','Find candidate financial concept names, units and period coverage.',
        {'query':{'type':'string'},'limit':{'type':'integer'}},['query']),
    tool_spec('sql_query','Read-only financial SQL; always filter using named parameter :cik. At most 100 rows.',
        {'sql':{'type':'string'}},['sql']),
    tool_spec('search_reports','Full-text local annual-report search for current company. Use focused keywords. Optional source is a real filename substring from catalog (e.g. snow-20250131.htm); omit it to search all reports. Never use a report type such as annual as source.',
        {'query':{'type':'string'},'limit':{'type':'integer'},'source':{'type':'string','description':'Optional actual filename substring from catalog; omit for all reports.'}},['query']),
    tool_spec('read_chunk','Read a report chunk and optional adjacent chunks. Company-scoped.',
        {'chunk_id':{'type':'integer'},'neighbors':{'type':'integer'}},['chunk_id']),
    tool_spec('calculate','Safely evaluate numeric +, -, *, / and parentheses.',{'expression':{'type':'string'}},['expression'])]


def visible_content(content):
    """Do not persist reasoning accidentally emitted inside a model's content."""
    text=content or ''
    if '</think>' in text:text=text.rsplit('</think>',1)[1]
    text=re.sub(r'<think>.*?</think>','',text,flags=re.S)
    if '<think>' in text:text=text.split('<think>',1)[0]
    return text.strip()


class ModelClient:
    def __init__(self,base_url,api_key,model,timeout=180,provider='compatible',num_ctx=16384,num_predict=2048,think=False):
        if not base_url or not model:raise ValueError('Configure FINANCEQA_BASE_URL and FINANCEQA_MODEL')
        self.base_url=base_url.rstrip('/');self.api_key=api_key;self.model=model;self.timeout=timeout
        self.provider=provider;self.num_ctx=num_ctx;self.num_predict=num_predict;self.think=think
    def complete(self,messages,tools):
        payload=dict(model=self.model,messages=messages,tools=tools,tool_choice='auto',temperature=0)
        endpoint=self.base_url+'/chat/completions'
        if self.provider=='ollama':
            native_messages=[]
            for message in messages:
                item={k:v for k,v in message.items() if k in ('role','content','tool_calls')}
                if item.get('content') is None:item['content']=''
                if item['role']=='user' and 'qwen3' in self.model.lower() and not self.think:
                    item['content']+='\n/no_think'
                if 'tool_calls' in item:
                    item['tool_calls']=[{'function':dict(name=c['function']['name'],
                        arguments=json.loads(c['function']['arguments']))} for c in item['tool_calls']]
                if message['role']=='tool':item['tool_name']=message.get('name','')
                native_messages.append(item)
            payload=dict(model=self.model,messages=native_messages,tools=tools,stream=False,think=self.think,
                keep_alive='15m',options=dict(temperature=0,num_ctx=self.num_ctx,num_predict=self.num_predict,seed=2026))
            endpoint=self.base_url.removesuffix('/v1')+'/api/chat'
        headers={'Content-Type':'application/json'}
        if self.api_key and self.provider!='ollama':headers['Authorization']='Bearer '+self.api_key
        request=urllib.request.Request(endpoint,data=json.dumps(payload).encode(),headers=headers)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request,timeout=self.timeout) as response:result=json.load(response)
                if self.provider!='ollama':return result
                msg=result.get('message',{});message={'role':'assistant','content':visible_content(msg.get('content',''))}
                if msg.get('tool_calls'):
                    message['tool_calls']=[dict(id=f'ollama_{len(messages)}_{i}',type='function',function=dict(
                        name=c['function']['name'],arguments=json.dumps(c['function'].get('arguments',{}))))
                        for i,c in enumerate(msg['tool_calls'])]
                prompt_tokens=result.get('prompt_eval_count',0);completion_tokens=result.get('eval_count',0)
                return dict(choices=[dict(message=message,finish_reason=result.get('done_reason','stop'))],
                    usage=dict(prompt_tokens=prompt_tokens,completion_tokens=completion_tokens,
                        total_tokens=prompt_tokens+completion_tokens),
                    timings={k:result.get(k,0) for k in ['total_duration','load_duration','prompt_eval_duration','eval_duration']})
            except urllib.error.HTTPError as exc:
                if exc.code not in (429,500,502,503,504) or attempt==2:
                    raise RuntimeError(f'Model HTTP error {exc.code}; inspect provider configuration') from None
            except (urllib.error.URLError,TimeoutError):
                if attempt==2:raise RuntimeError('Model endpoint unavailable after three attempts') from None
            time.sleep(min(2**attempt,4))


def solve(task,tools,client,mode,max_rounds=10,max_tool_calls=20,event_callback=None):
    system=(PACKAGE/'system.txt').read_text('utf-8')
    if mode=='improved':system+='\nFixed initial memory:\n'+json.dumps(tools.memory,ensure_ascii=False)
    messages=[{'role':'system','content':system},{'role':'user','content':json.dumps(task,ensure_ascii=False)}]
    events=[];usage=Counter();started=time.perf_counter();tool_count=0
    for step in range(max_rounds):
        if event_callback:event_callback(dict(type='model_request',round=step+1,messages=len(messages)))
        model_started=time.perf_counter()
        response=client.complete(messages,TOOLS)
        for k,v in response.get('usage',{}).items():
            if isinstance(v,(int,float)):usage[k]+=v
        msg=response['choices'][0]['message']
        message={k:msg[k] for k in ('role','content','tool_calls') if k in msg}
        message.setdefault('role','assistant');messages.append(message)
        calls=msg.get('tool_calls') or []
        if event_callback:event_callback(dict(type='model_response',round=step+1,usage=response.get('usage',{}),
            timings=response.get('timings',{}),elapsed_seconds=time.perf_counter()-model_started,
            tool_names=[c['function']['name'] for c in calls],answer_characters=len(msg.get('content') or '')))
        if not calls:
            if response['choices'][0].get('finish_reason')=='length':raise RuntimeError('Model answer exceeded generation limit')
            answer=msg.get('content') or ''
            if not answer.strip():raise RuntimeError('Model returned an empty answer')
            evidence_found=any(e['ok'] and bool(e['result']) and
                (e['tool']!='sql_query' or bool(e['result'].get('rows'))) for e in events)
            if not evidence_found:
                messages.append({'role':'user','content':'No successful nonempty tool evidence has been retrieved. Call catalog and correct the source filename or search keywords before answering. An empty or failed search does not prove that the report lacks the information.'})
                continue
            return answer,dict(question_id=task['question_id'],events=events,usage=dict(usage),
                elapsed_seconds=time.perf_counter()-started,rounds=step+1,tool_calls=tool_count,status='completed')
        for call in calls:
            tool_count+=1
            if tool_count>max_tool_calls:raise RuntimeError('Tool call budget exceeded')
            fn=call['function'];begin=time.perf_counter();arguments={}
            try:
                arguments=json.loads(fn['arguments']);result=tools.dispatch(fn['name'],arguments);ok=True
            except Exception as exc:
                result={'error':f'{type(exc).__name__}: {exc}'};ok=False
            events.append(dict(round=step+1,tool=fn['name'],arguments=arguments,result=result,ok=ok,
                elapsed_seconds=time.perf_counter()-begin))
            if event_callback:event_callback(dict(type='tool_result',**events[-1]))
            messages.append({'role':'tool','tool_call_id':call['id'],'name':fn['name'],'content':json.dumps(result,ensure_ascii=False)})
    raise RuntimeError('Round budget exceeded without a final answer')


def snapshot(workspace,artifacts):
    paths=list(PACKAGE.glob('*.py'))+list(PACKAGE.glob('*.txt'))+list(PACKAGE.glob('*.json'))
    if (PACKAGE/'Modelfile').exists():paths.append(PACKAGE/'Modelfile')
    paths+=list(artifacts.glob('*'))
    paths+=[workspace/'data/schema.md',workspace/'data/business_rules.md',workspace/'data/finance.db']
    paths+=sorted((workspace/'data/filings').glob('*/*.htm'))
    return {str(p.resolve()):sha(p) for p in paths if p.is_file()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','freeze','run','check-tools'])
    parser.add_argument('--workspace',type=Path,default=ROOT/'FinanceQA/FinanceQA/agent_workspace')
    parser.add_argument('--artifacts',type=Path,default=ROOT/'output/financeqa/artifacts')
    parser.add_argument('--output',type=Path,default=ROOT/'output/financeqa/runs')
    parser.add_argument('--split',choices=['train','test'],default='train')
    parser.add_argument('--mode',choices=['baseline','improved'],default='improved')
    parser.add_argument('--freeze-manifest',type=Path,default=ROOT/'output/financeqa/frozen.json')
    parser.add_argument('--limit',type=int,default=0,help='Training diagnostics only; formal test must include all 19')
    parser.add_argument('--config',type=Path,help='Model settings JSON; defaults to local_model.json if present')
    args=parser.parse_args();workspace=args.workspace.resolve();artifacts=args.artifacts.resolve()
    if args.command=='prepare':
        print(json.dumps(prepare(workspace,artifacts),indent=2));return
    if args.command=='freeze':
        dump(args.freeze_manifest,dict(created=datetime.now(timezone.utc).isoformat(),files=snapshot(workspace,artifacts)))
        print(f'Frozen manifest: {args.freeze_manifest}');return
    if args.command=='check-tools':
        companies=json.loads((workspace/'data/companies.json').read_text('utf-8'))
        evidence=[]
        for company in companies:
            tools=FinanceTools(workspace,artifacts,company['cik'],args.mode)
            try:
                catalog=tools.catalog();facts=tools.discover_facts('revenue',5)
                rows=tools.sql_query('SELECT id,fact_name,fact_value,unit,end_date FROM financial_facts WHERE cik=:cik LIMIT 2')
                reports=tools.search_reports('revenue risk',2)
                assert catalog['company']['cik']==company['cik'] and facts and rows['rows'] and reports
                assert tools.calculate('(120 / 100 - 1) * 100')['value']>19.999
                evidence.append(dict(company=company['cik'],catalog=catalog['company'],facts=facts,sql=rows,
                    reports=reports,arithmetic=tools.calculate('(120 / 100 - 1) * 100')))
            finally:tools.close()
        dump(ROOT/'output/financeqa/tool_check.json',dict(status='passed',model_called=False,evidence=evidence))
        print('Local tools passed for all 6 companies. No model predictions generated.');return
    if args.split=='test':
        if args.limit:raise ValueError('Formal test must run all questions')
        frozen=json.loads(args.freeze_manifest.read_text('utf-8'))
        if frozen['files']!=snapshot(workspace,artifacts):raise ValueError('Frozen preparation/code changed. Freeze before first formal test.')
    settings_path=args.config or PACKAGE/'local_model.json'
    settings=json.loads(settings_path.read_text('utf-8')) if settings_path.exists() else {}
    api_key=os.environ.get('FINANCEQA_API_KEY') or os.environ.get('OPENAI_API_KEY') or os.environ.get('DEEPSEEK_API_KEY','')
    base=os.environ.get('FINANCEQA_BASE_URL') or settings.get('base_url') or os.environ.get('OPENAI_BASE_URL','')
    model=os.environ.get('FINANCEQA_MODEL') or settings.get('model','')
    provider=os.environ.get('FINANCEQA_PROVIDER') or settings.get('provider','compatible')
    if provider=='ollama':api_key=''
    client=ModelClient(base,api_key,model,timeout=settings.get('timeout_seconds',180),provider=provider,
        num_ctx=settings.get('num_ctx',16384),num_predict=settings.get('num_predict',2048),think=settings.get('think',False))
    tasks=json.loads((workspace/args.split/'questions.json').read_text('utf-8'))
    if args.limit:tasks=tasks[:args.limit]
    run_dir=args.output/args.mode/args.split/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    run_dir.mkdir(parents=True,exist_ok=False)
    config=dict(mode=args.mode,split=args.split,model=model,base_url=base,provider=provider,
        model_settings=settings,max_rounds=10,max_tool_calls=20,
        temperature=0,question_count=len(tasks),initial_memory_sha256=sha(PACKAGE/'memory.json'),
        snapshot=snapshot(workspace,artifacts),python=sys.version,reference_answers_read=False)
    dump(run_dir/'config.json',config)
    predictions=[];logs=[]
    print(f'Run directory: {run_dir}',flush=True)
    for task in tasks:
        # New tools and fresh conversation for each question; no prior answer memory.
        tools=FinanceTools(workspace,artifacts,task['company_cik'],args.mode)
        journal_path=run_dir/'logs'/f'{task["question_id"]}.jsonl'
        journal_path.parent.mkdir(exist_ok=True)
        journal_events=[];question_started=time.perf_counter()
        def journal(event):
            event=dict(question_id=task['question_id'],timestamp=datetime.now(timezone.utc).isoformat(),**event)
            journal_events.append(event)
            with journal_path.open('a',encoding='utf-8') as stream:stream.write(json.dumps(event,ensure_ascii=False)+'\n')
            if event['type']=='tool_result':print(f'  {task["question_id"]} round {event["round"]}: {event["tool"]}, ok={event["ok"]}',flush=True)
        try:
            try:
                answer,log=solve(task,tools,client,args.mode,event_callback=journal)
                log['answer_origin']='model'
            except RuntimeError as exc:
                if str(exc) not in ('Model answer exceeded generation limit',
                    'Model returned an empty answer','Tool call budget exceeded',
                    'Round budget exceeded without a final answer'):raise
                # A genuine failed attempt is an abstention, never a fabricated model answer.
                usage=Counter()
                for event in journal_events:
                    if event['type']=='model_response':usage.update(event['usage'])
                events=[{k:v for k,v in e.items() if k not in ('type','timestamp','question_id')}
                    for e in journal_events if e['type']=='tool_result']
                answer='No supported conclusion is available. The agent could not complete this question within its fixed execution budget ('+str(exc)+'). This is a system-recorded abstention, not a model-generated financial answer.'
                log=dict(question_id=task['question_id'],events=events,usage=dict(usage),
                    elapsed_seconds=time.perf_counter()-question_started,
                    rounds=max((e.get('round',0) for e in journal_events),default=0),
                    tool_calls=len(events),status='abstained',answer_origin='system_abstention',error=str(exc))
                journal(dict(type='abstention',error=str(exc)))
            predictions.append({'question_id':task['question_id'],'answer':answer});logs.append(log)
            dump(run_dir/'logs'/f'{task["question_id"]}.json',log)
            dump(run_dir/'progress.json',dict(completed=len(predictions),total=len(tasks)))
            dump(run_dir/'partial_predictions.json',predictions)
            print(f'{task["question_id"]}: {log["tool_calls"]} tool calls, {log["elapsed_seconds"]:.1f}s',flush=True)
        except Exception as exc:
            dump(run_dir/'failure.json',dict(question_id=task['question_id'],error=str(exc),completed=len(predictions)))
            raise
        finally:tools.close()
    # Preserve the entire batch before any independent evaluator is invoked.
    dump(run_dir/'predictions.json',predictions)
    totals=Counter()
    for log in logs:totals.update(log['usage'])
    dump(run_dir/'summary.json',dict(status='completed',questions=len(predictions),usage=dict(totals),
        elapsed_seconds=sum(l['elapsed_seconds'] for l in logs),tool_calls=sum(l['tool_calls'] for l in logs),
        model_answers=sum(l['status']=='completed' for l in logs),
        abstentions=sum(l['status']=='abstained' for l in logs)))
    print(f'Saved full batch: {run_dir/"predictions.json"}')


if __name__=='__main__':main()
