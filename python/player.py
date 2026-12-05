# Audio player class definition


import mpv
import enum
import threading


class PlayerState(enum.Enum):
    """
    Definition of states the player can be in.
    """
    STOPPED = 0 # nothing playing, nothing loading, nothing loaded
    LOADING = 1 # intending to play, but still loading
    PLAYING = 2 # playing
    PAUSED = 3 # loaded, but intentionally not playing


class Player(object):

    def __init__(self, **mpv_options):
        """
        Initializer
        """

        # define default options and update with provided ones
        options = dict(video=False, ytdl=True, ytdl_format="bestaudio/best")
        options.update(mpv_options)

        # make mpv player instance
        self._mpv = mpv.MPV(**options)

        # initializations
        self._lock = threading.RLock() # initialize (reentrant) lock
        self._state = PlayerState.STOPPED # initial state (nothing loaded)
        self._track = None # no track loaded yet

        # initialize (empty) lists of callbacks.
        # other parts of the program (i.e. the UI) can define custom functions
        # and add them to these lists.
        # all of the functions in a particular callback list get called
        # when the corresponding _run_callbacks signal is sent out.
        self.on_state_change = []
        self.on_track_end = []
        self.on_error = []

        # register internal mpv callbacks
        self._register_mpv_callbacks()

    # ------------------------------------------------------------------ #
    # Commands (called by the UI / queue)
    # ------------------------------------------------------------------ #
    def play(self, track):
        """
        Start playing a track, replacing whatever is playing now.
        """
        with self._lock:
            self._track = track
            self._set_state(PlayerState.LOADING)
        self._mpv.pause = False
        self._mpv.play(track.url)

    def pause(self):
        if self._state is PlayerState.PLAYING:
            self._mpv.pause = True

    def resume(self):
        if self._state is PlayerState.PAUSED:
            self._mpv.pause = False

    def toggle_pause(self):
        if self._state in (PlayerState.PLAYING, PlayerState.PAUSED):
            self._mpv.pause = not self._mpv.pause

    def stop(self):
        self._mpv.stop()
        with self._lock:
            self._track = None
            self._set_state(PlayerState.STOPPED)

    def close(self):
        """
        Shut mpv down.
        Call once when the application exits.
        """
        self._mpv.terminate()

    # ------------------------------------------------------------------ #
    # Read-only status
    # ------------------------------------------------------------------ #
    @property
    def state(self):
        return self._state

    @property
    def current_track(self):
        return self._track

    @property
    def position(self):
        return self._mpv.time_pos # in seconds, None if nothing loaded

    @property
    def duration(self):
        return self._mpv.duration # in seconds, None if nothing loaded

    # ------------------------------------------------------------------ #
    # Translate mpv events into our own callbacks
    # ------------------------------------------------------------------ #
    def _register_mpv_callbacks(self):
        @self._mpv.event_callback("file-loaded")
        def _on_file_loaded(_event):
            # note: the "Now playing" line is printed here rather than in play(),
            #       since loading can take a while (especially for long files)
            track = self._track
            if track is not None: print(f'\rNow playing {track.to_short_string()}')
            self._set_state(
                PlayerState.PAUSED if self._mpv.pause
                else PlayerState.PLAYING
            )

        @self._mpv.property_observer("pause")
        def _on_pause(_name, paused):
            if self._state in (PlayerState.PLAYING, PlayerState.PAUSED):
                self._set_state(PlayerState.PAUSED if paused
                                else PlayerState.PLAYING)

        @self._mpv.event_callback("end-file")
        def _on_end_file(event):
            reason = event.data.reason
            if reason == mpv.MpvEventEndFile.ABORTED:
                # aborted means it was intentionally killed,
                # (e.g. by another play), so nothing to be done.
                return
            # first set the state to stopped
            with self._lock:
                track = self._track
                self._track = None
                self._set_state(PlayerState.STOPPED)
            # switch behaviour based on stop reason (other than above)
            if reason == mpv.MpvEventEndFile.EOF:
                self._run_callbacks(self.on_track_end, track)
            elif reason == mpv.MpvEventEndFile.ERROR:
                self._run_callbacks(self.on_error, track,
                           f"playback failed (mpv error {event.data.error})")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _set_state(self, new):
        '''
        Set a new state for the player.
        With special attention to:
        - Thread-safety.
        - Calling the corresponding callback.
        '''
        with self._lock:
            if new is self._state: return
            self._state = new
        self._run_callbacks(self.on_state_change, new)

    @staticmethod
    def _run_callbacks(callbacks, *args, **kwargs):
        '''
        Execute all callbacks in a provided list
        '''
        for callback in list(callbacks):
            try: callback(*args, **kwargs)
            except Exception as exc:
                # errors get printed but do not kill the thread
                print(f"[Player] callback error: {exc}")
