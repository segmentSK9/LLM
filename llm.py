"""Single entry point for LLM calls, with usage accounting.

Every call records the number of calls, prompt tokens, completion tokens and wall time in all
active `meter()` contexts, so experiments can report real token consumption. Token counts come
from the server (Ollama's prompt_eval_count / eval_count, or the OpenAI-style `usage` field); when
the server does not report them they are left at zero, never estimated.
CPU-only: this module only talks HTTP to a local Ollama server (or another OpenAI-compatible one).
"""
import json, os, threading, time, urllib.request
from contextlib import contextmanager
from dataclasses import dataclass, asdict

_local=threading.local()


@dataclass
class Usage:
    calls: int=0
    prompt_tokens: int=0
    completion_tokens: int=0
    seconds: float=0.0

    def dict(self): return asdict(self)


def _meters():
    if not hasattr(_local,'meters'): _local.meters=[]
    return _local.meters


@contextmanager
def meter():
    """Count LLM usage inside the block (nested meters all receive the counts)."""
    u=Usage(); _meters().append(u)
    try: yield u
    finally: _meters().remove(u)


def record(prompt_tokens, completion_tokens, seconds):
    for u in _meters():
        u.calls+=1; u.prompt_tokens+=prompt_tokens or 0; u.completion_tokens+=completion_tokens or 0; u.seconds+=seconds


def settings():
    """Endpoint, model and key: .env values, overridden inside a use_model() block."""
    from dotenv import load_dotenv
    load_dotenv()
    cfg=dict(base=os.getenv('LLM_BASE_URL','http://localhost:11434/v1').rstrip('/'),model=os.getenv('LLM_MODEL','qwen2.5:7b'),
             key=os.getenv('LLM_API_KEY','ollama'),timeout=int(os.getenv('LLM_TIMEOUT','600')),keep_alive=os.getenv('LLM_KEEP_ALIVE','1h'))
    cfg.update(getattr(_local,'override',None) or {})
    return cfg


@contextmanager
def use_model(model=None):
    """Use another model inside the block. `model` is a label or server name from config/rewear.toml ([[models]]),
    whose optional base_url and api_key_env select another OpenAI-compatible server (e.g. a GPU server or an API).
    None keeps the .env model."""
    previous=getattr(_local,'override',None)
    if model:
        import config
        m=config.model(model); o=dict(model=m['name'])
        if m.get('base_url'): o['base']=m['base_url'].rstrip('/')
        if m.get('api_key_env'): o['key']=os.getenv(m['api_key_env'],'')
        _local.override={**(previous or {}),**o}
    try: yield
    finally: _local.override=previous


def is_local(base):
    return base in ('http://localhost:11434/v1','http://127.0.0.1:11434/v1')


def _post(url, payload, cfg):
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+cfg['key']})
    with urllib.request.urlopen(req,timeout=cfg['timeout']) as response: return json.load(response)


def chat_json(messages, schema=None, model=None, temperature=0):
    """Constrained JSON generation. Returns the raw JSON text produced by the model."""
    cfg=settings(); model=model or cfg['model']; started=time.perf_counter()
    if is_local(cfg['base']):
        data=_post(cfg['base'][:-3]+'/api/chat',dict(model=model,messages=messages,stream=False,format=schema or 'json',options={'temperature':temperature},keep_alive=cfg['keep_alive']),cfg)
        record(data.get('prompt_eval_count',0),data.get('eval_count',0),time.perf_counter()-started)
        return data['message']['content']
    fmt={'type':'json_schema','json_schema':{'name':'rewear','strict':True,'schema':schema}} if schema else {'type':'json_object'}
    data=_post(cfg['base']+'/chat/completions',dict(model=model,messages=messages,temperature=temperature,response_format=fmt),cfg)
    usage=data.get('usage') or {}
    record(usage.get('prompt_tokens',0),usage.get('completion_tokens',0),time.perf_counter()-started)
    return data['choices'][0]['message']['content']


def chat_tools(messages, tools=None, model=None, temperature=0):
    """OpenAI-compatible chat with optional native tool calling. Returns the assistant message dict."""
    cfg=settings(); started=time.perf_counter()
    payload=dict(model=model or cfg['model'],messages=messages,temperature=temperature)
    if tools: payload['tools']=tools
    data=_post(cfg['base']+'/chat/completions',payload,cfg)
    usage=data.get('usage') or {}
    record(usage.get('prompt_tokens',0),usage.get('completion_tokens',0),time.perf_counter()-started)
    return data['choices'][0]['message']


def warm_up(model=None):
    """Load the local Ollama model ahead of the first request and keep it in memory. No-op for remote servers."""
    cfg=settings()
    if not is_local(cfg['base']): return False
    _post(cfg['base'][:-3]+'/api/generate',dict(model=model or cfg['model'],keep_alive=cfg['keep_alive']),cfg)
    return True
