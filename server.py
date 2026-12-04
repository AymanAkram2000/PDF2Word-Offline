import os, sys, json, threading, time, tempfile, random, subprocess, webbrowser, traceback, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = '%032x' % random.SystemRandom().getrandbits(128)
home = os.path.expanduser('~')
desk = os.path.join(home, 'Desktop')
OUT = os.path.join(desk if os.path.isdir(desk) else home, 'PDF2Word-Output')
os.makedirs(OUT, exist_ok=True)
TMP = tempfile.mkdtemp(prefix='p2w_')
JOBS = {}
LOCK = threading.Lock()
STATE = {'last': time.time(), 'seen': False}
import convert

def classify(e, pdf):
    m = str(e).lower()
    if 'password' in m or 'encrypted' in m or 'authenticat' in m:
        return 'e_pwd'
    if 'no text' in m:
        return 'e_scan'
    return 'e_bad' if ('cannot open' in m or 'broken' in m or 'format' in m or 'damaged' in m or 'not a pdf' in m) else 'e_gen'

def has_text(pdf):
    import fitz
    d = fitz.open(pdf)
    if d.needs_pass:
        raise Exception('password')
    for p in d:
        if p.get_text().strip():
            return True
    return False

def run(job):
    with LOCK:
        job['state'] = 'working'
        try:
            try:
                ht = has_text(job['pdf'])
            except Exception as e0:
                raise Exception('password' if 'password' in str(e0).lower() else 'damaged format')
            if not ht:
                raise Exception('no text')
            out = convert.convert(job['pdf'], OUT, progress=lambda p: job.__setitem__('pct', p))
            job['out'] = out; job['pct'] = 100; job['state'] = 'done'
        except Exception as e:
            job['state'] = 'error'; job['code'] = classify(e, job['pdf'])
            try:
                open(os.path.join(TMP, 'error.log'), 'a').write(traceback.format_exc() + '\n')
            except Exception: pass
        finally:
            try: os.remove(job['pdf'])
            except Exception: pass

def reveal(path):
    try:
        if os.name == 'nt':
            subprocess.Popen(['explorer', '/select,', path])
    except Exception: pass

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype='application/json'):
        if isinstance(body, (dict, list)): body = json.dumps(body)
        b = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code); self.send_header('Content-Type', ctype + '; charset=utf-8')
        self.send_header('Content-Length', str(len(b))); self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(b)
    def ok(self, q): return q.get('t', [''])[0] == TOKEN
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == '/':
            if not self.ok(q): return self.send(403, 'forbidden', 'text/plain')
            html = open(os.path.join(HERE, 'ui.html'), encoding='utf-8').read().replace('__TOKEN__', TOKEN).replace('__OUT__', OUT.replace('\\', '\\\\'))
            return self.send(200, html, 'text/html')
        if not self.ok(q): return self.send(403, {})
        if u.path == '/ping':
            STATE['last'] = time.time(); STATE['seen'] = True; return self.send(200, {'ok': 1})
        if u.path == '/st':
            j = JOBS.get(q.get('id', [''])[0])
            if not j: return self.send(404, {})
            return self.send(200, {'state': j['state'], 'pct': j['pct'], 'code': j.get('code', '')})
        if u.path == '/open':
            what = q.get('what', [''])[0]; j = JOBS.get(q.get('id', [''])[0])
            try:
                if what == 'outdir':
                    os.startfile(OUT) if os.name == 'nt' else None
                elif j and j.get('out'):
                    if what == 'file': os.startfile(j['out']) if os.name == 'nt' else None
                    else: reveal(j['out'])
            except Exception: pass
            return self.send(200, {'ok': 1})
        self.send(404, {})
    def do_POST(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if not self.ok(q) or u.path != '/up': return self.send(403, {})
        n = int(self.headers.get('Content-Length', '0'))
        name = os.path.basename(unquote(q.get('name', ['file.pdf'])[0])) or 'file.pdf'
        jid = '%08x' % random.getrandbits(32)
        d = os.path.join(TMP, jid); os.makedirs(d)
        path = os.path.join(d, name)
        with open(path, 'wb') as f:
            left = n
            while left > 0:
                b = self.rfile.read(min(1 << 20, left))
                if not b: break
                f.write(b); left -= len(b)
        job = {'state': 'queued', 'pct': 0, 'pdf': path}
        JOBS[jid] = job
        threading.Thread(target=run, args=(job,), daemon=True).start()
        self.send(200, {'id': jid})

def watchdog(srv):
    while True:
        time.sleep(2)
        if STATE['seen'] and time.time() - STATE['last'] > 25:
            srv.shutdown(); return
        if not STATE['seen'] and time.time() - STATE['last'] > 120:
            srv.shutdown(); return

def main():
    srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
    port = srv.server_address[1]
    url = 'http://127.0.0.1:%d/?t=%s' % (port, TOKEN)
    if '--print-url' in sys.argv:
        print(url); sys.stdout.flush()
    elif '--no-browser' not in sys.argv:
        opened = False
        if os.name == 'nt':
            for exe in (r'%ProgramFiles%\Google\Chrome\Application\chrome.exe', r'%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe', r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe', r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe'):
                p = os.path.expandvars(exe)
                if os.path.exists(p):
                    try:
                        subprocess.Popen([p, '--app=' + url, '--window-size=820,720']); opened = True; break
                    except Exception: pass
        if not opened:
            webbrowser.open(url)
    threading.Thread(target=watchdog, args=(srv,), daemon=True).start()
    srv.serve_forever()

if __name__ == '__main__':
    main()
