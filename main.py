# LIVE Newsroom V7.5 — Android
import time, threading, json, ssl
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import certifi
ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=certifi.where())
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.slider import Slider
from kivy.uix.popup import Popup
from kivy.uix.switch import Switch
from kivy.uix.image import AsyncImage, Image
from kivy.graphics import Color, Rectangle
from kivy.base import ExceptionManager, ExceptionHandler
import logging, traceback, sys, shutil
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.scrollview import ScrollView
from kivy.metrics import dp, sp
from kivy.animation import Animation
from kivy.uix.relativelayout import RelativeLayout
from kivy.utils import platform
from news_core import FEEDS, RADIO_STATIONS, load_feed, WEER_URL, get, article_photo
from radio import AndroidRadio
from extensions import Extended
from kivy.uix.stencilview import StencilView
from kivy.uix.widget import Widget

class Clipped(StencilView):
    pass

Window.clearcolor=(.063,.098,.137,1)
class Newsroom(Extended, App):
    def build(self):
        self.title='LIVE Newsroom'; self.items=[]; self.seen={}; self.current={}; self.busy=False; self.radio=None; self.wanted=False; self.retry_at=0; self.radio_since=0; self.taps=[]; self.finance=[]; self.ticker_index=0; self.finance_index=0; self.news_since_finance=3; self.finance_due=0; self.finance_busy=False; self.finance_status="Nog geen koersupdate"
        self.prefs={'station':'NPO Radio 1','volume':50,'seconds':20,'NOS':True,'NU.nl':True,'Omroep Brabant':True,'finance':True}
        self.path=Path(self.user_data_dir)/'settings.json'
        try: self.prefs.update(json.loads(self.path.read_text()))
        except Exception: pass
        self.init_extended()
        logging.getLogger().addHandler(logging.FileHandler(str(Path(self.user_data_dir)/'newsroom.log'), encoding='utf-8'))
        self.prefs.setdefault('logo_path',''); self.prefs.setdefault('logo_enabled',True); self.prefs.setdefault('logo_size',100); self.prefs.setdefault('font_scale',100)
        self.extras_busy=False
        self.rootbox=BoxLayout(orientation='vertical',padding=dp(12),spacing=dp(8))
        header=self.header=BoxLayout(size_hint_y=None,height=dp(44))
        self.brand=Label(text='[b]LIVE / NEWSROOM[/b]',markup=True,font_size=sp(21)); header.add_widget(self.brand); self.logo=Image(fit_mode='contain',size_hint_x=None,width=0); header.add_widget(self.logo, index=1)
        self.clock=Button(text='',size_hint_x=.32,background_color=(0,0,0,0)); self.clock.bind(on_release=self.tap); header.add_widget(self.clock); self.rootbox.add_widget(header)
        self.weather=Label(text='Breda | weer laden…',size_hint_y=None,height=dp(26)); header.add_widget(self.weather,index=1); self.weather.size_hint=(.9,1)
        self.meta=Label(text='NIEUWS',color=(1,.25,.35,1),size_hint_y=None,height=dp(26)); self.rootbox.add_widget(self.meta)
        self.body=BoxLayout(spacing=dp(12)); self.photo=AsyncImage(opacity=0,fit_mode='contain'); self.body.add_widget(self.photo)
        scroll=self.scroll=ScrollView(); self.story=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(12)); self.story.bind(minimum_height=self.story.setter('height'))
        self.head=self.label('Nieuws laden…',24); self.desc=self.label('',18); self.story.add_widget(self.head); self.story.add_widget(self.desc)
        link=Button(text='Lees origineel',size_hint_y=None,height=dp(42)); link.bind(on_release=self.open_link); self.head.bold=True; self.head.bind(on_touch_down=lambda w,t: self.open_link() if w.collide_point(*t.pos) else None); scroll.add_widget(self.story); self.body.add_widget(scroll); self.rootbox.add_widget(self.body)
        self.nextlabel=Label(text='',size_hint_y=None,height=dp(32),shorten=True,shorten_from='right'); 
        self.tickerbox=Clipped(size_hint_y=None,height=dp(36)); self.ticker=Label(text='LAATSTE NIEUWS',size_hint=(None,None),markup=True,color=(1,.35,.42,1)); self.ticker.bind(texture_size=lambda w,v:setattr(w,'width',v[0]+dp(20))); self.tickerbox.add_widget(self.ticker); self.tickerbox.bind(pos=self.ticker_position,size=self.ticker_position); bar=self.bar=BoxLayout(size_hint_y=None,height=dp(30)); tag=self.tag=Label(text='LAATSTE NIEUWS',bold=True,size_hint_x=None,width=dp(125),font_size=sp(12)); bar.add_widget(tag); bar.add_widget(self.tickerbox); self.rootbox.add_widget(bar); self.ticker.color=(1,1,1,1)
        with bar.canvas.before:
            Color(.79,.025,.17,1); rect=Rectangle(pos=bar.pos,size=bar.size)
        with tag.canvas.before:
            Color(.62,.025,.13,1); tagrect=Rectangle(pos=tag.pos,size=tag.size)
        tag.bind(pos=lambda w,v:setattr(tagrect,'pos',v),size=lambda w,v:setattr(tagrect,'size',v))
        bar.bind(pos=lambda w,v:setattr(rect,'pos',v),size=lambda w,v:setattr(rect,'size',v))
        self.add_extended_widgets(); self.apply_logo(); Window.bind(size=self.layout); self.layout(); self.deadline=0
        Clock.schedule_interval(self.tick,1); Clock.schedule_interval(self.refresh,60); Clock.schedule_interval(self.extras,300); Clock.schedule_once(self.roll,3); Clock.schedule_once(self.refresh,2); Clock.schedule_once(self.extras,7); Clock.schedule_interval(self.refresh_finance,5); Clock.schedule_once(self.refresh_finance,9)
        Clock.schedule_once(self.immersive, 3)
        self.clock.text=self.clock_text()
        return self.rootbox
    def label(self,text,size):
        w=Label(text=text,font_size=sp(size),size_hint_y=None,halign='left',valign='top'); w.bind(width=lambda w,v:setattr(w,'text_size',(v,None)),texture_size=lambda w,v:setattr(w,'height',v[1]+dp(8))); return w

    def save(self): self.path.parent.mkdir(parents=True,exist_ok=True); self.path.write_text(json.dumps(self.prefs))
    def refresh(self,*_):
        if self.busy:return
        self.busy=True; sources=[]
        if self.prefs['NOS']: sources.extend(FEEDS.items())
        if self.prefs['NU.nl']: sources.append(('NU.nl','https://www.nu.nl/rss/Algemeen'))
        if self.prefs['Omroep Brabant']: sources.append(('Omroep Brabant','https://www.omroepbrabant.nl/rss'))
        def work():
            try:
                with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(load_feed,sources))
                items={a['link'] or a['title']:a for _,rows,ok in results for a in rows if a['title'] and a['stamp']>time.time()-self.prefs.get("news_hours",24)*3600}; rows=sorted(items.values(),key=lambda a:a['stamp'],reverse=True)
                Clock.schedule_once(lambda dt:self.receive(rows),0)
            except Exception: logging.exception("Nieuws ophalen")
            finally: Clock.schedule_once(lambda dt:setattr(self,'busy',False),0)
        threading.Thread(target=work,daemon=True).start()
    def receive(self,rows):
        if rows:self.items=rows
        elif not self.items:self.head.text='Geen nieuws beschikbaar — opnieuw proberen…'
        if not self.current:self.advance()
    def old_advance(self):
        if not self.items:return
        now=time.time(); eligible=[a for a in self.items if now-self.seen.get(a['link'] or a['title'],0)>=300]; a=(eligible or sorted(self.items,key=lambda a:self.seen.get(a['link'] or a['title'],0)))[0]; self.current=a; self.seen[a['link'] or a['title']]=now; self.deadline=now+self.prefs['seconds']; self.meta.text=a['source']+' / '+a['cat']; self.head.text=a['title']; self.desc.text=a['desc']; self.photo.source=a['pic'] or ''; self.nextlabel.text='Hierna: '+next((x['title'] for x in eligible if x!=a),'')
    def ticker_position(self,*_):
        self.ticker.height=self.tickerbox.height
        self.ticker.y=self.tickerbox.y
    def roll(self,*_):
        from kivy.utils import escape_markup
        texts=[a['title'] for a in self.ticker_items()[:40]]
        if self.prefs['finance'] and self.finance and (not texts or self.news_since_finance>=self.prefs['finance_every']):
            msg=self.finance[self.finance_index%len(self.finance)]; self.finance_index+=1; self.news_since_finance=0
        elif texts:
            msg=escape_markup(texts[self.ticker_index%len(texts)]); self.ticker_index+=1; self.news_since_finance+=1
        else:
            Clock.schedule_once(self.roll,3); return
        self.ticker.text=msg; self.ticker.texture_update(); self.ticker.width=self.ticker.texture_size[0]+dp(20)
        self.ticker_position(); self.ticker.x=self.tickerbox.right
        Animation.cancel_all(self.ticker)
        end=self.tickerbox.x-self.ticker.width
        anim=Animation(x=end,duration=max(.1,(self.ticker.x-end)/dp(max(1,self.prefs['ticker_speed']))),t='linear')
        anim.bind(on_complete=lambda *_:Clock.schedule_once(self.roll,0)); anim.start(self.ticker)
    def refresh_finance(self,*_):
        if not self.prefs['finance'] or self.finance_busy or time.time()<self.finance_due:return
        self.finance_busy=True; self.finance_due=time.time()+60*self.prefs['finance_interval']; symbols=list(self.prefs['finance_symbols'])
        def work():
            from kivy.utils import escape_markup
            out=[]; errors=[]
            for symbol in symbols:
                try:
                    url='/v8/finance/chart/'+quote(symbol,safe='')+'?interval=1d&range=5d'
                    try: data=json.loads(get('https://query1.finance.yahoo.com'+url))
                    except Exception: data=json.loads(get('https://query2.finance.yahoo.com'+url))
                    result=data['chart']['result'][0]; m=result['meta']; price=float(m['regularMarketPrice'])
                    closes=[v for v in result['indicators']['quote'][0]['close'] if v is not None]; prev=closes[-2] if len(closes)>1 else m.get('chartPreviousClose')
                    pct=(price/prev-1)*100 if prev else None
                    change='' if pct is None else (' [color='+('a6ffb5' if pct>=0 else 'ffb6b6')+']'+f'{pct:+.2f}%'+ '[/color]')
                    out.append(f"BEURS | {escape_markup(symbol)} {price:.2f} {m.get('currency','')}{change} | {datetime.fromtimestamp(m['regularMarketTime']):%d-%m %H:%M}")
                except Exception as e: errors.append(symbol+': '+str(e)); logging.exception('Beurs %s',symbol)
            def done(dt):
                self.finance=out; self.finance_busy=False; self.finance_status=f'{len(out)}/{len(symbols)} koersen | '+datetime.now().strftime('%H:%M')+'\n'+'\n'.join(errors)
            Clock.schedule_once(done,0)
        threading.Thread(target=work,daemon=True).start()
    def extras(self,*_):
        if self.extras_busy:return
        self.extras_busy=True
        def work():
            try: self.fetch_extras()
            except Exception: logging.exception("Weer/beurs")
            finally: Clock.schedule_once(lambda dt:setattr(self,"extras_busy",False),0)
        threading.Thread(target=work,daemon=True).start()
    def fetch_extras(self):
        def work():
            try:
                data=json.loads(get(WEER_URL)); self.weather_data=data; c=data['current']; msg=f"Breda | {c['temperature_2m']} °C"; daily=data.get('daily',{}); lows=daily.get('temperature_2m_min',[]); highs=daily.get('temperature_2m_max',[]); msg+=f'\nMorgen {lows[1]:.0f}° / {highs[1]:.0f}°' if len(lows)>1 and len(highs)>1 else ''; Clock.schedule_once(lambda dt:setattr(self.weather,'text',msg),0)
            except Exception:pass
        work()
    def tick(self,*_):
        self.clock.text=self.clock_text(); now=time.time()
        try: self.extended_tick()
        except Exception: logging.exception('Extended tick')
        if now>=self.deadline:
            try: self.advance()
            except Exception:
                logging.exception('Artikel tonen'); self.deadline=now+5
        if self.wanted:
            if self.radio:
                state=self.radio.get_state()
                if state=='Error' or (state!='Playing' and now-self.radio_since>25):self.stop_radio(); self.retry_at=now+5
                elif state=='Playing':self.radio_since=now
            elif now>=self.retry_at:self.start_radio()
    def start_radio(self):
        self.stop_radio(); self.radio_since=time.time()
        try:self.radio=AndroidRadio(RADIO_STATIONS[self.prefs['station']]); self.radio.audio_set_volume(self.prefs['volume'])
        except Exception:self.radio=None; self.retry_at=time.time()+5
    def stop_radio(self):
        if self.radio:
            try:self.radio.release()
            except Exception:pass
            self.radio=None
    def toggle(self,button):
        self.wanted=not self.wanted; button.text='Radio uit' if self.wanted else 'Radio aan'
        if self.wanted:self.start_radio()
        else:self.stop_radio()
    def tap(self,*_):
        now=time.monotonic(); self.taps=[t for t in self.taps if now-t<4]+[now]
        if len(self.taps)>=5:self.taps=[]; self.settings()
    def old_settings(self):
        panel=BoxLayout(orientation='vertical',spacing=dp(5),padding=dp(8)); spinner=Spinner(text=self.prefs['station'],values=list(RADIO_STATIONS)); panel.add_widget(spinner)
        def station(w,v):
            self.prefs['station']=v; self.save()
            if self.wanted:self.start_radio()
        spinner.bind(text=station); b=Button(text='Radio uit' if self.wanted else 'Radio aan'); b.bind(on_release=self.toggle); panel.add_widget(b)
        panel.add_widget(Label(text='Volume')); volume=Slider(min=0,max=100,value=self.prefs['volume']); panel.add_widget(volume)
        def vol(w,v):
            self.prefs['volume']=int(v); self.save()
            if self.radio:
                try:self.radio.audio_set_volume(v)
                except Exception:pass
        volume.bind(value=vol)
        for key in ['NOS','NU.nl','Omroep Brabant','finance']:
            row=BoxLayout(); row.add_widget(Label(text=key)); sw=Switch(active=self.prefs[key]); sw.bind(active=lambda w,v,k=key:(self.prefs.__setitem__(k,v),self.save())); row.add_widget(sw); panel.add_widget(row)
        duration=Spinner(text=str(self.prefs['seconds']),values=['10','15','20','30','45','60']); duration.bind(text=lambda w,v:(self.prefs.__setitem__('seconds',int(v)),self.save())); panel.add_widget(Label(text='Seconden per artikel')); panel.add_widget(duration)
        popup=Popup(title='Instellingen',content=panel,size_hint=(.94,.94)); close=Button(text='Sluiten'); close.bind(on_release=lambda *_:popup.dismiss()); panel.add_widget(close); popup.open()
    def open_link(self,*_):
        url=self.current.get('link','')
        if url.startswith(('https://','http://')):
            import webbrowser; webbrowser.open(url)
    def immersive(self,*_):
        if platform!='android':return
        try:
            from jnius import autoclass
            from android.runnable import run_on_ui_thread
            @run_on_ui_thread
            def apply():
                try:
                    win=autoclass('org.kivy.android.PythonActivity').mActivity.getWindow(); win.addFlags(128); win.getDecorView().setSystemUiVisibility(5894)
                except Exception:logging.exception('Fullscreen')
            apply()
        except Exception:logging.exception('Android fullscreen')
    def apply_logo(self):
        self.logo.width=0; self.logo.opacity=0
        self.brand.opacity=1; self.brand.text=str(self.prefs['brand']) or 'LIVE / NEWSROOM'
        self.brand.markup=False; self.brand.bold=True
    def on_resume(self):self.immersive()
    def on_pause(self):return True
    def on_stop(self):self.wanted=False; self.stop_radio(); self.stop_web()
if __name__=='__main__':Newsroom().run()