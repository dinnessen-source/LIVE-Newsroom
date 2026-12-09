# LIVE Newsroom V7.0 — Android prototype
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

class Clipped(StencilView, RelativeLayout):
    pass

Window.clearcolor=(.063,.098,.137,1)
class Newsroom(Extended, App):
    def build(self):
        self.title='LIVE Newsroom'; self.items=[]; self.seen={}; self.current={}; self.busy=False; self.radio=None; self.wanted=False; self.retry_at=0; self.radio_since=0; self.taps=[]; self.finance=[]; self.ticker_index=0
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
        self.tickerbox=Clipped(size_hint_y=None,height=dp(36)); self.ticker=Label(text='LAATSTE NIEUWS',size_hint=(None,1),color=(1,.35,.42,1)); self.ticker.bind(texture_size=lambda w,v:setattr(w,'width',v[0]+dp(20))); self.tickerbox.add_widget(self.ticker); bar=self.bar=BoxLayout(size_hint_y=None,height=dp(30)); tag=Label(text='LAATSTE NIEUWS',bold=True,size_hint_x=None,width=dp(125),font_size=sp(12)); bar.add_widget(tag); bar.add_widget(self.tickerbox); self.rootbox.add_widget(bar); self.ticker.color=(1,1,1,1)
        with bar.canvas.before:
            Color(.79,.025,.17,1); rect=Rectangle(pos=bar.pos,size=bar.size)
        bar.bind(pos=lambda w,v:setattr(rect,'pos',v),size=lambda w,v:setattr(rect,'size',v))
        self.add_extended_widgets(); self.apply_logo(); Window.bind(size=self.layout); self.layout(); self.deadline=0
        Clock.schedule_interval(self.tick,1); Clock.schedule_interval(self.refresh,60); Clock.schedule_interval(self.extras,300); Clock.schedule_interval(self.roll,12); Clock.schedule_once(self.refresh,2); Clock.schedule_once(self.extras,7)
        Clock.schedule_once(self.immersive, 3)
        self.clock.text=datetime.now().strftime('%d-%m-%Y\n%H:%M:%S')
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
    def roll(self,*_):
        texts=[a['title'] for a in self.ticker_items()[:40]]+(self.finance if self.prefs['finance'] else [])
        if not texts:return
        self.ticker.text=texts[self.ticker_index%len(texts)]; self.ticker_index+=1; Animation.cancel_all(self.ticker); self.ticker.texture_update(); self.ticker.x=self.tickerbox.width; Animation(x=-self.ticker.width,duration=11).start(self.ticker)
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
                data=json.loads(get(WEER_URL)); self.weather_data=data; c=data['current']; msg=f"Breda | {c['temperature_2m']} °C"; Clock.schedule_once(lambda dt:setattr(self.weather,'text',msg),0)
            except Exception:pass
            if not self.prefs['finance']:return
            out=[]
            for symbol in ['^AEX','NIO','TTWO','^GSPC']:
                try:
                    m=json.loads(get('https://query1.finance.yahoo.com/v8/finance/chart/'+quote(symbol,safe='')+'?interval=1d&range=5d'))['chart']['result'][0]['meta']; out.append(f"BEURS | {symbol} {m['regularMarketPrice']:.2f} {m.get('currency','')} | {datetime.fromtimestamp(m['regularMarketTime']):%d-%m %H:%M}")
                except Exception:pass
            if out:Clock.schedule_once(lambda dt:setattr(self,'finance',out),0)
        work()
    def tick(self,*_):
        self.clock.text=datetime.now().strftime('%d-%m-%Y\n%H:%M:%S'); now=time.time()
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
        path=self.prefs.get('logo_path',''); active=self.prefs['logo_enabled'] and Path(path).is_file()
        self.logo.source=path if active else ''; self.logo.width=dp(self.prefs['logo_size']) if active else 0; self.logo.opacity=int(active); self.brand.opacity=int(not active); self.brand.size_hint_x=0 if active else 1
    def choose_logo(self):
        if platform=='android':
            try:
                from android import activity
                from jnius import autoclass
                Intent=autoclass('android.content.Intent'); act=autoclass('org.kivy.android.PythonActivity').mActivity
                def result(req,res,data):
                    if req!=721:return
                    activity.unbind(on_activity_result=result)
                    if res!=-1 or data is None:return
                    try:
                        uri=data.getData(); stream=act.getContentResolver().openInputStream(uri); scanner=autoclass('java.io.ByteArrayOutputStream')(); buf=bytearray(8192)
                        # Java byte array via stream read one byte at a time is avoided by using channel copy.
                        Channels=autoclass('java.nio.channels.Channels'); FileOutputStream=autoclass('java.io.FileOutputStream'); dest=str(Path(self.user_data_dir)/'logo_import'); out=FileOutputStream(dest); out.getChannel().transferFrom(Channels.newChannel(stream),0,10000000); out.close(); stream.close()
                        Clock.schedule_once(lambda dt:self.import_logo(dest),0)
                    except Exception:logging.exception('Logo import')
                activity.bind(on_activity_result=result); intent=Intent(Intent.ACTION_OPEN_DOCUMENT); intent.setType('image/*'); intent.addCategory(Intent.CATEGORY_OPENABLE); act.startActivityForResult(intent,721); return
            except Exception:logging.exception('Bestandskiezer')
        chooser=FileChooserListView(filters=['*.svg','*.png','*.jpg','*.jpeg']); box=BoxLayout(orientation='vertical'); box.add_widget(chooser); b=Button(text='Selecteer',size_hint_y=None,height=dp(44)); box.add_widget(b); popup=Popup(title='Logo kiezen',content=box); b.bind(on_release=lambda *_:(self.import_logo(chooser.selection[0]),popup.dismiss()) if chooser.selection else None); popup.open()
    def import_logo(self,path):
        try:
            raw=Path(path).read_bytes(); target=Path(self.user_data_dir)/'custom_logo.png'
            if b'<svg' in raw[:4096]:
                if platform!='android':raise ValueError('SVG import vereist Android')
                # Android WebView rasteriseert SVG zonder extra native buildbibliotheken.
                from jnius import autoclass
                from android.runnable import run_on_ui_thread
                import base64
                @run_on_ui_thread
                def render():
                    try:
                        act=autoclass('org.kivy.android.PythonActivity').mActivity; view=autoclass('android.webkit.WebView')(act); view.setBackgroundColor(0); view.layout(0,0,800,400); view.loadDataWithBaseURL(None,'<html><body style="margin:0"><img style="width:800px;height:400px;object-fit:contain" src="data:image/svg+xml;base64,'+base64.b64encode(raw).decode()+'"></body></html>','text/html','UTF-8',None)
                        @run_on_ui_thread
                        def capture():
                            try:
                                Bitmap=autoclass('android.graphics.Bitmap'); bitmap=Bitmap.createBitmap(800,400,autoclass('android.graphics.Bitmap$Config').ARGB_8888); view.draw(autoclass('android.graphics.Canvas')(bitmap)); out=autoclass('java.io.FileOutputStream')(str(target)); bitmap.compress(autoclass('android.graphics.Bitmap$CompressFormat').PNG,100,out); out.close(); view.destroy(); Clock.schedule_once(lambda dt:self.logo_saved(str(target)),0)
                            except Exception:logging.exception('SVG rasterisatie')
                        Clock.schedule_once(lambda dt:capture(),2)
                    except Exception:logging.exception('SVG laden')
                render(); return
            from PIL import Image as PILImage
            with PILImage.open(path) as im: im.thumbnail((1000,500)); im.convert('RGBA').save(target)
            self.logo_saved(str(target))
        except Exception:logging.exception('Logo verwerken'); Popup(title='Logo niet geladen',content=Label(text='Probeer PNG of JPG. Zie logboek.'),size_hint=(.8,.4)).open()
    def logo_saved(self,path):
        self.prefs['logo_path']=path; self.prefs['logo_enabled']=True; self.save(); self.apply_logo(); self.logo.reload()
    def on_resume(self):self.immersive()
    def on_pause(self):return True
    def on_stop(self):self.wanted=False; self.stop_radio(); self.stop_web()
if __name__=='__main__':Newsroom().run()