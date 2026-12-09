"""Android UI and source extensions, based on V6.37."""
import os, time, json, random, threading, socket, io, base64, logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.switch import Switch
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.uix.image import Image
from kivy.core.image import Image as CoreImage
import news_core as core

GROUPS={'li':'LinkedIn','ig':'Instagram','mk':'Concurrenten','wr':'Weighing Review'}
class Extended:
    def init_extended(self):
        os.environ['NEWSROOM_DATA']=self.user_data_dir
        defaults=dict(finance_symbols=["^AEX","NIO","TTWO","^GSPC"],finance_interval=5,finance_every=3,article_chars=500,brand_scale=100,head_scale=100,body_scale=100,ticker_scale=100,ticker_speed=65,brand_color='Wit',qr=True,brand='LIVE / NEWSROOM',news_hours=24,repeat=5,photo_seconds=5,weather_screen=False,night=False,web_port=8080,li_urls='https://www.linkedin.com/company/precia-molen-nederland/',ig_urls='https://www.instagram.com/preciamolen_nl/',mk_urls='\n'.join(k+' | '+v for k,v in core.MARKT_BRONNEN.items()))
        for k,share,days,interval in [('li',15,30,15),('ig',10,30,15),('mk',10,90,60),('wr',15,30,30)]:
            defaults.update({k+'_enabled':True,k+'_ticker':True,k+'_share':share,k+'_days':days,k+'_interval':interval})
        for k,v in defaults.items(): self.prefs.setdefault(k,v)
        self.extra={k:[] for k in GROUPS}; self.due={k:time.time()+v for k,v in {"wr":10,"li":15,"mk":25,"ig":40}.items()}; self.running=set(); self.status={}; self.server=None; self.web_state={}; self.weather_data={}; self.weather_due=time.time()+600; self.weather_popup=None; self.photo_due=0; self.photo_index=0; self.qr_data=''; self.counts={k:0 for k in ['news',*GROUPS]}
        for k in GROUPS:
            try:self.extra[k]=json.loads((Path(self.user_data_dir)/(k+'.json')).read_text())
            except Exception:pass
        Clock.schedule_interval(self.refresh_special,5)
    def add_extended_widgets(self):
        self.qr_image=Image(opacity=0,size_hint=(None,None),size=(dp(56),dp(56)))
        self.scroll.parent.remove_widget(self.scroll)
        self.right=BoxLayout(orientation='vertical',spacing=dp(3)); self.right.add_widget(self.scroll)
        self.footer=BoxLayout(size_hint_y=None,height=0); self.footer.add_widget(Label()); self.footer.add_widget(self.qr_image); self.right.add_widget(self.footer); self.right.add_widget(self.nextlabel); self.body.add_widget(self.right)
        self.scroll.bar_width=0
        self.fit_trigger=Clock.create_trigger(self.fit_article,0)
        self.scroll.bind(size=self.fit_trigger)
        self.head.bind(text=self.fit_trigger); self.desc.bind(text=self.fit_trigger)
        self.nextlabel.bind(width=lambda w,v:setattr(w,'text_size',(v,None)))
    def clock_text(self):
        return datetime.now().strftime('%d-%m-%Y  %H:%M:%S' if Window.width>Window.height else '%d-%m-%Y\n%H:%M:%S')
    def layout(self,*_):
        landscape=Window.width>Window.height; h=Window.height/dp(1); w=Window.width/dp(1)
        self.body.orientation='horizontal' if landscape else 'vertical'
        self.photo.size_hint=(.59,1) if landscape else (1,.35)
        self.right.size_hint=(.41,1) if landscape else (1,.65)
        self.rootbox.padding=dp(6); self.rootbox.spacing=dp(3); self.body.spacing=dp(7); self.story.spacing=dp(3)
        self.header.height=dp(29 if landscape else 40); self.meta.height=dp(14); self.nextlabel.height=dp(17); self.bar.height=dp(23); self.tickerbox.height=dp(23)
        self.brand.size_hint_x=.46 if landscape else .47; self.weather.size_hint_x=.29 if landscape else .25; self.clock.size_hint_x=.25 if landscape else .28
        self.brand.halign='left'; self.brand.valign='middle'; self.brand.shorten=True; self.brand.shorten_from='right'
        for widget in (self.brand,self.weather,self.clock):
            widget.unbind(size=self.header_text_size); widget.bind(size=self.header_text_size); self.header_text_size(widget,widget.size)
        self.brand.font_size=sp(min(15,max(9,w*.032))*self.prefs['brand_scale']/100)
        self.brand.color={'Wit':(1,1,1,1),'Rood':(1,.25,.35,1),'Grijs':(.72,.79,.84,1)}.get(self.prefs['brand_color'],(1,1,1,1))
        self.clock.font_size=sp(9 if landscape else 8); self.clock.halign='right'; self.clock.valign='middle'; self.clock.text=self.clock_text()
        self.weather.font_size=sp(9 if landscape else 7); self.weather.halign='right'; self.weather.valign='middle'; self.weather.shorten=False
        self.meta.font_size=sp(10); self.meta.halign='left'; self.meta.text_size=(Window.width-dp(12),None)
        self.nextlabel.font_size=sp(9); self.nextlabel.halign='left'; self.nextlabel.text_size=(self.right.width,None)
        self.tag.width=dp(94 if landscape else 85); self.tag.font_size=sp(9); self.ticker.font_size=sp(11*self.prefs['ticker_scale']/100)
        self.footer.height=dp(58) if self.qr_data and self.prefs['qr'] else 0; self.footer.opacity=int(bool(self.footer.height))
        self.fit_trigger()
    def header_text_size(self,widget,size):
        widget.text_size=(max(1,size[0]-dp(2)),size[1])
    def short_article(self,text):
        text=" ".join(str(text or "").split()); limit=self.prefs["article_chars"]
        return text if len(text)<=limit else text[:limit].rsplit(" ",1)[0]+"…"
    def fit_article(self,*_):
        landscape=Window.width>Window.height; h=Window.height/dp(1); w=Window.width/dp(1)
        scale=self.prefs['font_scale']/100
        head=sp(max(11,min(20,h*.042 if landscape else w*.043))*scale*self.prefs['head_scale']/100)
        body=sp(max(9,min(15,h*.030 if landscape else w*.034))*scale*self.prefs['body_scale']/100)
        available=max(1,self.scroll.height-dp(6)); width=max(1,self.scroll.width)
        for factor in (1,.94,.88,.82,.76,.70):
            for widget,size in ((self.head,head),(self.desc,body)):
                widget.font_size=max(sp(8),size*factor); widget.text_size=(width,None); widget.texture_update(); widget.height=widget.texture_size[1]+dp(3)
            if self.head.height+self.desc.height+self.story.spacing<=available:break
        self.scroll.scroll_y=1
    def refresh_special(self,*_):
        if self.running or self.busy or self.extras_busy:return
        for k in sorted(GROUPS,key=lambda k:self.due[k]):
            if not self.prefs[k+'_enabled'] or k in self.running or time.time()<self.due[k]:continue
            self.running.add(k); self.due[k]=time.time()+60*self.prefs[k+'_interval']; prefs=dict(self.prefs)
            threading.Thread(target=self.fetch_special,args=(k,prefs),daemon=True).start(); break
    def fetch_special(self,k,p):
        rows=[]; messages=[]
        try:
            if k=='wr':rows=core.weighing_feed()[:10]
            elif k=='mk':
                pairs=[tuple(x.strip() for x in line.split('|',1)) for line in p['mk_urls'].splitlines() if '|' in line]
                with ThreadPoolExecutor(max_workers=2) as pool:
                    for r,s in pool.map(lambda pair:core.markt_feed(*pair,p[k+'_days']),pairs):rows.extend(r); messages.append(s)
            else:
                fn=core.linkedin_feed if k=='li' else core.instagram_feed
                for url in p[k+'_urls'].split(';'):
                    if url.strip():
                        r,s=fn(url.strip(),p[k+'_days']); rows.extend(r); messages.append(s)
            rows=[a for a in rows if 0<=time.time()-a['stamp']<=p[k+'_days']*86400]
            if rows:(Path(self.user_data_dir)/(k+'.json')).write_text(json.dumps(rows))
            status=f'{len(rows)} berichten | '+ '; '.join(messages)
        except Exception as e:status=str(e); logging.exception('Bron %s',k)
        def done(dt):
            if rows:self.extra[k]=rows
            self.status[k]=status; self.running.discard(k)
        Clock.schedule_once(done,0)
    def ticker_items(self):
        return self.items+[a for k in GROUPS if self.prefs[k+'_enabled'] and self.prefs[k+'_ticker'] for a in self.extra[k] if time.time()-a['stamp']<=self.prefs[k+'_days']*86400]
    def advance(self):
        now=time.time(); pools={'news':self.items}; pools.update({k:[a for a in self.extra[k] if time.time()-a['stamp']<=self.prefs[k+'_days']*86400] for k in GROUPS if self.prefs[k+'_enabled']})
        weights={k:self.prefs[k+'_share'] for k in GROUPS if k in pools}; weights['news']=max(0,100-sum(weights.values()))
        eligible={k:[a for a in v if now-self.seen.get(a['link'] or a['title'],0)>=60*self.prefs['repeat']] for k,v in pools.items()}; keys=[k for k,v in eligible.items() if v and weights.get(k,0)>0]
        if not keys:
            eligible={k:v for k,v in pools.items() if v}; keys=list(eligible)
        if not keys:return
        k=random.choices(keys,weights=[max(1,weights.get(k,0)) for k in keys])[0]; a=min(eligible[k],key=lambda x:(self.seen.get(x['link'] or x['title'],0),-x['stamp']))
        self.current=a; self.seen[a['link'] or a['title']]=now; self.deadline=now+self.prefs['seconds']; self.meta.text=a['source'] if a['source']==a['cat'] else a['source']+' / '+a['cat']; self.meta.text+='  •  '+str(max(0,int((now-a['stamp'])/60)))+' min geleden'; self.head.text=a['title']; self.desc.text=self.short_article(a['desc']); self.photo_index=0; self.photo_due=now+self.prefs['photo_seconds']; self.set_photo(a.get('pic','')); self.scroll.scroll_y=1; Clock.schedule_once(lambda dt:setattr(self.scroll,"scroll_y",1),0.15)
        self.nextlabel.text='Hierna: '+next((x['title'] for x in eligible[k] if x!=a),''); self.update_qr()
    def set_photo(self,url):
        url=url or ''
        if url.startswith('file://'):from urllib.parse import unquote; url=unquote(url[7:])
        self.photo.source=url or ''; self.photo.opacity=1 if url else 0
    def update_qr(self):
        self.qr_data=''; self.qr_image.opacity=0; self.qr_image.texture=None; self.qr_image.height=0; self.footer.height=0; self.footer.opacity=0; self.fit_trigger()
        if not self.prefs['qr'] or not self.current.get('link'):return
        try:
            import qrcode
            buf=io.BytesIO(); qrcode.make(self.current['link']).save(buf,format='PNG'); raw=buf.getvalue(); self.qr_image.texture=CoreImage(io.BytesIO(raw),ext='png').texture; self.qr_image.height=dp(56); self.qr_image.opacity=1; self.footer.height=dp(58); self.footer.opacity=1; self.qr_data='data:image/png;base64,'+base64.b64encode(raw).decode()
        except Exception:logging.exception('QR')
    def extended_tick(self):
        now=time.time(); photos=self.current.get('photos',[])
        if len(photos)>1 and now>=self.photo_due:self.photo_index=(self.photo_index+1)%len(photos); self.set_photo(photos[self.photo_index]); self.photo_due=now+self.prefs['photo_seconds']
        if self.prefs['weather_screen'] and now>=self.weather_due:self.weather_due=now+600; self.show_weather()
        self.rootbox.opacity=.45 if self.prefs['night'] and (datetime.now().hour>=23 or datetime.now().hour<6) else 1
        self.web_state=dict(brand=self.prefs['brand'],weather=self.weather.text,clock=self.clock.text,meta=self.meta.text,title=self.head.text,desc=self.desc.text,next=self.nextlabel.text,ticker=self.ticker.text,pic=self.photo.source if (self.photo.source or '').startswith('https://') else '',qr=self.qr_data,logo='',link=self.current.get('link',''),radio_stations=core.RADIO_STATIONS,radio_name=self.prefs['station'],radio_url=core.RADIO_STATIONS.get(self.prefs['station'],''))
    def show_weather(self):
        daily=self.weather_data.get('daily',{}); text=self.weather.text+'\n\n'+'\n'.join(f'{d}: {lo} – {hi} °C' for d,lo,hi in zip(daily.get('time',[]),daily.get('temperature_2m_min',[]),daily.get('temperature_2m_max',[])))
        popup=Popup(title='Weer Breda',content=Label(text=text,font_size=sp(22)),size_hint=(.95,.85)); popup.open(); Clock.schedule_once(lambda dt:popup.dismiss(),20)
    def start_web(self):
        self.stop_web(); app=self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path=='/state':data=json.dumps(app.web_state).encode(); typ='application/json'
                elif self.path=='/':data=core.WEB_PAGE.encode(); typ='text/html; charset=utf-8'
                else:self.send_error(404); return
                self.send_response(200); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
            def log_message(self,*args):pass
        self.server=ThreadingHTTPServer(('0.0.0.0',int(self.prefs['web_port'])),Handler); threading.Thread(target=self.server.serve_forever,daemon=True).start()
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            try:s.connect(('192.0.2.1',80)); ip=s.getsockname()[0]
            except OSError:ip='127.0.0.1'
        return f'http://{ip}:{self.prefs["web_port"]}'
    def stop_web(self):
        if self.server:self.server.shutdown(); self.server.server_close(); self.server=None
    def settings(self):
        outer=BoxLayout(orientation='vertical',spacing=dp(5)); tabs=Spinner(text='Algemeen',values=['Algemeen','Radio','LinkedIn','Instagram','Concurrenten','Weighing Review','Live streaming','Weer','Vormgeving','Financieel','Logboek']); outer.add_widget(tabs); tabs.size_hint_y=None; tabs.height=dp(44)
        scroll=ScrollView(); outer.add_widget(scroll); panel=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(6),padding=dp(8)); panel.bind(minimum_height=panel.setter('height')); scroll.add_widget(panel)
        def row(label,widget):
            r=BoxLayout(size_hint_y=None,height=dp(44)); r.add_widget(Label(text=label,font_size=sp(13))); r.add_widget(widget); panel.add_widget(r)
        def setpref(k,v):self.prefs[k]=v; self.save()
        def switch(k,label):
            w=Switch(active=self.prefs[k]); w.bind(active=lambda _,v:setpref(k,v)); row(label,w)
        def choice(k,label,values):
            w=Spinner(text=str(self.prefs[k]),values=[str(v) for v in values]); w.bind(text=lambda _,v:setpref(k,int(v) if isinstance(self.prefs[k],int) else v)); row(label,w)
        def button(label,fn):
            w=Button(text=label,size_hint_y=None,height=dp(44)); w.bind(on_release=fn); panel.add_widget(w); return w
        def edit(k):
            w=TextInput(text=self.prefs[k],size_hint_y=None,height=dp(160 if k=='mk_urls' else 70)); w.bind(text=lambda _,v:setpref(k,v)); panel.add_widget(w)
        def render(*_):
            panel.clear_widgets(); tab=tabs.text
            if tab=='Algemeen':
                for k in ['NOS','NU.nl','Omroep Brabant','finance','qr','night']:switch(k,k)
                choice('seconds','Leestijd (s)',[10,15,20,30,45,60]); choice('news_hours','Nieuws maximaal (uur)',[6,12,24,48]); choice('repeat','Herhaling (min)',[5,10,15,30]); choice('photo_seconds','Fotowissel (s)',[3,5,10,15])
                button('Nieuws vernieuwen',lambda *_:self.refresh()); button('Volgend artikel',lambda *_:self.advance())
            elif tab=='Radio':
                w=Spinner(text=self.prefs['station'],values=list(core.RADIO_STATIONS)); row('Zender',w)
                def station(_,v):
                    setpref('station',v)
                    if self.wanted:self.start_radio()
                w.bind(text=station); button('Radio uit' if self.wanted else 'Radio aan',self.toggle); v=Slider(min=0,max=100,value=self.prefs['volume']); row('Volume',v)
                def volume(_,value):
                    setpref('volume',int(value))
                    if self.radio:self.radio.audio_set_volume(value)
                v.bind(value=volume)
            elif tab in GROUPS.values():
                k=next(k for k,v in GROUPS.items() if v==tab); switch(k+'_enabled','Actief'); switch(k+'_ticker','Ticker'); choice(k+'_share','Aandeel (%)',[0,5,10,15,20,30,50,100]); choice(k+'_days','Ouderdom (dagen)',[7,14,30,60,90,180]); choice(k+'_interval','Verversen (min)',[5,15,30,60,120]);
                if k!='wr':edit(k+'_urls')
                button('Nu verversen',lambda *_:(self.due.__setitem__(k,0),self.refresh_special())); panel.add_widget(Label(text=self.status.get(k,'Nog geen resultaat')[:400],size_hint_y=None,height=dp(100),text_size=(Window.width*.8,None)))
            elif tab=='Vormgeving':
                title=TextInput(text=self.prefs['brand'],multiline=False); title.bind(text=lambda _,v:setpref('brand',v)); row('Titel',title)
                choice('article_chars','Max. tekens',[250,500,750,1000]); choice('brand_scale','Titelgrootte (%)',[75,85,100,115,130]); choice('brand_color','Titelkleur',['Wit','Rood','Grijs']); choice('head_scale','Nieuwskop (%)',[75,85,100,115,130]); choice('body_scale','Artikeltekst (%)',[75,85,100,115,130]); choice('ticker_scale','Tickertekst (%)',[75,85,100,115,130]); choice('ticker_speed','Ticker snelheid',[35,50,65,85,110]); button('Fullscreen herstellen',self.immersive)
            elif tab=='Financieel':
                switch('finance','Beurskoersen actief'); choice('finance_interval','Verversen (min)',[1,5,10,15]); choice('finance_every','Na nieuwsberichten',[1,2,3,5,10])
                for symbol in list(self.prefs['finance_symbols']):
                    remove=Button(text='Verwijderen')
                    def delete(*_,sym=symbol):
                        setpref('finance_symbols',[x for x in self.prefs['finance_symbols'] if x!=sym]); self.finance=[]; self.finance_due=0; render()
                    remove.bind(on_release=delete); row(symbol,remove)
                entry=TextInput(hint_text='Bijv. ASML.AS of BTC-USD',multiline=False); row('Nieuw symbool',entry)
                def add(*_):
                    symbol=entry.text.strip().upper()
                    if symbol and symbol not in self.prefs['finance_symbols']:
                        setpref('finance_symbols',self.prefs['finance_symbols']+[symbol]); self.finance_due=0; render(); self.refresh_finance()
                button('Koers toevoegen',add)
                def refresh(*_):
                    self.finance_due=0; self.refresh_finance()
                button('Koersen testen / vernieuwen',refresh)
                status=Label(text=self.finance_status,size_hint_y=None,height=dp(140),text_size=(Window.width*.8,None)); panel.add_widget(status)
                button('Status vernieuwen',lambda *_:setattr(status,'text',self.finance_status))
            elif tab=='Logboek':
                try: log=(Path(self.user_data_dir)/'newsroom.log').read_text()[-8000:]
                except Exception:log='Nog geen logboek'
                panel.add_widget(TextInput(text=log,readonly=True,size_hint_y=None,height=dp(350)))
                from kivy.core.clipboard import Clipboard
                button('Kopieer logboek',lambda *_:Clipboard.copy(log))
            elif tab=='Weer':switch('weather_screen','Automatisch weerscherm'); button('Toon weer',lambda *_:self.show_weather())
            else:
                choice('web_port','Poort',[8080,8081,8888]); status=Label(text='Alleen vertrouwd wifi-netwerk; geen wachtwoord',size_hint_y=None,height=dp(70),text_size=(Window.width*.8,None)); panel.add_widget(status)
                def start(*_):
                    try:status.text=self.start_web()
                    except Exception as e:status.text=str(e)
                button('Start / vernieuw IP',start); button('Stop webserver',lambda *_:(self.stop_web(),setattr(status,'text','Gestopt')))
        tabs.bind(text=render); render(); popup=Popup(title='Instellingen V7.5',content=outer,size_hint=(.96,.96)); close=Button(text='Terug naar nieuws',size_hint_y=None,height=dp(44)); outer.add_widget(close)
        def finish(*_):self.apply_logo(); self.layout(); self.update_qr(); popup.dismiss(); self.immersive()
        close.bind(on_release=finish); popup.open()
