#!/usr/bin/env python3
"""Mirror the Easy Life claude.ai artifact into site/ for Netlify.

usage:
  sync.py need  SRC          -> prints the asset ids still missing from site/img (one per line)
  sync.py apply SRC [BLOBS]  -> copies new assets from BLOBS, rewrites JSON, updates site/

SRC holds the artifact's live index.html, products.json, cfg.json, reviews.json.
BLOBS holds files named <id> (raw image bytes, or base64 text of them).
"""
import base64, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, 'site')
IMG = os.path.join(SITE, 'img')
BLOB = re.compile(r'^/_blob/([A-Za-z0-9_-]+)$')
FILES = ('products.json', 'cfg.json', 'reviews.json')
MAGIC = (b'\xff\xd8\xff', b'\x89PNG', b'RIFF', b'GIF8')


def load(src, name):
    p = os.path.join(src, name)
    if not os.path.exists(p):
        return None
    txt = open(p, encoding='utf-8').read()
    try:
        return json.loads(txt)
    except ValueError:
        pass
    # tolerate a wrapper around the JSON (e.g. a tool notice or tags)
    for a, b in (('[', ']'), ('{', '}')):
        i, j = txt.find(a), txt.rfind(b)
        if i >= 0 and j > i:
            try:
                return json.loads(txt[i:j + 1])
            except ValueError:
                continue
    raise SystemExit('cannot parse ' + name)


def blob_ids(obj, out):
    if isinstance(obj, str):
        m = BLOB.match(obj)
        if m:
            out.add(m.group(1))
    elif isinstance(obj, list):
        for x in obj:
            blob_ids(x, out)
    elif isinstance(obj, dict):
        for x in obj.values():
            blob_ids(x, out)
    return out


def have(i):
    return os.path.exists(os.path.join(IMG, 'u_%s.jpg' % i))


def rewrite(obj):
    """/_blob/<id> -> img/u_<id>.jpg; drop images that are still missing."""
    if isinstance(obj, str):
        m = BLOB.match(obj)
        if m:
            return 'img/u_%s.jpg' % m.group(1) if have(m.group(1)) else None
        return obj
    if isinstance(obj, list):
        return [y for y in (rewrite(x) for x in obj) if y is not None]
    if isinstance(obj, dict):
        o = {}
        for k, v in obj.items():
            y = rewrite(v)
            o[k] = '' if y is None else y
        return o
    return obj


def read_blob(path):
    data = open(path, 'rb').read()
    if data.startswith(MAGIC):
        return data
    try:
        txt = data.decode('ascii').strip()
        if txt.startswith('data:'):
            txt = txt.split(',', 1)[1]
        dec = base64.b64decode(txt, validate=False)
        if dec.startswith(MAGIC):
            return dec
    except Exception:
        pass
    return None


def need(src):
    ids = set()
    for n in FILES:
        blob_ids(load(src, n), ids)
    miss = sorted(i for i in ids if not have(i))
    print('\n'.join(miss))
    print('# missing %d of %d' % (len(miss), len(ids)), file=sys.stderr)


def apply(src, blobs=None):
    os.makedirs(IMG, exist_ok=True)
    added = 0
    if blobs and os.path.isdir(blobs):
        for name in os.listdir(blobs):
            i = os.path.splitext(name)[0]
            if not re.fullmatch(r'[A-Za-z0-9_-]+', i) or have(i):
                continue
            data = read_blob(os.path.join(blobs, name))
            if data:
                with open(os.path.join(IMG, 'u_%s.jpg' % i), 'wb') as f:
                    f.write(data)
                added += 1
            else:
                print('skip (not an image): ' + name, file=sys.stderr)
    for n in FILES:
        d = load(src, n)
        if d is None:
            continue
        d = rewrite(d)
        if n == 'products.json':
            for p in d:
                im = p.get('im') or ([p['i']] if p.get('i') else [])
                p['im'] = [u for u in im if u]
                p['i'] = p['im'][0] if p['im'] else ''
        with open(os.path.join(SITE, n), 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
    idx = os.path.join(src, 'index.html')
    if os.path.exists(idx):
        html = open(idx, encoding='utf-8').read()
        i, j = html.find('<!DOCTYPE'), html.rfind('</html>')
        if i >= 0 and j > i and 'Easy Life' in html:
            with open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8') as f:
                f.write(html[i:j + 7] + '\n')
        else:
            print('index.html looks wrong, kept the old one', file=sys.stderr)
    print('added %d images' % added)


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'need':
        need(sys.argv[2])
    elif len(sys.argv) >= 3 and sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        print(__doc__)
        sys.exit(1)
