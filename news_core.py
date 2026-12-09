import urllib.request as u
from urllib.parse import urlparse, urljoin
from datetime import datetime
from difflib import SequenceMatcher
from html.parser import HTMLParser
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
import json, logging, threading, time, html, re, io, os
from pathlib import Path
import urllib.error
from PIL import Image
NIEUWS_INTERVAL = 20
# Tijd tussen automatische nieuwsverversingen, in seconden.
VERVERS_INTERVAL = 60
# Een artikel mag automatisch pas na vijf minuten terugkomen.
MIN_HERHAALTIJD = 300
# Beginvolume van de radio (0–100).
RADIO_VOLUME = 50

# Internetstreams per zender; FM-frequenties zijn niet nodig voor VLC.
RADIO_STATIONS = {'NPO Radio 1': 'https://icecast.omroep.nl/radio1-bb-mp3',
    'NPO Radio 2': 'https://icecast.omroep.nl/radio2-bb-mp3',
    'NPO 3FM': 'https://icecast.omroep.nl/3fm-bb-mp3',
    'NPO Klassiek': 'https://icecast.omroep.nl/radio4-bb-mp3',
    'Radio 538': 'https://playerservices.streamtheworld.com/api/livestream-redirect/RADIO538.mp3',
    'Sky Radio Christmas': 'https://playerservices.streamtheworld.com/api/livestream-redirect/SRGSTR08.mp3',
    'Sky Radio': 'https://playerservices.streamtheworld.com/api/livestream-redirect/SKYRADIO.mp3',
    'Qmusic': 'https://icecast-qmusicnl-cdp.triple-it.nl/Qmusic_nl_live_96.mp3',
    'Radio Veronica': 'https://stream.radioveronica.nl/veronica/mp3',
    'Radio 10': 'https://playerservices.streamtheworld.com/api/livestream-redirect/RADIO10.mp3',
    '100% NL': 'https://stream.100p.nl/100pctnl.mp3',
    'BNR Nieuwsradio': 'https://stream.bnr.nl/bnr_mp3_128_20',
    'Omroep Brabant': 'https://d3slqp9xhts6qb.cloudfront.net/icecast/omroepbrabant/mp3hq'}

# Weer voor het centrum van Breda; geen persoonlijke locatie nodig.
WEER_INTERVAL = 900  # 15 minuten tussen geslaagde aanvragen.
WEER_RETRY = 60      # Bij een storing na één minuut opnieuw proberen.
WEER_URL = (
    'https://api.open-meteo.com/v1/forecast?latitude=51.59&longitude=4.78'
    '&current=temperature_2m,weather_code,is_day'
    '&daily=temperature_2m_min,temperature_2m_max,weather_code'
    '&timezone=Europe%2FAmsterdam&forecast_days=3'
)
# Basisadres van de NOS RSS-feeds.
BASE = 'https://feeds.nos.nl/'
# Links: rubriek in het menu. Rechts: de naam van de RSS-feed.
FEEDS = {
    'Algemeen': 'nosnieuwsalgemeen',
    'Binnenland': 'nosnieuwsbinnenland',
    'Buitenland': 'nosnieuwsbuitenland',
    'Politiek': 'nosnieuwspolitiek',
    'Economie': 'nosnieuwseconomie',
    'Tech': 'nosnieuwstech',
    'Cultuur & media': 'nosnieuwscultuurenmedia',
    'Opmerkelijk': 'nosnieuwsopmerkelijk',
    'Sport': 'nossportalgemeen',
    'Voetbal': 'nosvoetbal',
    'Formule 1': 'nossportformule1',
    'Wielrennen': 'nossportwielrennen',
    'Schaatsen': 'nossportschaatsen',
    'Tennis': 'nossporttennis',
}


# Download gegevens van een internetadres. Na acht seconden stopt een mislukte aanvraag.


# ========================================================================
# HOOFDSTUK 03 — REGULIER NIEUWS DOWNLOADEN EN VOORBEREIDEN
# ========================================================================

def get(url, timeout=8):
    with u.urlopen(u.Request(url, headers={'User-Agent': 'Mozilla/5.0 NOS RSS reader'}), timeout=timeout) as r:
        return r.read()


# Verwijder HTML-opmaak uit de tekst van een nieuwsbericht.
def clean(s):
    return html.unescape(re.sub('<[^>]+>', '', s or '')).strip()


# Lees één RSS-rubriek uit. Bewaar per artikel de kop, tekst, foto, link en publicatietijd.
def load_feed(pair):
    cat, slug = pair
    out = []
    try:
        root = ET.fromstring(get(slug if slug.startswith("https://") else BASE + slug))
        for e in root.findall('.//item'):
            pic = ''
            best_width = -1
            for n in e.iter():
                if n.tag.split('}')[-1] in ('thumbnail', 'content', 'enclosure') and n.get('url') and (n.get('type', '').startswith('image') or n.get('medium') == 'image' or n.tag.split('}')[-1] == 'thumbnail'):
                    # Kies de grootste beschikbare RSS-afbeelding.
                    try:
                        width = int(n.get('width', '0'))
                    except ValueError:
                        width = 0
                    if width > best_width:
                        pic = n.get('url')
                        best_width = width
            try:
                stamp = parsedate_to_datetime(e.findtext('pubDate')).timestamp()
            except Exception:
                stamp = 0
            out.append(dict(title=clean(e.findtext('title')), desc=clean(e.findtext('description')), link=e.findtext('link') or '', pic=pic, cat=cat, source='NU.nl' if cat == 'NU.nl' else 'Omroep Brabant' if cat == 'Omroep Brabant' else 'NOS', stamp=stamp))
        return (cat, out, True)
    except Exception:
        logging.exception("RSS-feed mislukt: %s", cat)
        return (cat, [], False)


# Vergelijk betekenisdragende woorden naast de letterlijke nieuwskop.
# Dit is een voorzichtige tekstheuristiek, geen AI-beoordeling.
# Lees de openbare vaknieuwspagina's en de metadata van individuele artikelen.
class WeighingParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.meta = {}
        self.parts = []
        self.images = []
        self.h2 = []
        self.in_h2 = False
        self.in_p = False
        self.paragraphs = []
        self.paragraph = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'a':
            link = urljoin('https://weighingreview.com/', a.get('href',''))
            u = urlparse(link)
            if u.hostname in ('weighingreview.com','www.weighingreview.com') and u.path.startswith('/article/'):
                self.links.append('https://weighingreview.com'+u.path.rstrip('/'))
        if tag == 'meta':
            self.meta[a.get('property') or a.get('name') or a.get('itemprop','')] = a.get('content','')
        if tag == 'h2': self.in_h2 = True
        if tag == 'p': self.in_p = True; self.paragraph = []
        if tag == 'img': self.images.append((len(self.parts), a.get('alt',''), a.get('data-src') or a.get('src','')))
    def handle_endtag(self, tag):
        if tag == 'h2': self.in_h2 = False
        if tag == 'p' and self.in_p:
            self.paragraphs.append(' '.join(self.paragraph)); self.in_p = False
    def handle_data(self, data):
        if data.strip():
            self.parts.append(data.strip())
            if self.in_h2: self.h2.append(data.strip())
            if self.in_p: self.paragraph.append(data.strip())


def weighing_article(link):
    try:
        p = WeighingParser()
        p.feed(get(link, 12).decode('utf-8','replace'))
        text = ' '.join(p.parts)
        title = p.meta.get('og:title') or (p.h2[0] if p.h2 else '')
        title = title.split(' | Weighing Review')[0].strip()
        match = re.search(r'Posted on\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})', text)
        if not title or not match: return None
        stamp = None
        for fmt in ('%b %d, %Y','%B %d, %Y'):
            try: stamp = datetime.strptime(match.group(1),fmt).timestamp(); break
            except ValueError: pass
        if stamp is None: return None
        if re.search(r'\b(job vacancy|we are hiring|network stability|email service)\b',title,re.I): return None
        pic = p.meta.get('og:image','')
        # Gebruik alleen een afbeelding waarvan het alt-veld bij de artikelkop past.
        for _, alt, src in p.images:
            if src and alt and SequenceMatcher(None,alt.lower(),title.lower()).ratio() > .85:
                pic = src; break
        pic = urljoin(link,pic) if pic else ''
        desc = p.meta.get('og:description') or p.meta.get('description') or ''
        if not desc or desc.lower().startswith('weighing review portal'):
            desc = ' '.join(x for x in p.paragraphs if len(x)>65 and 'newsletter' not in x.lower() and 'weighing review portal' not in x.lower() and 'marketplace' not in x.lower())
        return dict(title=title,desc=clean(desc),link=link,pic=pic,cat='Weighing Review',source='Weighing Review',stamp=stamp)
    except Exception:
        logging.exception('Weighing Review artikel: %s',link)
        return None


def weighing_feed():
    from concurrent.futures import ThreadPoolExecutor
    links = []
    for url in ('https://weighingreview.com/','https://weighingreview.com/?page=2'):
        p = WeighingParser()
        try: p.feed(get(url,12).decode('utf-8','replace'))
        except Exception:
            if not links: raise
            break
        links.extend(p.links)
    links = list(dict.fromkeys(links))[:30]
    if not links: raise ValueError('Geen artikellinks gevonden')
    with ThreadPoolExecutor(max_workers=4) as ex:
        items = [a for a in ex.map(weighing_article,links) if a]
    if not items: raise ValueError('Geen artikelen met publicatiedatum gevonden')
    return sorted(items,key=lambda a:a['stamp'],reverse=True)


def same_story(a, b):
    stop = set('de het een van in op voor met en te tot dat die is wil bij na om aan over tegen'.split())
    def words(text):
        return set(re.findall(r"[\w]+", text.lower())) - stop
    x, y = words(a['title']), words(b['title'])
    overlap = len(x & y)
    return (SequenceMatcher(None, a['title'].lower(), b['title'].lower()).ratio() >= 0.78
            or (overlap >= 4 and overlap / max(1, min(len(x), len(y))) >= 0.60))


# Zoek indien nodig de officiële grotere voorbeeldfoto op de artikelpagina.
class PreviewParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.url = ''

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'meta' and values.get('property') == 'og:image':
            self.url = values.get('content', '')


def article_photo(article):
    image = Image.open(io.BytesIO(get(article['pic']))).convert('RGB')
    if image.width < 850 and article.get('link', '').startswith('https://'):
        try:
            parser = PreviewParser()
            parser.feed(get(article['link']).decode('utf-8', errors='replace'))
            url = urljoin(article['link'], parser.url) if parser.url else ''
            if url.startswith('https://') and url != article['pic']:
                candidate = Image.open(io.BytesIO(get(url))).convert('RGB')
                if candidate.width * candidate.height > image.width * image.height:
                    image = candidate
        except Exception:
            logging.debug('Grotere foto niet beschikbaar', exc_info=True)
    return image


# Maak de tekst kort genoeg voor het scherm. Gebruik waar mogelijk hele zinnen.
def summary(text):
    text = ' '.join(text.split())
    sentences = re.split('(?<=[.!?])\\s+', text)
    out = []
    for sentence in sentences:
        if len(' '.join(out + [sentence])) > 360:
            break
        out.append(sentence)
    return ' '.join(out) if out else text if len(text) <= 360 else text[:355].rsplit(' ', 1)[0] + '…'



# ========================================================================
# HOOFDSTUK 04 — LINKEDIN: OPENBARE BERICHTEN EN AFBEELDINGEN OPHALEN
# ========================================================================

# Verzamelt openbare JSON-LD-gegevens en zichtbare berichttekst uit HTML.
class Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.current = None
        self.posts = []
        self.capture = None
        self.depth = 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'script' and a.get('type') == 'application/ld+json':
            self.current = ''
        if self.capture is not None and tag not in ('br','img','input','hr','meta','link','source','wbr'):
            self.depth += 1
        if self.capture is None and tag in ('div','p','span') and 'feed-shared-update-v2__commentary' in (a.get('class') or ''):
            self.capture = ''
            self.depth = 1
    def handle_data(self, data):
        if self.current is not None:
            self.current += data
        if self.capture is not None:
            self.capture += data + ' '
    def handle_endtag(self, tag):
        if tag == 'script' and self.current is not None:
            self.scripts.append(self.current)
            self.current = None
        if self.capture is not None and tag not in ('br','img','input','hr','meta','link','source','wbr'):
            self.depth -= 1
            if self.depth == 0:
                body = ' '.join(self.capture.split())
                if body:
                    self.posts.append({'tekst':body,'datum':'Onbekend','foto':'Niet gevonden','link':''})
                self.capture = None

# Doorzoekt geneste gegevens en selecteert velden van echte berichten.
def extract(obj, posts):
    if isinstance(obj, list):
        for item in obj:
            extract(item, posts)
    elif isinstance(obj, dict):
        types = obj.get('@type') or []
        if isinstance(types, str):
            types = [types]
        if isinstance(types, list) and any(t in ('SocialMediaPosting','BlogPosting','NewsArticle','Article') for t in types):
            body = obj.get('articleBody') or obj.get('text') or obj.get('description')
            if isinstance(body, str) and body.strip():
                photo = obj.get('image') or obj.get('thumbnailUrl')
                if isinstance(photo,list):
                    photo = photo[0] if photo else None
                if isinstance(photo,dict):
                    photo = photo.get('url') or photo.get('contentUrl')
                posts.append({'tekst':body,'datum':str(obj.get('datePublished') or 'Onbekend'),'foto':str(photo or 'Niet gevonden'),'link':str(obj.get('url') or '')})
        for value in obj.values():
            if isinstance(value,(dict,list)):
                extract(value,posts)

# Zoek uitsluitend berichtmedia, niet de bedrijfslogo's of profielfoto's.
class PhotoParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for key in ('src','data-src','data-delayed-url','content','href','srcset','data-srcset'):
            value = a.get(key) or ''
            for url in re.findall(r'https://[^\s,<>"\']+', value):
                self.add(url)
    def add(self, url):
        url = html.unescape(url).rstrip(';,')
        u = urlparse(url)
        if u.hostname != 'media.licdn.com' or not u.path.startswith('/dms/image/'):
            return
        if not re.search(r'feedshare|document-cover|document-page|article-cover', u.path, re.I):
            return
        if url not in self.urls:
            self.urls.append(url)

# Opent de afzonderlijke berichtpagina en verzamelt mogelijke berichtfoto’s.
def find_photos(post):
    parser = PhotoParser()
    link = post.get('link','')
    if urlparse(link).hostname not in ('nl.linkedin.com','www.linkedin.com','linkedin.com'):
        return
    try:
        req = urllib.request.Request(link, headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'})
        with urllib.request.urlopen(req,timeout=12) as response:
            raw = response.read(5_000_000).decode('utf-8','replace')
            post['foto_http'] = response.status
        parser.feed(raw)
        # Ook publiek ingebedde URL's in scripts onderzoeken.
        decoded = html.unescape(raw).replace(r'\u0026','&').replace(r'\/','/')
        for url in re.findall(r'https://media\.licdn\.com/[^\s<>"\']+', decoded):
            parser.add(url)
        post['fotos'] = parser.urls[:20]
        if parser.urls:
            post['foto'] = parser.urls[0]
        post['foto_status'] = f'{len(parser.urls)} mogelijke berichtfoto(s)'
    except Exception as exc:
        post['foto_status'] = str(exc)

# Koppel media aan het bericht; documentpagina's zijn ook afbeeldingen.
def scoped_photos(post):
    link = post.get('link', '')
    match = re.search(r'(?:activity-|activity:|ugcPost:)(\d+)', link)
    if not match:
        return
    ident = match.group(1)
    post['fotos'] = []
    post['foto'] = 'Niet gevonden'
    try:
        raw = get(link).decode('utf-8', 'replace')
        parser = PhotoParser()
        # Verzamel media binnen de eigen berichtcontainer.
        class Scoped(HTMLParser):
            def __init__(self):
                super().__init__()
                self.stack = []
            def handle_starttag(self, tag, attrs):
                a = dict(attrs)
                active = self.stack[-1][1] if self.stack else False
                ids = ' '.join(a.get(k) or '' for k in ('data-urn','data-id','data-activity-urn','id'))
                if tag in ('article','div') and ident in ids:
                    active = True
                elif re.search(r'(?:activity:|ugcPost:)\d+', ids):
                    active = False
                if active:
                    parser.handle_starttag(tag, attrs)
                if tag not in ('img','br','hr','input','meta','link','source','wbr','area','embed','param','col','base','track'):
                    self.stack.append((tag, active))
            def handle_endtag(self, tag):
                for i in range(len(self.stack)-1,-1,-1):
                    if self.stack[i][0] == tag:
                        del self.stack[i:]
                        break
        Scoped().feed(raw)
        structured = Parser()
        structured.feed(raw)
        candidates = []
        for block in structured.scripts:
            try:
                extract(json.loads(block), candidates)
            except (ValueError, TypeError, RecursionError):
                pass
        for candidate in candidates:
            if ident in candidate.get('link',''):
                parser.add(candidate.get('foto',''))
        # Documentcarrousels staan soms buiten de berichtcontainer in scripts.
        # Gebruik alleen een unieke documentgroep op een individuele berichtpagina.
        decoded = html.unescape(raw).replace(r'\u0026','&').replace(r'\/','/')
        all_media = PhotoParser()
        for url in re.findall(r'https://media\.licdn\.com/[^\s<>"\']+', decoded):
            all_media.add(url)
        def document_key(url):
            m = re.search(r'(?:document-cover|document-page)[^/]*/([^/]+)/(\d+)(?:/|$)', urlparse(url).path, re.I)
            return (m.group(1), int(m.group(2))) if m else None
        groups = {}
        for url in all_media.urls:
            key = document_key(url)
            if key:
                groups.setdefault(key[0], {}).setdefault(key[1], url)
        own_groups = {document_key(u)[0] for u in parser.urls if document_key(u)}
        if not own_groups and len(groups) == 1 and ident in raw and not parser.urls:
            own_groups = set(groups)
        if len(own_groups) == 1:
            pages = groups.get(next(iter(own_groups)), {})
            for n in sorted(pages):
                parser.add(pages[n])
        # Vermijd aanbevolen artikelen en dubbele resoluties van dezelfde pagina.
        urls = []
        seen = set()
        for url in parser.urls:
            if 'article-cover' in urlparse(url).path.lower():
                continue
            key = document_key(url) or urlparse(url).path
            if key not in seen:
                seen.add(key)
                urls.append(url)
        if urls and all(document_key(u) for u in urls):
            urls.sort(key=lambda u: document_key(u)[1])
        post['fotos'] = urls[:20]
        if urls:
            post['foto'] = urls[0]
        logging.info('LinkedIn media %s: %s gekoppelde media, %s documentgroepen', ident, len(urls), len(groups))
    except Exception:
        logging.exception('LinkedIn media ophalen mislukt: %s', ident)


# Voert een openbare accountaanvraag uit en geeft berichten plus status terug.
def check(name,url,photos=True):
    result = {'platform':name,'url':url,'status':'','posts':[]}
    try:
        req = urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36','Accept':'text/html,application/xhtml+xml','Accept-Language':'nl,en;q=0.8'})
        with urllib.request.urlopen(req,timeout=18) as response:
            result['http'] = response.status
            result['eind_url'] = response.geturl()
            raw = response.read(5_000_000).decode('utf-8','replace')
        parser = Parser()
        parser.feed(raw)
        parser.close()
        result['html_lengte'] = len(raw)
        result['json_ld_blokken'] = len(parser.scripts)
        posts = parser.posts if name == 'LinkedIn' else []
        for script in parser.scripts:
            try:
                extract(json.loads(script),posts)
            except (ValueError,TypeError,RecursionError):
                pass
        unique = {}
        for post in posts:
            unique.setdefault(' '.join(post['tekst'].split()).lower(),post)
        result['posts'] = list(unique.values())[:30]
        if name == 'LinkedIn' and photos:
            for post in result['posts'][:10]:
                find_photos(post)
        if result['posts']:
            result['status'] = f"{len(result['posts'])} mogelijke berichten gevonden"
        elif re.search(r'login|checkpoint|authwall|challenge',result['eind_url'],re.I):
            result['status'] = 'Login of toegangscontrole vereist'
        else:
            result['status'] = 'Pagina bereikbaar, geen uitleesbare berichten (mogelijk login, JavaScript of blokkade)'
    except urllib.error.HTTPError as e:
        result['status'] = f'HTTP {e.code}: toegang geweigerd of pagina niet beschikbaar'
    except Exception as e:
        result['status'] = f'Fout: {type(e).__name__}: {e}'
    return result


# Zet openbare LinkedIn-berichten om naar het nieuwsformaat.
def linkedin_feed(url, days, competitor=False):
    result = check('LinkedIn', url.rstrip('/') + '/posts/?feedView=all', photos=False) if competitor else check('LinkedIn', url)
    if competitor and not any(p.get('link') and p.get('datum') != 'Onbekend' for p in result['posts']):
        result = check('LinkedIn', url, photos=False)
    out = []
    for post in result['posts']:
        try:
            stamp = datetime.fromisoformat(post['datum'].replace('Z', '+00:00')).timestamp()
            if not 0 <= time.time()-stamp <= days*86400:
                continue
            link = post['link']
            if not link or urlparse(link).hostname not in ('www.linkedin.com','nl.linkedin.com','linkedin.com'):
                continue
            text = re.sub(r'https?://\S+|#\w+', '', post['tekst']).strip()
            title = text.splitlines()[0].strip()
            title = title if len(title)<=110 else title[:107].rsplit(' ',1)[0]+'…'
            if competitor:
                scoped_photos(post)
            elif not post.get('fotos') or any('document-cover' in u for u in post.get('fotos', [])):
                previous = dict(post)
                scoped_photos(post)
                if not post.get('fotos'):
                    post.update(previous)
            photos = [x for x in post.get('fotos', []) if urlparse(x).hostname == 'media.licdn.com' and urlparse(x).path.startswith('/dms/image/')]
            out.append(dict(title=title, desc=text, link=link, pic=photos[0] if photos else '', photos=photos, cat='LinkedIn', source='LinkedIn | '+urlparse(url).path.strip('/').split('/')[-1].replace('-', ' '), stamp=stamp))
        except (ValueError, KeyError, IndexError):
            continue
    return out, result['status']


# ========================================================================
# HOOFDSTUK 04B — MARKT EN CONCURRENTEN: OPENBARE NIEUWSBRONNEN
# ========================================================================
# Twintig bronnen met berichten in V3; vier aanvullende kandidaten worden live getest.
MARKT_BRONNEN = {'Pfister Weegtechniek': 'https://www.linkedin.com/company/pfisterweegtechniek/',
 'Mettler Toledo': 'https://www.linkedin.com/company/mettlertoledo/',
 'Minebea Intec': 'https://www.linkedin.com/company/minebea-intec/',
 'Rice Lake Europe': 'https://www.linkedin.com/company/rice-lake-weighing-systems/',
 'LRE Solutions': 'https://www.linkedin.com/company/lre-solutions/',
 'Servo Berkel Prior': 'https://www.linkedin.com/company/servo-berkel-prior/',
 'AB Weegtechniek': 'https://www.linkedin.com/company/ab-weegtechniek/',
 'BWT Weegtechniek': 'https://www.linkedin.com/company/bwt-weegtechniek/',
 'Dosco': 'https://www.linkedin.com/company/dosco/',
 'Stimag': 'https://www.linkedin.com/company/stimag/',
 'Henk Maas': 'https://www.linkedin.com/company/henk-maas-weegschalen/',
 'MJservice': 'https://www.linkedin.com/company/mjservice/',
 'Command Alkon': 'https://www.linkedin.com/company/command-alkon/',
 'Digitaal Rijden': 'https://www.linkedin.com/company/digitaal-rijden/',
 'Soluso': 'https://www.linkedin.com/company/soluso/',
 'Welvaarts': 'https://www.linkedin.com/company/welvaarts-weegsystemen/',
 'Jesma': 'https://www.linkedin.com/company/jesma-weighing-solutions/',
 'KSE Process Technology': 'https://www.linkedin.com/company/kse-process-technology/',
 'Bizerba Nederland': 'https://www.linkedin.com/company/bizerba-nederland-bv/',
 'Siemens Nederland': 'https://www.linkedin.com/company/siemens/',
 'PENKO Engineering': 'https://www.linkedin.com/company/penko-engineering/',
 'RAVAS': 'https://www.linkedin.com/company/ravas-mobile-weighing/',
 'Laurijsen Weegautomaten': 'https://nl.linkedin.com/company/laurijsen-weegautomaten-dongen-bv',
 'Veeken Weegoplossingen': 'https://nl.linkedin.com/company/veeken-weeg-oplossingen'}

# Accepteer uitsluitend openbare LinkedIn-bedrijfspagina's.
def markt_url(url):
    u = urlparse(url)
    return u.scheme == 'https' and u.hostname in ('www.linkedin.com','nl.linkedin.com','linkedin.com') and bool(re.fullmatch(r'/company/[^/]+/?',u.path))

# Nederlands en Engels: filter op concrete weegtechniek en marktontwikkelingen.
def markt_relevant(text):
    text = text.casefold()
    if re.search(r'vacature|solliciteer|hiring|career move|job opening|sponsoring|sponsorship|thanksgiving|fijne feestdagen|merry christmas|personeelsuitje',text):
        return False
    return bool(re.search(r'weegbrug|weegtechn|weegschaal|weegsystem|weeginstall|weging|doseer|afvul|siloweg|load[ -]?cells?|weigh(?:ing|bridge|er|scale)|truck scale|checkweigh|belt scale|batching|cloudweigh|omnidrive|milieustraat|toegangscontrole|weighing|weighing automation|palletweger|gewicht|gravimetric|dosing|filling system|erp.integr|metal detection|product inspection',text))

# Hergebruik exact dezelfde LinkedIn-foto- en berichtfunctie als Precia Molen.
# Pas uitsluitend de commerciële selectie en de bronvermelding aan.
def markt_feed(name, url, days):
    if not markt_url(url):
        return [], name + ': ongeldige LinkedIn-URL'
    posts, status = linkedin_feed(url, days, competitor=True)
    out = []
    seen = set()
    for post in posts:
        if not markt_relevant(post['desc']):
            continue
        link = post['link'].split('?')[0].split('#')[0]
        if link in seen:
            continue
        seen.add(link)
        out.append(dict(post, link=link, cat='Concurrenten', source=name))
    out.sort(key=lambda a: a['stamp'], reverse=True)
    return out[:3], f'{name}: {len(out[:3])}/{len(posts)} geschikt | {status}'

# ========================================================================
# HOOFDSTUK 05 — APPLICATIE: OPBOUW VAN VENSTER EN INSTELLINGEN
# ========================================================================

# V6.26: Instagram via Instaloader, zonder login, met lokale fotocache.
def instagram_account(url):
    p = urlparse(url)
    name = p.path.strip('/').lower()
    return name if p.scheme == 'https' and p.hostname in ('instagram.com','www.instagram.com') and re.fullmatch(r'[a-z0-9_.]+',name) and name not in ('p','reel','accounts','explore') else ''


def instagram_feed(url, days):
    account = instagram_account(url)
    if not account:
        return [], 'Ongeldige Instagram-URL'
    try:
        import instaloader
    except ImportError:
        return [], 'Installeer instaloader: py -m pip install instaloader'
    loader = instaloader.Instaloader(quiet=True, max_connection_attempts=1, request_timeout=20)
    profile = instaloader.Profile.from_username(loader.context, account)
    folder = Path(os.environ.get("NEWSROOM_DATA", str(Path.home()))) / "instagram_photos"
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    from itertools import islice
    for post in islice(profile.get_posts(), 12):
        stamp = post.date_utc.replace(tzinfo=__import__('datetime').timezone.utc).timestamp()
        if not 0 <= time.time()-stamp <= days*86400:
            continue
        text = post.caption or ''
        urls = [n.display_url for n in post.get_sidecar_nodes()] if post.typename == 'GraphSidecar' else [post.url]
        photos = []
        for i, photo_url in enumerate(urls):
            target = folder / (post.shortcode + '_' + str(i) + '.jpg')
            try:
                if not target.exists():
                    data = get(photo_url, 20)
                    im = Image.open(io.BytesIO(data)).convert('RGB')
                    im.save(target, 'JPEG', quality=92)
                photos.append(target.as_uri())
            except Exception:
                logging.exception('Instagram foto ophalen mislukt')
        if not photos and not text:
            continue
        title = ' '.join(text.split())[:110] or 'Instagram-bericht van ' + account
        out.append(dict(title=title, desc=text, link='https://www.instagram.com/p/'+post.shortcode+'/', pic=photos[0] if photos else '', photos=photos, cat='Instagram', source='Instagram | '+account, stamp=stamp))
    return out, account+': '+str(len(out))+' berichten (Instaloader)'


WEB_PAGE = '<!doctype html><html lang="nl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LIVE Newsroom</title><style>*{box-sizing:border-box}body{margin:0;background:#101923;color:white;font:18px Segoe UI,Arial;display:flex;flex-direction:column;min-height:100vh}header{display:flex;align-items:center;justify-content:space-between;padding:20px 3%;gap:20px}header img{width:auto;height:80px;max-width:min(400px,35vw);object-fit:contain}#radioControls{display:flex;align-items:center;gap:8px;font-size:13px;flex-wrap:wrap}#radioControls button{background:#293b4c;color:white;border:0;padding:8px;cursor:pointer}#radioControls select{background:#293b4c;color:white;border:1px solid #536474;padding:6px;max-width:220px}#radioControls input{width:85px}#meta{color:#e52b49;font-weight:bold;margin:10px 3%}main{display:grid;grid-template-columns:3fr 2fr;gap:24px;padding:10px 3%;flex:1}#pic{width:100%;height:65vh;object-fit:contain;background:#0b121a}h1{font-size:clamp(24px,3vw,48px);margin-top:0}p{font-size:clamp(18px,2vw,28px);white-space:pre-wrap}#qr{width:100px;height:100px;float:right}#next{color:#aabaca;font-size:16px}footer{background:#c8102e;display:flex;overflow:hidden;height:65px;align-items:center}footer b{background:#980b24;padding:20px;white-space:nowrap;z-index:1}#ticker{white-space:nowrap;animation:move 18s linear infinite;padding-left:100%;font-size:24px}@keyframes move{to{transform:translateX(-100%)}}#status{color:#aabaca;font-size:14px}a{color:white}@media(max-width:700px){main{grid-template-columns:1fr;gap:8px}#pic{height:32vh}header{flex-wrap:wrap;padding:10px;gap:8px}h1{font-size:23px}p{font-size:17px}footer{height:42px}footer b{padding:8px;font-size:12px}#ticker{font-size:17px}#qr{width:72px;height:72px}}header{gap:10px}#radioControls{flex-basis:100%;order:5;display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:8px;background:#192735;padding:8px;border-radius:8px}#radioControls select{max-width:none;width:100%;min-width:0;font-size:16px}#radioControls button{min-height:44px;font-size:15px;border-radius:6px}#radioStatus{grid-column:1/-1;font-size:12px}#radioVolume{max-width:85px}#radioAudio{display:none}@media(max-width:700px){header{padding:10px 3%}#radioControls{grid-template-columns:minmax(0,1fr) auto}#radioVolume{grid-column:1/-1;width:100%!important;max-width:none}#pic{height:34vh}} </style><header><div><img id="logo" hidden><strong id="brand">LIVE / NEWSROOM</strong></div><div id="radioControls"><select id="radioStation" aria-label="Radiozender"><option value="">Volg centrale Newsroom</option></select><button id="radioToggle">▶ Radio aan</button><input id="radioVolume" type="range" min="0" max="100" value="50" aria-label="Radiovolume"><span id="radioStatus"></span><audio id="radioAudio" preload="none"></audio></div><div id="weather"></div><div id="clock"></div></header><div id="meta"></div><main><img id="pic" hidden><section><h1 id="title">Nieuws laden…</h1><p id="desc"></p><a id="link" target="_blank" rel="noopener noreferrer" hidden>Origineel bericht</a><img id="qr" hidden><p id="next"></p><div id="status"></div></section></main><footer><b>LAATSTE NIEUWS</b><span id="ticker"></span></footer><script>const e=id=>document.getElementById(id);function img(id,v){let x=e(id);x.hidden=!v;if(v&&x.getAttribute(\'src\')!==v)x.src=v;}let radioWanted=false, radioUrl=\'\', radioName=\'\', radioFailed=false, centralUrl=\'\', centralName=\'\', stations={};const audio=e(\'radioAudio\'), selector=e(\'radioStation\');function pref(k,v){try{return localStorage.getItem(\'newsroom.\'+k)??v}catch{return v}}function save(k,v){try{localStorage.setItem(\'newsroom.\'+k,v)}catch{}}let choice=pref(\'station\',\'NPO Radio 1\');let vol=Number(pref(\'volume\',\'50\'));if(!Number.isFinite(vol))vol=50;vol=Math.max(0,Math.min(100,vol));e(\'radioVolume\').value=vol;audio.volume=vol/100;let retryTimer=null, stallTimer=null, generation=0;\nfunction clearRetry(){clearTimeout(retryTimer);clearTimeout(stallTimer);retryTimer=stallTimer=null;}\nfunction status(text){e(\'radioStatus\').textContent=text;}\nfunction retry(){if(!radioWanted||!radioUrl||retryTimer)return;status(\'Verbinding herstellen…\');retryTimer=setTimeout(()=>{retryTimer=null;radioSync(true);},5000);}\nfunction radioSync(force=false){clearRetry();const g=++generation;e(\'radioToggle\').textContent=radioWanted?\'■ Radio uit\':\'▶ Radio aan\';if(!radioWanted||!radioUrl){audio.pause();audio.removeAttribute(\'src\');audio.load();status(radioWanted?\'Kies een zender\':\'Radio uit\');return;}if(force||audio.getAttribute(\'src\')!==radioUrl){audio.src=radioUrl;audio.load();}status(\'Verbinden: \'+radioName);audio.play().catch(err=>{if(g!==generation||!radioWanted)return;if(err.name===\'NotAllowedError\'){radioWanted=false;e(\'radioToggle\').textContent=\'▶ Radio aan\';status(\'Tik op Radio aan om te luisteren\');}else retry();});}\nfunction resolveRadio(){let url=choice?stations[choice]||\'\':centralUrl,name=choice||centralName;if(url!==radioUrl||name!==radioName){radioUrl=url;radioName=name;radioSync();}}\nselector.onchange=()=>{choice=selector.value;save(\'station\',choice);resolveRadio();};\ne(\'radioToggle\').onclick=()=>{radioWanted=!radioWanted;radioSync(true);};\ne(\'radioVolume\').oninput=()=>{audio.volume=Number(e(\'radioVolume\').value)/100;save(\'volume\',e(\'radioVolume\').value);};\naudio.onplaying=()=>{clearRetry();if(radioWanted)status(\'● Live: \'+radioName);};\naudio.onerror=()=>retry();audio.onended=()=>retry();\naudio.onwaiting=audio.onstalled=()=>{if(radioWanted&&!stallTimer)stallTimer=setTimeout(()=>{stallTimer=null;retry();},12000);};\nasync function update(){try{let r=await fetch(\'/state\',{cache:\'no-store\'});if(!r.ok)throw Error();let d=await r.json();if(d.radio_stations&&JSON.stringify(stations)!==JSON.stringify(d.radio_stations)){stations=d.radio_stations;selector.replaceChildren(new Option(\'Volg centrale Newsroom\',\'\'));for(let name of Object.keys(stations))selector.add(new Option(name,name));if(choice&&!Object.hasOwn(stations,choice))choice=\'\';selector.value=choice;}centralUrl=d.radio_url||\'\';centralName=d.radio_name||\'\';resolveRadio();for(let k of [\'brand\',\'weather\',\'clock\',\'meta\',\'title\',\'desc\',\'next\'])e(k).textContent=d[k]||\'\';img(\'pic\',d.pic);img(\'qr\',d.qr);img(\'logo\',d.logo);e(\'brand\').hidden=!!d.logo;e(\'link\').hidden=!d.link;if(d.link)e(\'link\').href=d.link;if(e(\'ticker\').textContent!==d.ticker){e(\'ticker\').textContent=d.ticker;e(\'ticker\').style.color=d.ticker.includes(\'▲\')?\'#a4ffb4\':d.ticker.includes(\'▼\')?\'#ffcccc\':\'white\';e(\'ticker\').style.animation=\'none\';void e(\'ticker\').offsetWidth;e(\'ticker\').style.animation=\'\';}e(\'status\').textContent=\'Live verbonden\';}catch{e(\'status\').textContent=\'Verbinding verbroken – opnieuw verbinden…\';}finally{setTimeout(update,1000)}}stations={"NPO Radio 1": "https://icecast.omroep.nl/radio1-bb-mp3", "NPO Radio 2": "https://icecast.omroep.nl/radio2-bb-mp3", "NPO 3FM": "https://icecast.omroep.nl/3fm-bb-mp3", "NPO Klassiek": "https://icecast.omroep.nl/radio4-bb-mp3", "Radio 538": "https://playerservices.streamtheworld.com/api/livestream-redirect/RADIO538.mp3", "Sky Radio Christmas": "https://playerservices.streamtheworld.com/api/livestream-redirect/SRGSTR08.mp3", "Sky Radio": "https://playerservices.streamtheworld.com/api/livestream-redirect/SKYRADIO.mp3", "Qmusic": "https://icecast-qmusicnl-cdp.triple-it.nl/Qmusic_nl_live_96.mp3", "Radio Veronica": "https://stream.radioveronica.nl/veronica/mp3", "Radio 10": "https://playerservices.streamtheworld.com/api/livestream-redirect/RADIO10.mp3", "100% NL": "https://stream.100p.nl/100pctnl.mp3", "BNR Nieuwsradio": "https://stream.bnr.nl/bnr_mp3_128_20", "Omroep Brabant": "https://d3slqp9xhts6qb.cloudfront.net/icecast/omroepbrabant/mp3hq"};for(let name of Object.keys(stations))selector.add(new Option(name,name));if(choice&&!Object.hasOwn(stations,choice))choice="NPO Radio 1";selector.value=choice;resolveRadio();update();</script></html>'

