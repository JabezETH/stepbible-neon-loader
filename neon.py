"""Tiny client for Neon's HTTPS SQL endpoint (no driver needed)."""
import json, os, ssl, time, urllib.request, urllib.parse

URL = os.environ.get('NEON_DATABASE_URL', '').strip()
if not URL:
    raise SystemExit('Set NEON_DATABASE_URL to your Neon connection string (postgresql://user:password@host/db?sslmode=require)')
_host = urllib.parse.urlparse(URL).hostname
ENDPOINT = 'https://api.' + _host.split('.', 1)[1] + '/sql'
_ctx = ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE'))


def _post(body):
    data = json.dumps(body).encode()
    for attempt in range(5):
        req = urllib.request.Request(ENDPOINT, data=data, method='POST', headers={
            'Content-Type': 'application/json',
            'Neon-Connection-String': URL,
            'Neon-Raw-Text-Output': 'true',
            'Neon-Array-Mode': 'true',
        })
        try:
            with urllib.request.urlopen(req, context=_ctx, timeout=300) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors='replace')
            if e.code >= 500 and attempt < 4:
                time.sleep(2 ** attempt); continue
            raise RuntimeError(f'HTTP {e.code}: {msg[:2000]}')
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt < 4:
                time.sleep(2 ** attempt); continue
            raise


def query(sql, params=None):
    return _post({'query': sql, 'params': params or []})


def transaction(statements):
    """statements: list of (sql, params)."""
    return _post({'queries': [{'query': q, 'params': p or []} for q, p in statements]})
