class AndroidRadio:
    def __init__(self, url):
        from jnius import autoclass, PythonJavaClass, java_method
        owner = self
        class Prepared(PythonJavaClass):
            __javainterfaces__ = ['android/media/MediaPlayer$OnPreparedListener']
            @java_method('(Landroid/media/MediaPlayer;)V')
            def onPrepared(self, player):
                owner.ready = True
        class Error(PythonJavaClass):
            __javainterfaces__ = ['android/media/MediaPlayer$OnErrorListener']
            @java_method('(Landroid/media/MediaPlayer;II)Z')
            def onError(self, player, what, extra):
                owner.failed = True
                return True
        self.media = autoclass('android.media.MediaPlayer')()
        self.started = False
        self.ready = False
        self.failed = False
        self.volume = 50
        self.prepared_listener = Prepared()
        self.error_listener = Error()
        try:
            self.media.setOnPreparedListener(self.prepared_listener)
            self.media.setOnErrorListener(self.error_listener)
            self.media.setAudioStreamType(3)
            self.media.setDataSource(url)
            self.media.prepareAsync()
        except Exception:
            self.release()
            raise

    def audio_set_volume(self, value):
        self.volume = max(0, min(100, value))
        self.media.setVolume(self.volume / 100.0, self.volume / 100.0)

    def get_state(self):
        try:
            if self.failed:
                return 'Error'
            if not self.ready:
                return 'Opening'
            if not self.started:
                self.media.start()
                self.started = True
            return 'Playing' if self.media.isPlaying() else 'Buffering'
        except Exception:
            return 'Error' if self.started else 'Opening'

    def stop(self):
        self.release()

    def release(self):
        if self.media is not None:
            try:
                self.media.release()
            finally:
                self.media = None


