#!/usr/bin/env python3
import json
import mimetypes
import os
import secrets
import subprocess
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'node_modules/katex/dist'
PROJECTS = ROOT / 'projects'
PROJECTS.mkdir(exist_ok=True, mode=0o700)
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.Lock()
SYSTEM = r"""You are a mathematics notebook tutor. Return exactly one requested note or inference. Continue from the verified steps using the user's follow-up. Return title and source strings. Write source as a LaTeX document fragment: ordinary LaTeX prose with inline $...$ and display equations in \[...\]. Use \textbf and \emph when useful. Do not include a preamble or document environment."""

STEP_SCHEMA = {
    'type': 'object', 'required': ['title', 'source'],
    'properties': {key: {'type': 'string', 'minLength': 1} for key in ('title','source')}
}

def parse_step(raw):
    step = json.loads(raw).get('structured_output')
    if not isinstance(step, dict) or not all(isinstance(step.get(k), str) and step[k].strip() for k in ('title','source')):
        raise ValueError('The step needs a title and LaTeX content.')
    return {key: step[key] for key in ('title','source')}

def upgrade_step(step):
    if step and 'source' not in step:
        step['source'] = '\n\n'.join(
            '\\[\n' + b['value'] + '\n\\]' if b['type'] == 'math' else b['value'].replace('%', r'\%').replace('&', r'\&')
            for b in step.pop('blocks')
        )

def generate(data):
    env = os.environ.copy()
    for key in ('ANTHROPIC_API_KEY','ANTHROPIC_AUTH_TOKEN'):
        env.pop(key, None)
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run([Path.home()/'.local/bin/claude','-p','--safe-mode','--tools','','--strict-mcp-config','--no-session-persistence','--output-format','json','--json-schema',json.dumps(STEP_SCHEMA),'--system-prompt',SYSTEM],input=json.dumps(data),capture_output=True,text=True,timeout=180,cwd=tmp,env=env)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout or 'Claude failed').strip()[-1000:])
    return parse_step(result.stdout)

def operation(data):
    action = data['action']
    if action == 'list':
        return sorted([{'id':p.stem,'title':json.loads(p.read_text())['title']} for p in PROJECTS.glob('*.json')],key=lambda item:item['title'])
    new = action == 'start' or (action == 'manual' and not data.get('id'))
    ident = uuid.uuid4() if new else uuid.UUID(data['id'])
    path = PROJECTS / (str(ident)+'.json')
    project = {'id':str(ident),'title':data.get('prompt','')[:90],'steps':[],'candidate':None,'rev':0} if new else json.loads(path.read_text())
    for branch in (project, *project.get('branches', {}).values()):
        for step in [*branch['steps'], branch['candidate']]:
            upgrade_step(step)
            if step and "uid" not in step:
                step["uid"] = str(uuid.uuid5(ident, json.dumps([step["title"], step["source"]])))
    if action == 'open':
        return project
    if not new and data['rev'] != project['rev']:
        raise ValueError('Another window changed this project. Reopen it to continue.')
    if action == 'delete':
        path.unlink()
        return None
    steps = project['steps']
    cards = steps + ([project['candidate']] if project['candidate'] else [])
    def index(key):
        value = data.get(key)
        if type(value) is not int or not 0 <= value < len(cards):
            raise ValueError('Choose a step in the current branch.')
        return value

    if action in ('branch', 'switch'):
        active = project.get('active', 'Main')
        branches = project.setdefault('branches', {})
        name = data.get('name', '').strip()
        if action == 'branch':
            if not name or name == active or name in branches:
                raise ValueError('Choose a unique branch name.')
            end = index('index') + 1
            project.setdefault('branchOrder', list(branches) + [active]).append(name)
            selected = {'steps': steps[:end], 'candidate': project['candidate'] if end > len(steps) else None}
        else:
            if name not in branches:
                raise ValueError('Choose an existing branch.')
            selected = branches.pop(name)
        branches[active] = {'steps': steps, 'candidate': project['candidate']}
        project.update(selected, active=name)
    elif action in ('manual', 'edit'):
        step = parse_step(json.dumps({'structured_output': data['step']}))
        if action == 'edit':
            cards[index('index')].update(step)
        else:
            step['uid'] = str(uuid.uuid4())
            steps.append(step)
            if new:
                project['title'] = step['title']
    elif action == 'delete_card':
        slot = index('index')
        if slot == len(steps):
            project['candidate'] = None
        else:
            steps.pop(slot)
    elif action == 'move':
        point = data.get('position')
        if not isinstance(point, list) or len(point) != 2 or not all(type(n) is int and abs(n) <= 2**53-1 for n in point):
            raise ValueError('Invalid canvas position.')
        cards[index('index')]['position'] = point
    elif action == 'merge':
        first, second = sorted((index('index'), index('other')))
        if first == second:
            raise ValueError('Choose two different steps.')
        combined = dict(cards[first], source=cards[first]['source'] + '\n\n' + cards[second]['source'])
        if second == len(steps):
            project['candidate'] = combined
            steps.pop(first)
        else:
            steps[first] = combined
            steps.pop(second)
    if action in ('next','finish'):
        if project['candidate'] is None:
            raise ValueError('No step awaits review.')
        project['steps'].append(project['candidate'])
        project['candidate'] = None
    if action in ('start','next','revise','add'):
        prompt = data['prompt'].strip()
        if not prompt:
            raise ValueError('Enter a prompt.')
        step = generate({'notebook':{k:v for k,v in project.items() if k != 'branches'},'instruction':prompt,'action':action})
        if action == 'revise' and 'position' in (project['candidate'] or {}):
            step['position'] = project['candidate']['position']
        step['uid'] = (project['candidate'] or {}).get('uid') or str(uuid.uuid4())
        step['prompt'] = prompt
        project['candidate'] = step
    elif action not in ('finish','manual','edit','branch','switch','merge','move','delete_card'):
        raise ValueError('Unknown action.')
    project['rev'] += 1
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(project,ensure_ascii=False))
    tmp.replace(path)
    return project

class Handler(BaseHTTPRequestHandler):
    def send(self,body,mime,status=200):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.headers.get('Host') != self.server.host:
            return self.send_error(403)
        if self.path == '/':
            return self.send((ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        libraries = {'/latex.js': 'latex.js/dist/latex.js', '/purify.js': 'dompurify/dist/purify.min.js'}
        if self.path in libraries:
            return self.send((ROOT/'node_modules'/libraries[self.path]).read_bytes(),'application/javascript')
        asset = (ASSETS/self.path.removeprefix('/assets/')).resolve()
        if self.path.startswith('/assets/') and asset.is_relative_to(ASSETS) and asset.is_file():
            return self.send(asset.read_bytes(),mimetypes.guess_type(asset.name)[0] or 'application/octet-stream')
        self.send_error(404)
    def do_POST(self):
        if self.path != '/api' or self.headers.get('Host') != self.server.host or self.headers.get('X-Notebook') != TOKEN:
            return self.send_error(403)
        try:
            with LOCK:
                result = operation(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send(json.dumps(result).encode(),'application/json')
        except Exception as error:
            self.send(json.dumps({'error':str(error)}).encode(),'application/json',400)

if __name__ == '__main__':
    import fcntl
    guard = (ROOT/'instance.lock').open('w')
    try:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('Stepfolio is already open.')
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        server.host = '127.0.0.1:'+str(server.server_port)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        subprocess.run(['chromium','--user-data-dir='+str(ROOT/'browser'),'--no-first-run','--app=http://'+server.host+'/#'+TOKEN])
