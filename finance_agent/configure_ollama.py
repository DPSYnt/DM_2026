"""Write a project-specific non-thinking Modelfile from the installed template."""
import json
import urllib.request
from finance_agent.agent import PACKAGE,dump


def main():
    request=urllib.request.Request('http://127.0.0.1:11434/api/show',
        data=json.dumps({'model':'qwen3:4b'}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=20) as response:model=json.load(response)
    template=model['template']
    old='<|im_start|>assistant\n<think>\n'
    if old not in template:raise RuntimeError('Unexpected upstream template; inspect before changing it')
    template=template.replace(old,'<|im_start|>assistant\n<think>\n</think>\n')
    text='FROM qwen3:4b\nPARAMETER num_ctx 16384\nPARAMETER num_predict 2048\nPARAMETER temperature 0\nPARAMETER seed 2026\nTEMPLATE """'+template+'"""\n'
    (PACKAGE/'Modelfile').write_text(text,encoding='utf-8')
    print('Wrote finance_agent/Modelfile; base model weights are reused.')


if __name__=='__main__':main()
