# Junta las noticias recientes (en español) del Nasdaq, el oro y el bitcoin desde Google Noticias
# y las guarda en data/noticias.json para que la web las muestre en su carrusel.
# Solo usa la biblioteca estándar de Python. Uso: python noticias.py data/noticias.json
import email.utils, json, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

ASSETS = [   # (id del activo en la web, búsqueda en Google Noticias, palabras que debe tener el titular)
    ('nasdaq', '(Nasdaq OR "Wall Street") (bolsa OR acciones OR índice OR mercados) when:1d',
     r'nasdaq|wall street|s&p ?500|dow jones|tecnológicas'),
    ('gold',   '("precio del oro" OR "onza de oro" OR "el oro y la plata" OR "metales preciosos" OR XAU) when:1d',
     r'\boro\b|xau|metales preciosos'),
    ('btc',    '(bitcoin OR BTC) when:1d',
     r'bitcoin|\bbtc\b|cripto'),
]
PER_ASSET = 6          # noticias por activo
MAX_AGE_H = 36         # descarta las más antiguas
BLOCK_SOURCES = {'imdb', 'facebook', 'youtube', 'instagram', 'x', 'twitter', 'tiktok', 'linkedin', 'threads', 'reddit'}
BLOCK_TITLES = re.compile(r'gráfico de|acciones diluidas|en circulación|rentabilidades estacionales|'
                          r'\b(nasdaq|nyse|amex|otc):[a-z]|ratio de|dividendos? de .* \(|\bETF\b.*\(|'
                          r'oro negro|medalla|cuál es su precio|la cotización al \d', re.I)

def fetch(query):
    url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode(
        {'q': query, 'hl': 'es', 'gl': 'ES', 'ceid': 'ES:es'})
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (news-bot)'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return ET.fromstring(r.read()).findall('./channel/item')
        except Exception as e:   # reintenta un par de veces si Google tarda o falla
            if attempt == 2:
                raise
            time.sleep(5)

def clean(item):
    title, source = (item.findtext('title') or '').strip(), (item.findtext('source') or '').strip()
    if source and title.endswith(' - ' + source):   # Google añade " - Medio" al final del titular
        title = title[: -len(source) - 3].strip()
    title = re.sub(r'^[^\w¿¡«"\'(]+', '', title)   # quita emojis o símbolos del principio
    when = email.utils.parsedate_to_datetime(item.findtext('pubDate'))
    return {'title': title, 'source': source, 'link': (item.findtext('link') or '').strip(),
            'time': when.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), '_ts': when.timestamp()}

def key(title):   # para detectar el mismo titular publicado por varios medios
    return re.sub(r'[^a-z0-9áéíóúñü]+', ' ', title.lower())[:60]

def main(out):
    now, seen, items = time.time(), set(), []
    for asset, query, must in ASSETS:
        got = []
        for it in fetch(query):
            n = clean(it)
            if (not n['title'] or not n['link'].startswith('https://') or n['source'].lower() in BLOCK_SOURCES
                    or BLOCK_TITLES.search(n['title']) or not re.search(must, n['title'], re.I) or now - n['_ts'] > MAX_AGE_H * 3600 or key(n['title']) in seen):
                continue
            if sum(g['source'] == n['source'] for g in got) >= 2:   # como mucho 2 por medio, para variar
                continue
            seen.add(key(n['title']))
            got.append(dict(n, asset=asset))
        got.sort(key=lambda n: -n['_ts'])
        items += got[:PER_ASSET]
    if len(items) < 3:
        sys.exit('Muy pocas noticias: no se actualiza el archivo')
    items.sort(key=lambda n: -n['_ts'])
    for n in items:
        del n['_ts']
    try:   # no reescribe el archivo si las noticias son las mismas (evita commits vacíos)
        if json.load(open(out, encoding='utf-8')).get('items') == items:
            print('Sin cambios en las noticias')
            return
    except (OSError, ValueError):
        pass
    data = {'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'source': 'Google Noticias', 'items': items}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f'{len(items)} noticias guardadas')

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data/noticias.json')
