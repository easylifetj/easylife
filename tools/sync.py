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
    try:
        gen_seo(load(SITE, 'products.json') or [], load(SITE, 'cfg.json') or {})
    except Exception as e:
        print('seo failed: %r' % e, file=sys.stderr)
    print('added %d images' % added)


# ---------- SEO / link previews (generated on every apply) ----------
PUB = 'https://easylifetj.github.io/easylife/'   # public address of site/
SHOP = 'Easy Life'
ADDR_RU = 'Душанбе, рынок «Корвон», подвал, вход 3, ряд 6, магазины 12А/12Б'
PHONE = '+992 91 856 56 76'


def h(x):
    return (str(x or '').replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def slug(i):
    return 'p-' + str(i).replace('_', '-')


def price_txt(p):
    if not (p.get('p') or 0) > 0:
        return 'Цена по запросу'
    v = p['p']
    v = int(v) if float(v).is_integer() else v
    return ('$%s' % v) if p.get('u') == '$' else ('%s сомони' % format(v, ',').replace(',', ' '))


def spec_html(txt):
    out = []
    for i, ln in enumerate(str(txt or '').split('\n')):
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith('# '):
            out.append('<h3>%s</h3>' % h(ln[2:]))
        elif i == 0:
            out.append('<p>%s</p>' % h(ln))
        elif ': ' in ln and ln.index(': ') < 40:
            k, v = ln.split(': ', 1)
            out.append('<div class="r"><b>%s</b><span>%s</span></div>' % (h(k), h(v)))
        else:
            out.append('<div class="r">✓ %s</div>' % h(ln))
    return '\n'.join(out)


PAGE = """<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="product">
<meta property="og:site_name" content="Easy Life">
<meta property="og:title" content="{ogt}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
{ogimg}<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{ld}</script>
<script>if(!/bot|crawl|spider|slurp|facebookexternalhit|whatsapp|telegram|vkshare|preview|lighthouse/i.test(navigator.userAgent))location.replace(location.hash.indexOf('#dlv-')===0?'../../?t='+Date.now()+location.hash:location.hash==='#rv'?'../../#rvf-{slug}'.replace('#rvf-p-','#rvf-'):'../../#{slug}')</script>
<style>body{{margin:0;font:16px/1.5 system-ui,sans-serif;color:#1b1d1b}}.w{{max-width:760px;margin:auto;padding:16px}}img{{max-width:100%;height:auto;border-radius:12px}}.pr{{font-size:26px;font-weight:800;color:#1d7a32}}.r{{display:flex;gap:12px;padding:6px 0;border-bottom:1px solid #eee}}.r b{{min-width:40%;font-weight:600}}.btn{{display:inline-block;margin:12px 8px 0 0;padding:12px 20px;border-radius:12px;background:#1d7a32;color:#fff;text-decoration:none;font-weight:600}}.wa{{background:#1b9a4e}}</style>
</head><body><div class="w">
<p><a href="../../">Easy Life — магазин бытовой техники в Душанбе</a></p>
<h1>{name}</h1>
{img}
<p class="pr">{price}</p>
<p><a class="btn" href="../../#{slug}">Купить в магазине</a><a class="btn wa" href="https://wa.me/992918565676?text={wa}">Заказать в WhatsApp</a></p>
{spec}
<h2>Тавсиф</h2>
{spect}
<p>{addr} · {phone} · Бесплатная доставка по Душанбе · Оплата: наличные, Alif, DC</p>
</div></body></html>
"""


def make_card(path, name, price, cat=''):
    """1200x630 share picture for a product without a photo."""
    from PIL import Image, ImageDraw, ImageFont
    fd = os.path.join(ROOT, 'tools', 'fonts')
    W, H = 1200, 630
    im = Image.new('RGB', (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([0, H - 90, W, H], fill=(101, 191, 0))
    try:
        logo = Image.open(os.path.join(SITE, 'logo.png')).convert('RGB')
        logo.thumbnail((300, 120))
        im.paste(logo, (60, 40))
    except Exception:
        pass
    fb = ImageFont.truetype(os.path.join(fd, 'DejaVuSans-Bold.ttf'), 54)
    fr = ImageFont.truetype(os.path.join(fd, 'DejaVuSans.ttf'), 34)
    fp = ImageFont.truetype(os.path.join(fd, 'DejaVuSans-Bold.ttf'), 60)
    words, lines, cur = name.split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=fb) > W - 120 and cur:
            lines.append(cur); cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    lines = lines[:3]
    y = 250
    if cat:
        d.text((60, 192), cat, font=fr, fill=(100, 107, 102))
    for ln in lines:
        d.text((60, y), ln, font=fb, fill=(27, 29, 27)); y += 68
    d.text((60, y + 20), price, font=fp, fill=(29, 122, 50))
    d.text((60, H - 70), 'Easy Life · Душанбе · +992 91 856 56 76 · Доставка бесплатно', font=fr, fill=(20, 32, 10))
    im.save(path, 'JPEG', quality=82)


def gen_seo(prods, cfg):
    import urllib.parse
    pdir = os.path.join(SITE, 'p')
    if os.path.isdir(pdir):
        for name in os.listdir(pdir):
            sub = os.path.join(pdir, name)
            if os.path.isdir(sub):
                for f in os.listdir(sub):
                    os.remove(os.path.join(sub, f))
                os.rmdir(sub)
    os.makedirs(pdir, exist_ok=True)
    urls = [PUB]
    crm = []
    feed = []
    for p in prods:
        if p.get('st') == 'hide' or not p.get('n'):
            continue
        sl = slug(p['id'])
        url = PUB + 'p/' + sl + '/'
        urls.append(url)
        first = (str(p.get('d') or '').split('\n') or [''])[0]
        price = price_txt(p)
        short = first if len(first) <= 150 else first[:150].rsplit(' ', 1)[0].rstrip(',.;:—- ') + '…'
        desc = (short + (' · ' if short else '') + price)[:220]
        img = p.get('i') or (p.get('im') or [''])[0]
        imgabs = (PUB + img) if img and not img.startswith('http') else img
        if not imgabs:
            try:
                os.makedirs(os.path.join(pdir, sl), exist_ok=True)
                make_card(os.path.join(pdir, sl, 'og.jpg'), p['n'], price, p.get('c', ''))
                imgabs = url + 'og.jpg'
            except Exception as e:
                print('card failed %s: %r' % (p['id'], e), file=sys.stderr)
                imgabs = PUB + 'logo.png'
        offer = {'@type': 'Offer', 'url': url,
                 'availability': 'https://schema.org/' + ('PreOrder' if (p.get('st') == 'ord' or p.get('q') == 0) else 'InStock'),
                 'seller': {'@type': 'Organization', 'name': SHOP}}
        if (p.get('p') or 0) > 0:
            offer['price'] = p['p']
            offer['priceCurrency'] = 'USD' if p.get('u') == '$' else 'TJS'
        brand = p['n'].split(' ')
        ld = {'@context': 'https://schema.org', '@type': 'Product', 'name': p['n'],
              'description': first, 'sku': p['id'], 'offers': offer}
        if imgabs:
            ld['image'] = [imgabs]
        if (p.get('p') or 0) > 0 and img:
            try:
                rate = float((cfg or {}).get('rate') or 0)
            except Exception:
                rate = 0
            pr = float(p['p']) * (rate if p.get('u') == '$' and rate else 1)
            if p.get('u') != '$' or rate:
                feed.append({'id': p['id'], 't': p['n'], 'd': (first or p['n'])[:4900], 'l': url, 'i': imgabs,
                             'p': '%.2f TJS' % pr, 'a': 'preorder' if (p.get('st') == 'ord' or p.get('q') == 0) else 'in_stock',
                             'b': brand[0] if brand else '', 'c': p.get('c', '')})
        html = PAGE.format(
            title=h(p['n'] + ' — ' + price + ' | Easy Life Душанбе'),
            desc=h(desc), url=url, ogt=h(p['n'] + ' — ' + price),
            ogimg=('<meta property="og:image" content="%s">\n<meta property="og:image:alt" content="%s">\n' % (h(imgabs), h(p['n']))) if imgabs else '',
            ld=json.dumps(ld, ensure_ascii=False).replace('</', '<\\/'),
            slug=sl, name=h(p['n']),
            img=('<img src="/%s" alt="%s">' % (h(img), h(p['n']))) if img and not img.startswith('http') else '',
            price=h(price),
            wa=urllib.parse.quote('Здравствуйте! Хочу заказать: ' + p['n'] + '\n' + url),
            spec=spec_html(p.get('d')), spect=spec_html(p.get('dt')),
            addr=h(ADDR_RU), phone=h(PHONE))
        os.makedirs(os.path.join(pdir, sl), exist_ok=True)
        with open(os.path.join(pdir, sl, 'index.html'), 'w', encoding='utf-8') as f:
            f.write(html)
        if (p.get('p') or 0) > 0:
            crm.append({'id': p['id'], 'n': p['n'], 'p': p['p'], 'o': p.get('o') or 0,
                        'u': p.get('u'), 'st': p.get('st'), 'q': p.get('q'), 'w': p.get('w') or 0, 'url': url,
                        'im': [PUB + u for u in (p.get('im') or []) if u.startswith('img/')][:10]})
    BR = ['Braun','Philips','Tefal','DeLonghi','Dyson','Bosch','Samsung','LG','Dreame','Moulinex','Panasonic','Eurolux','DUVEL','Rowenta','Kenwood','Xiaomi','Sanford','AOTE','NOVA','Arshia','Bergamo']
    with open(os.path.join(SITE, 'feed.xml'), 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>\n<title>Easy Life — бытовая техника в Душанбе</title>\n<link>%s</link>\n<description>Оригинальная бытовая техника, гарантия до 36 мес., доставка по Душанбе</description>\n' % h(PUB))
        for it in feed:
            b = next((x for x in BR if x.lower() in it['t'].lower()), '')
            f.write('<item><g:id>%s</g:id><title>%s</title><description>%s</description><link>%s</link><g:image_link>%s</g:image_link><g:price>%s</g:price><g:availability>%s</g:availability><g:condition>new</g:condition>%s<g:identifier_exists>no</g:identifier_exists><g:product_type>%s</g:product_type><g:shipping><g:country>TJ</g:country><g:service>Доставка по Душанбе</g:service><g:price>0.00 TJS</g:price></g:shipping></item>\n' % (
                h(it['id']), h(it['t'][:150]), h(it['d']), h(it['l']), h(it['i']), it['p'], it['a'], ('<g:brand>%s</g:brand>' % h(b)) if b else '', h(it['c'])))
        f.write('</channel></rss>\n')
    with open(os.path.join(SITE, 'sitemap.xml'), 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for u in urls:
            f.write('<url><loc>%s</loc></url>\n' % h(u))
        f.write('</urlset>\n')
    with open(os.path.join(SITE, 'robots.txt'), 'w', encoding='utf-8') as f:
        f.write('User-agent: *\nAllow: /\nSitemap: %ssitemap.xml\n' % PUB)
    with open(os.path.join(SITE, 'crm.json'), 'w', encoding='utf-8') as f:
        json.dump({'easylife': 1, 'products': crm}, f, ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(SITE, '404.html'), 'w', encoding='utf-8') as f:
        f.write('<!DOCTYPE html><meta charset="utf-8"><title>Easy Life</title>'
                '<script>var m=location.pathname.match(/\\/p\\/(p-[\\w-]+)/);'
                'location.replace(m?"%s#"+m[1]:"%s")</script><a href="%s">Easy Life</a>\n' % (PUB, PUB, PUB))
    # link preview + description on the main page
    idx = os.path.join(SITE, 'index.html')
    html = open(idx, encoding='utf-8').read()
    if 'property="og:title"' not in html:
        hero = (cfg or {}).get('hero', {}).get('img') if isinstance(cfg, dict) else ''
        ogi = PUB + (hero if hero and not hero.startswith('http') else 'logo.png')
        tags = ('<meta name="description" content="Easy Life — магазин оригинальной бытовой техники в Душанбе: '
                'Braun, Tefal, Philips, Bosch, DeLonghi, Dyson, LG, Samsung, Dreame. Бесплатная доставка, гарантия до 36 месяцев.">\n'
                '<link rel="canonical" href="%s">\n'
                '<meta property="og:type" content="website">\n<meta property="og:site_name" content="Easy Life">\n'
                '<meta property="og:title" content="Easy Life — бытовая техника в Душанбе">\n'
                '<meta property="og:description" content="Оригинальная техника, бесплатная доставка, гарантия до 36 месяцев.">\n'
                '<meta property="og:url" content="%s">\n<meta property="og:image" content="%s">\n'
                '<meta name="twitter:card" content="summary_large_image">\n') % (PUB, PUB, h(ogi))
        html = html.replace('</title>', '</title>\n' + tags, 1)
        with open(idx, 'w', encoding='utf-8') as f:
            f.write(html)
    print('seo: %d product pages' % (len(urls) - 1))


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'need':
        need(sys.argv[2])
    elif len(sys.argv) >= 3 and sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        print(__doc__)
        sys.exit(1)
