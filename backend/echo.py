"""Biblios Echo single-church localhost prototype. Never expose directly to the internet."""
import collections
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'echo_web'
DEMO = os.getenv('ECHO_DEMO', '1') != '0'
PORT = int(os.getenv('ECHO_PORT', '8765'))
DB = Path(os.getenv('ECHO_DB', '~/.local/share/biblios-echo/echo.sqlite3')).expanduser()
MODE = os.getenv('ECHO_EMBEDDINGS', 'offline')
MODEL = Path(os.getenv('ECHO_WHISPER_MODEL', str(ROOT/'models/ggml-base.en.bin'))).expanduser()
PASSWORD = os.getenv('ECHO_ADMIN_PASSWORD', '').encode()
KEY = os.getenv('ECHO_YOUTUBE_API_KEY')
PLAYLIST = os.getenv('ECHO_YOUTUBE_UPLOADS_PLAYLIST')
INBOX = os.getenv('ECHO_MEDIA_INBOX')
EXT = {'.wav', '.mp3', '.m4a', '.mp4', '.mov', '.webm'}
VIDEO = re.compile(r'[A-Za-z0-9_-]{11}\Z')
LIMIT = 64 * 1024 * 1024
POOL = ThreadPoolExecutor(max_workers=1)
SESSIONS = {}
AUTH_LOCK = threading.Lock()
ATTEMPTS = collections.deque()
ENGINE = None
STOP = set('a an and are as at about can did do for from has how i in is it me of on or say sermon that the their this to was we were what when where who will with you your'.split())
ALIASES = {'anxious':'anxiety','worry':'anxiety','worried':'anxiety','stressed':'anxiety',
           'forgive':'forgiveness','forgiving':'forgiveness','forgiven':'forgiveness',
           'praying':'prayer','pray':'prayer','prayers':'prayer','hurting':'suffering','trials':'suffering'}
BOOKS = (
    'Genesis Exodus Leviticus Numbers Deuteronomy Joshua Judges Ruth Ezra Nehemiah Esther Job '
    'Psalm Psalms Proverbs Ecclesiastes Isaiah Jeremiah Lamentations Ezekiel Daniel Hosea Joel Amos '
    'Obadiah Jonah Micah Nahum Habakkuk Zephaniah Haggai Zechariah Malachi Matthew Mark Luke John '
    'Acts Romans Galatians Ephesians Philippians Colossians Titus Philemon Hebrews James Jude Revelation'
).split() + [f'{n} {book}' for book,maximum in [('Samuel',2),('Kings',2),('Chronicles',2),
    ('Corinthians',2),('Thessalonians',2),('Timothy',2),('Peter',2),('John',3)] for n in range(1,maximum+1)] + ['Song of Solomon']
REFERENCE = re.compile(r'\b(' + '|'.join(sorted(BOOKS,key=len,reverse=True)) + r')\s+(\d+)\b', re.I)

def references(text):
    return {(book.lower().removesuffix('s') if book.lower() in {'psalm','psalms'} else book.lower(), int(chapter))
            for book,chapter in REFERENCE.findall(text)}

SAMPLES = [
    ('Peace in the Middle of It', [(0, 14, 'Philippians 4:6–7 invites us to bring every worry to God in prayer. Paul does not promise an easy week; he says the peace of God guards our hearts and minds.'), (74, 91, 'When anxiety returns, pause, name what you fear, and ask a trusted friend to pray with you.')]),
    ('A Table With Room', [(138, 159, 'Romans 12 calls us to practice hospitality. Share a meal with someone new and learn their story. Making space at the table is one way to love your neighbor.')]),
    ('What We Do With Hurt', [(254, 274, 'Jesus tells Peter to forgive again and again in Matthew 18. Forgiveness does not erase harm or require unsafe reconciliation. It is not the same as pretending nothing happened.')]),
    ('Hope That Holds', [(378, 401, 'Romans 5:1–5 says suffering produces perseverance, character, and hope. Christian hope is not denial of grief; we can tell the truth about the pain and still hope in God.')]),
]
STEPS = {
    'queued':'Waiting for the worker', 'discovering':'YouTube upload found; waiting for the church-owned original',
    'downloading':'Reading the church-owned original', 'transcribing':'Converting audio and running Whisper',
    'chunking':'Splitting the transcript and keeping timestamps', 'embedding':'Building passage vectors',
    'indexing':'Saving passages to the search index', 'ready':'Searchable', 'failed':'Processing failed',
}


@contextmanager
def db():
    conn = sqlite3.connect(DB, timeout=15)
    try:
        conn.row_factory = sqlite3.Row
        with conn:
            yield conn
    finally:
        conn.close()


def status(job, state, detail=None):
    with db() as c:
        c.execute('UPDATE jobs SET status=?,detail=? WHERE id=?',
                  (state, detail or STEPS[state], job))


def youtube_url(raw):
    if not raw:
        return None
    u = urlsplit(raw)
    if u.scheme != 'https' or u.username or u.password or u.port not in (None, 443):
        raise ValueError('Use a public HTTPS YouTube video link.')
    if u.hostname == 'youtu.be':
        vid = u.path.removeprefix('/')
    elif u.hostname in {'youtube.com','www.youtube.com','m.youtube.com'}:
        vid = (parse_qs(u.query).get('v') or [''])[0] if u.path == '/watch' else (
            u.path.rsplit('/', 1)[-1] if re.fullmatch(r'/(shorts|live)/[^/]+', u.path) else '')
    else:
        vid = ''
    if not VIDEO.fullmatch(vid):
        raise ValueError('Use a single YouTube video link, not a channel or playlist.')
    return 'https://www.youtube.com/watch?v=' + vid


def tokens(value):
    return [ALIASES.get(w,w) for w in re.findall(r"[^\W_]+", value.casefold()) if w not in STOP]


def embed(value):
    global ENGINE
    if MODE == 'semantic':
        if ENGINE is None:
            from sentence_transformers import SentenceTransformer
            ENGINE = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
        return ENGINE.encode(value, normalize_embeddings=True).tolist()
    v = [0.0] * 512
    words = tokens(value)
    for term in words + [a+' '+b for a,b in zip(words,words[1:])]:
        key = hashlib.blake2b(term.encode(), digest_size=4).digest()
        n = int.from_bytes(key, 'big')
        v[n % 512] += (-1 if n & 512 else 1) * (0.55 if ' ' in term else 1)
    mag = math.sqrt(sum(x*x for x in v)) or 1
    return [x/mag for x in v]


def chunks(segments, max_words=100, overlap=22, max_gap=25):
    """Split on timestamped segment boundaries and retain a short overlap."""
    group = []
    for start, end, text in segments:
        text = ' '.join(text.split())
        if not text or start < 0 or end <= start:
            continue
        words = len(text.split())
        if group and (start - group[-1][1] > max_gap or
                      sum(len(x[2].split()) for x in group) + words > max_words):
            yield group[0][0], ' '.join(x[2] for x in group)
            group = [group[-1]] if (len(group) > 1 and start-group[-1][1] <= max_gap and
                                     len(group[-1][2].split()) <= overlap and
                                     len(group[-1][2].split()) + words <= max_words) else []
        group.append((start,end,text))
    if group:
        yield group[0][0], ' '.join(x[2] for x in group)


def index(job, segments, step=True):
    if step: status(job, 'chunking')
    passages = list(chunks(segments))
    if not passages:
        raise ValueError('No spoken words were found.')
    if step: status(job, 'embedding')
    vectors = [(job, start, text, json.dumps(embed(text))) for start,text in passages]
    if step: status(job, 'indexing')
    with db() as c:
        c.execute('DELETE FROM passages WHERE job=?', (job,))
        c.executemany('INSERT INTO passages VALUES(?,?,?,?)', vectors)
        c.execute("UPDATE jobs SET status='ready',detail=? WHERE id=?", (STEPS['ready'],job))


def init():
    DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS settings (mode TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, title TEXT NOT NULL, speaker TEXT NOT NULL, source_url TEXT,
          status TEXT NOT NULL, detail TEXT NOT NULL, created REAL NOT NULL, sample INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS passages (job TEXT,start REAL,text TEXT,vector TEXT);
        """)
        row = c.execute('SELECT mode FROM settings').fetchone()
        if row and row['mode'] != MODE:
            raise SystemExit('Choose a new ECHO_DB when changing embedding modes.')
        if not row: c.execute('INSERT INTO settings VALUES(?)', (MODE,))
        c.execute("""UPDATE jobs SET status='failed',detail='Server stopped during processing; submit the original again.'
                     WHERE status NOT IN ('ready','failed','discovering')""")
        missing = []
        if DEMO:
            for idx,(title,segments) in enumerate(SAMPLES):
                jid = f'sample-{idx}'
                row = c.execute('SELECT status FROM jobs WHERE id=?',(jid,)).fetchone()
                if not row or row['status'] != 'ready':
                    c.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,1)",
                              (jid,title,'Fictional example',None,'queued','',time.time()))
                    missing.append((jid,segments))
    for jid,segments in missing: index(jid,segments,False)


def search(q):
    words = set(tokens(q))
    if not words: return []
    refs = references(q)
    qv = embed(q)
    if not any(qv): return []
    best = {}
    with db() as c:
        rows = c.execute("""SELECT j.id,j.title,j.speaker,j.source_url,p.text,p.start,p.vector
             FROM jobs j JOIN passages p ON p.job=j.id
             WHERE j.status='ready' AND (? OR j.sample=0)""", (DEMO,)).fetchall()
    for r in rows:
        if refs and not refs.intersection(references(r['text'])): continue
        vector = json.loads(r['vector'])
        cosine = sum(a*b for a,b in zip(qv,vector))
        overlap = words & set(tokens(r['text']))
        metadata = words & set(tokens(r['title'] + ' ' + r['speaker']))
        if MODE == 'offline' and not (overlap or metadata): continue
        if MODE == 'semantic' and cosine < .27 and not (overlap or metadata): continue
        exact_title = q.casefold().strip() == r['title'].casefold()
        score = max(0, cosine) + (.23 * len(overlap) + .30 * len(metadata))/len(words)
        if exact_title: score = 2 - .1 * min(r['start']/3600,1)
        if score <= 0 or (r['id'] in best and best[r['id']]['score'] >= score): continue
        best[r['id']] = {k:r[k] for k in ('id','title','speaker','source_url','text')}
        best[r['id']].update(start_time_seconds=r['start'],score=score)
    return sorted(best.values(), key=lambda x: -x['score'])[:6]


def transcribe(path):
    if not MODEL.is_file():
        raise ValueError('Configure ECHO_WHISPER_MODEL with a local Whisper model file.')
    with tempfile.TemporaryDirectory(prefix='echo-whisper-') as tmp:
        wav = Path(tmp)/'audio.wav'
        out = Path(tmp)/'transcript'
        subprocess.run(['ffmpeg','-v','error','-nostdin','-protocol_whitelist','file,pipe',
              '-format_whitelist','wav,mp3,mov,matroska,webm,m4a,mp4','-i',str(path),
              '-vn','-ar','16000','-ac','1','-c:a','pcm_s16le','-t','7200',str(wav)],
              check=True, capture_output=True, timeout=600)
        subprocess.run(['whisper-cli','-m',str(MODEL),'-f',str(wav),'-oj','-of',str(out)],
              check=True, capture_output=True, timeout=7200)
        data = json.loads(out.with_suffix('.json').read_text())
    return [(float(s['offsets']['from'])/1000,float(s['offsets']['to'])/1000,s['text'])
            for s in data['transcription']]


def work(jid, path=None, temporary=False, sync=False):
    try:
        if sync: status(jid,'downloading')
        status(jid,'transcribing')
        if not path:
            time.sleep(.8)
            index(jid,[(12.4,32,'Psalm 23 describes God as a shepherd who stays with us in dark valleys. The valley is real, but we are not forgotten or abandoned.')])
        else:
            index(jid,transcribe(path))
    except FileNotFoundError:
        status(jid,'failed','Install FFmpeg and whisper-cli and check the media path.')
    except ValueError as exc:
        status(jid,'failed',str(exc) if str(exc).startswith(('No spoken','Configure ECHO')) else 'Could not read the transcript.')
    except Exception as exc:
        print('Echo processing error:', type(exc).__name__, flush=True)
        status(jid,'failed','Media could not be processed. Check the format and local transcription setup.')
    finally:
        if temporary and path: path.unlink(missing_ok=True)


def poll(read=urlopen):
    """Fetch metadata only. Match the YouTube ID to a church-owned original on disk."""
    params = urlencode({'part':'snippet,contentDetails','playlistId':PLAYLIST,'maxResults':10,'key':KEY})
    with read('https://www.googleapis.com/youtube/v3/playlistItems?'+params, timeout=15) as response:
        items = json.load(response).get('items',[])
    with db() as c:
        for item in items:
            vid = item.get('contentDetails',{}).get('videoId','')
            sn = item.get('snippet',{})
            if VIDEO.fullmatch(vid) and sn.get('title') not in {'Private video','Deleted video'}:
                c.execute('INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,0)',
                    ('yt-'+vid,str(sn.get('title') or 'Untitled sermon')[:160],
                     str(sn.get('videoOwnerChannelTitle') or '')[:100],
                     'https://www.youtube.com/watch?v='+vid,'discovering',STEPS['discovering'],time.time()))
        pending = c.execute("SELECT id FROM jobs WHERE status='discovering'").fetchall()
    for row in pending:
        jid = row['id']
        for ext in sorted(EXT):
            path = Path(INBOX).expanduser() / (jid[3:]+ext)
            if path.is_file() and not path.is_symlink():
                status(jid,'queued')
                POOL.submit(work,jid,path,False,True)
                break


def monitor():
    while True:
        try: poll()
        except Exception as exc: print('YouTube metadata sync did not complete:',type(exc).__name__,flush=True)
        time.sleep(300)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self, *args):
        pass

    def valid(self):
        host = self.headers.get('Host','')
        return host in {f'localhost:{PORT}', f'127.0.0.1:{PORT}'} and (
             not self.headers.get('Origin') or self.headers['Origin'] == 'http://'+host)

    def send(self, data, code=200, kind='application/json', cookie=None):
        content = json.dumps(data,ensure_ascii=False).encode() if kind=='application/json' else data
        self.send_response(code)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(content)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers()
        self.wfile.write(content)

    def token(self):
        try:
            cookie = SimpleCookie(self.headers.get('Cookie','')).get('echo_session')
            return cookie.value if cookie else ''
        except Exception:
            return ''

    def authenticated(self):
        with AUTH_LOCK: return SESSIONS.get(self.token(),0) > time.time()

    def do_GET(self):
        if not self.valid(): return self.send({'error':'Use the local Echo address.'},403)
        path = urlsplit(self.path).path
        if path == '/api/brand':
            return self.send({'name':os.getenv('ECHO_BRAND','2819 Echo'),
                'church':os.getenv('ECHO_CHURCH','2819'),'demo':DEMO})
        if path == '/api/session':
            return self.send({'authenticated':self.authenticated(),'configured':bool(PASSWORD)})
        if path == '/api/jobs':
            if not self.authenticated(): return self.send({'error':'Sign in first.'},401)
            with db() as c:
                rows = c.execute("""SELECT id,title,status,detail FROM jobs WHERE (sample=0 OR ?)
                                    ORDER BY created DESC LIMIT 50""",(DEMO,)).fetchall()
            return self.send({'jobs':[dict(r) for r in rows]})
        files = {'/':('index.html','text/html; charset=utf-8')}
        for name,kind in [('echo.css','text/css'),('echo.js','text/javascript')]:
            files['/assets/'+name]=(name,kind)
        if path in files:
            file,kind = files[path]
            try: return self.send((WEB/file).read_bytes(),kind=kind)
            except FileNotFoundError: pass
        return self.send({'error':'Not found.'},404)

    def read_body(self,max_size):
        size = int(self.headers.get('Content-Length','0'))
        if not 0 <= size <= max_size: raise ValueError('File or request exceeds the upload limit.')
        raw = self.rfile.read(size)
        if len(raw) != size: raise ValueError('Incomplete request.')
        return raw

    def fields(self,raw):
        obj = json.loads(raw)
        if not isinstance(obj,dict): raise ValueError('Expected an object.')
        return obj

    def do_POST(self):
        if not self.valid(): return self.send({'error':'Use the local Echo address.'},403)
        path = urlsplit(self.path).path
        try:
            if path == '/api/search':
                q = self.fields(self.read_body(4096)).get('query')
                if not isinstance(q,str) or not 1 <= len(q.strip()) <= 300:
                    return self.send({'error':'Enter a search of 1–300 characters.'},400)
                return self.send({'results':search(q.strip())})
            if path == '/api/login':
                password = self.fields(self.read_body(4096)).get('password')
                if not PASSWORD: return self.send({'error':'Set ECHO_ADMIN_PASSWORD to enable staff access.'},503)
                now = time.time()
                with AUTH_LOCK:
                    while ATTEMPTS and ATTEMPTS[0] <= now - 60: ATTEMPTS.popleft()
                    if len(ATTEMPTS) >= 8: return self.send({'error':'Wait one minute before trying again.'},429)
                    if not isinstance(password,str) or not hmac.compare_digest(password.encode(),PASSWORD):
                        ATTEMPTS.append(now)
                        return self.send({'error':'Incorrect staff password.'},401)
                    for old in list(SESSIONS):
                        if SESSIONS[old] <= now: del SESSIONS[old]
                    sid = secrets.token_urlsafe(32)
                    SESSIONS[sid] = now + 7200
                return self.send({'authenticated':True},cookie='echo_session='+sid+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=7200')
            if path == '/api/logout':
                with AUTH_LOCK: SESSIONS.pop(self.token(),None)
                return self.send({'authenticated':False},cookie='echo_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
            if path in {'/api/import','/api/demo'}:
                if not self.authenticated(): return self.send({'error':'Sign in first.'},401)
                jid = secrets.token_hex(12)
                if path == '/api/demo':
                    if not DEMO: return self.send({'error':'Demo mode is off.'},404)
                    title,speaker,url,media = 'Walking Through the Valley','Fictional example',None,None
                else:
                    body = self.read_body(LIMIT + 65536)
                    ctype = self.headers.get('Content-Type','')
                    if not ctype.startswith('multipart/form-data;'):
                        raise ValueError('Submit the sermon upload form.')
                    msg = BytesParser(policy=policy.default).parsebytes(('Content-Type: '+ctype+'\r\n\r\n').encode()+body)
                    parts = {}
                    for part in msg.iter_parts():
                        name = part.get_param('name',header='content-disposition')
                        if name in {'media','title','speaker','source_url'}:
                            if name in parts: raise ValueError('Duplicate upload field.')
                            parts[name] = part

                    def field(name):
                        return parts[name].get_content().strip() if name in parts else ''

                    title,speaker,url = field('title'),field('speaker'),youtube_url(field('source_url'))
                    if not title or len(title)>160 or len(speaker)>100:
                        raise ValueError('Enter a sermon title (up to 160 characters) and optional speaker (up to 100).')
                    media_part = parts.get('media')
                    ext = Path(media_part.get_filename() or '').suffix.lower() if media_part else ''
                    if ext not in EXT: raise ValueError('Choose a WAV, MP3, M4A, MP4, MOV, or WebM file.')
                    blob = media_part.get_payload(decode=True)
                    if not blob or len(blob) > LIMIT: raise ValueError('Upload a nonempty sermon file up to 64 MiB.')
                    with tempfile.NamedTemporaryFile(prefix='echo-intake-',suffix=ext,delete=False) as f:
                        f.write(blob)
                        media = Path(f.name)
                try:
                    with db() as c:
                        c.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)',
                              (jid,title,speaker,url,'queued',STEPS['queued'],time.time(),int(path=='/api/demo')))
                    POOL.submit(work,jid,media,media is not None)
                except Exception:
                    if media: media.unlink(missing_ok=True)
                    raise
                return self.send({'id':jid,'status':'queued'},202)
            return self.send({'error':'Not found.'},404)
        except (ValueError,TypeError):
            return self.send({'error':'Invalid input. Check the required fields and file size.'},400)
        except Exception as exc:
            print('Echo request error:',type(exc).__name__,flush=True)
            return self.send({'error':'Echo could not complete that request.'},500)


if __name__ == '__main__':
    os.umask(0o077)
    if MODE not in {'semantic','offline'}: raise SystemExit('Invalid ECHO_EMBEDDINGS.')
    if PASSWORD and len(PASSWORD) < 10: raise SystemExit('Choose an ECHO_ADMIN_PASSWORD of at least 10 characters.')
    init()
    if KEY and PLAYLIST and INBOX:
        threading.Thread(target=monitor,daemon=True).start()
    print(f'Biblios Echo listening on http://127.0.0.1:{PORT}',flush=True)
    with ThreadingHTTPServer(('127.0.0.1',PORT),Handler) as server:
        try: server.serve_forever()
        except KeyboardInterrupt: pass
