# Web server for the Muse audio player
#
# A small HTTP server that serves a web page
# and exposes the player through a simple JSON API.
# The following types of requests are currently supported:
#
#   GET  /                 fetch the basic web page (/static/index.html)
#   GET  /static/<file>    fetch the css/js files used by the page
#   GET  /api/state        fetch full player state as JSON
#   GET  /api/events       live player state as a Server-Sent Events stream
#   GET  /api/search?q=..  perform a youtube search, return a list of results
#   POST /api/play         play a search result
#   POST /api/queue        add a search result to the queue (at the end, next, or before the radio tracks)
#   POST /api/toggle       play/pause
#   POST /api/next         skip to next track
#   POST /api/previous     go to previous track (or restart the current one)
#   POST /api/stop         stop playing
#   GET  /api/connect      fetch address for other devices to connect (null if local only)
#   GET  /api/qr.svg       fetch address for other devices to connect as a QR code image
#   GET  /api/library      fetch all saved songs and tags in the library
#   POST /api/library/play-song       play one song from the library
#   POST /api/library/play-selection  play all library songs with a given tag (or all songs)
#   GET  /api/library/song?ytid=..   fetch whether a song is in the library, its tags, and all tags
#   POST /api/library/save           add a song to the library, or change its title and tags
#   POST /api/library/remove         remove a song from the library
#
# The page opens the /api/events stream once (through a GET request),
# but the server never finishes the response; it writes a new part
# (namely its current state) every second or every time something
# changes, and the page re-renders from scratch based on that state.
# Commands are sent as separate POST requests.


# import external modules
import io
import os
import errno
import random
import sys
import json
import time
import fcntl
import socket
import tempfile
import threading
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# optional: QR codes for connecting other devices
try: import segno
except ImportError: segno = None

# import local modules
thisdir = os.path.dirname(os.path.abspath(__file__))
topdir = os.path.abspath(os.path.join(thisdir, '..'))
sys.path.append(topdir)
from python.search import search
from python.track import Track
from python.tracklist import Tracklist
from python.player import Player
from python.controller import Controller
from python.library import Library, Song


STATIC_DIR = os.path.join(thisdir, 'static')
DEFAULT_LIBRARY = os.path.join(topdir, 'database', 'database.json')
CONTENT_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
}


def track_to_dict(track):
    '''
    Convert a Track (or SearchResult) to the dict sent to the browser
    (search results have no origin yet, since they are not in the queue)
    '''
    if track is None: return None
    return {'title': track.title, 'duration': track.duration, 'ytid': track.ytid,
            'origin': getattr(track, 'origin', None)}


def load_library(path):
    '''
    Load the library of saved songs; an empty one if the file does not exist yet.
    If the file cannot be read, continue without it (with a warning),
    rather than refusing to play music altogether.
    '''
    try:
        return Library.from_json(path, allow_missing=True)
    except Exception as exc:
        print(f'WARNING: could not load the library from {path}: {exc}')
        print('Continuing with an empty library.')
        return Library({}) # note: no file path, so it can never overwrite the broken file


class MuseWebApp(object):
    '''
    Holds the player, track list and controller,
    and offers the actions the web page can trigger.
    '''

    def __init__(self, library_path=DEFAULT_LIBRARY, **player_options):

        # set up the player, tracklist, and controller.
        # note: same setup as the CLI.
        self.player = Player(**player_options)
        self.tracklist = Tracklist(auto_append=True)
        self.controller = Controller(player=self.player, tracklist=self.tracklist)

        # commands can arrive simultaneously from several browsers;
        # handle them one at a time
        self._command_lock = threading.Lock()

        # search results, by youtube id, so the page only needs to send back an id
        self._known_results = {}

        # library of saved songs
        # (with its own lock, so that a change and the following save
        #  are done together, even if several devices save at once)
        self.library = load_library(library_path)
        self._library_lock = threading.Lock()

        # condition used to wake up the event streams as soon as something changes
        # (on top of the regular once-per-second update for the progress bar)
        self._changed = threading.Condition()
        self.closing = False

        # remember the last error, so the page can show it
        self.last_error = None

        # address other devices can use to connect (set in run_server;
        # stays None if the server only listens on this machine)
        self.remote_url = None

        # register callbacks
        self.player.on_state_change.append(lambda state: self.notify())
        self.player.on_error.append(self._on_error)

    def _on_error(self, track, message):
        title = track.title if track is not None else 'unknown track'
        self.last_error = {'message': f'{title}: {message}', 'time': time.time()}
        self.notify()

    # ------------------------------------------------------------------ #
    # Change notification for the event streams
    # ------------------------------------------------------------------ #
    def notify(self):
        with self._changed:
            self._changed.notify_all()

    def wait_for_change(self, timeout):
        with self._changed:
            self._changed.wait(timeout)

    # ------------------------------------------------------------------ #
    # State
    # ------------------------------------------------------------------ #
    def snapshot(self, include_tracklist=True):
        '''
        Current state as a JSON-serializable dict
        '''
        track = self.player.current_track
        try:
            position = self.player.position
            duration = self.player.duration
        except Exception:
            # mpv can refuse property access while shutting down
            position, duration = None, None
        if duration is None and track is not None: duration = track.duration
        info = {
            'state': self.player.state.name,
            'track': track_to_dict(track),
            'position': position,
            'duration': duration,
            'trackidx': self.tracklist.trackidx,
            'fetching': self.tracklist.is_fetching(),
            'error': self.last_error,
            # whether the current track is in the library (shown on the "save" button)
            'in_library': track is not None and track.ytid in self.library.songs,
        }
        if include_tracklist:
            info['tracklist'] = [track_to_dict(t) for t in list(self.tracklist.tracklist)]
        return info

    def tracklist_signature(self):
        '''
        Cheap value that changes whenever the track list changes.
        This is used to determine whether the track list should be sent
        to the browser or not (namely only when something changed).
        '''
        # note: titles are included, since they can change (when renamed in the library)
        return (self.tracklist.trackidx, tuple((t.ytid, t.title) for t in list(self.tracklist.tracklist)))

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def search(self, query):
        results = search(query)
        for result in results: self._known_results[result.ytid] = result
        return [track_to_dict(r) for r in results]

    def play(self, ytid):
        result = self._known_results.get(ytid)
        if result is None: return False
        with self._command_lock:
            self.controller.switch(Track.from_searchresult(result))
        self.notify()
        return True

    def queue(self, ytid, where='end'):
        '''
        Add a search result to the queue, without switching to it.
        where: 'end' (end of the queue), 'next' (right after the current track),
               or 'before-radio' (before the first automatically added track).
        If nothing is playing, the track starts playing.
        '''
        result = self._known_results.get(ytid)
        if result is None or where not in ('end', 'next', 'before-radio'): return False
        track = Track.from_searchresult(result)
        with self._command_lock:
            if where == 'next': self.controller.insert(track)
            else: self.controller.append(track, skip_auto=(where == 'before-radio'))
        self.notify()
        return True

    def library_info(self):
        '''
        All songs in the library (sorted by title) and all tags with their counts
        '''
        songs = [{'ytid': song.id, 'title': song.title, 'tags': sorted(song.tags)}
                 for song in self.library_songs()]
        return {'songs': songs, 'tags': self.library.get_tag_counts()}

    def library_songs(self, tag=None):
        '''
        Library songs that have the given tag (all songs if tag is None),
        sorted by title, in the same order as shown on the page
        '''
        ytids = self.library.select(all_of=[tag] if tag else [])
        songs = [self.library.songs[ytid] for ytid in ytids]
        return sorted(songs, key=lambda song: (song.title or '').casefold())

    def play_library(self, songs):
        '''
        Play the first of the given library songs, and queue the others after it.
        Note: this replaces the upcoming tracks in the queue (like a search result does);
              radio recommendations are only added after the last of these songs.
        '''
        if not songs: return False
        tracks = [Track.from_song(song) for song in songs]
        with self._command_lock: self.controller.switch(tracks)
        self.notify()
        return True

    def play_library_song(self, ytid):
        song = self.library.songs.get(ytid)
        if song is None: return False
        return self.play_library([song])

    def play_library_selection(self, tag=None):
        '''
        Play all library songs with the given tag (all songs if tag is None),
        in random order
        '''
        songs = self.library_songs(tag)
        random.shuffle(songs)
        return self.play_library(songs)

    def library_song_info(self, ytid):
        '''
        Whether a song is in the library, with its title, tags and date added,
        plus all tags in the library (to choose from)
        '''
        song = self.library.songs.get(ytid)
        return {
            'in_library': song is not None,
            'title': song.title if song is not None else None,
            'tags': sorted(song.tags) if song is not None else [],
            'date': song.date.strftime('%Y-%m-%d') if song is not None else None,
            'all_tags': self.library.get_tag_counts(),
        }

    def find_track(self, ytid):
        '''
        Find a track the page may refer to (current track, queue, or search results),
        for its title and duration
        '''
        track = self.player.current_track
        if track is not None and track.ytid == ytid: return track
        for track in list(self.tracklist.tracklist):
            if track.ytid == ytid: return track
        result = self._known_results.get(ytid)
        if result is not None: return Track.from_searchresult(result)
        return None

    def rename_tracks(self, ytid, title):
        '''
        Give the current track and the tracks in the queue with this id a new title
        '''
        tracks = list(self.tracklist.tracklist) + [self.player.current_track]
        for track in tracks:
            if track is not None and track.ytid == ytid: track.title = title

    def remove_library_song(self, ytid):
        '''
        Remove a song from the library.
        Returns False if the song is not in the library.
        Raises an exception if the library file could not be written.
        '''
        with self._library_lock:
            if ytid not in self.library.songs: return False
            self.library.remove(ytid)
            self.library.save()
        self.notify() # the "in library" status may have changed
        return True

    def save_library_song(self, ytid, tags, title=None):
        '''
        Add a song to the library with the given tags and title,
        or, if it is already in there, replace its tags and title with the given ones.
        If no title is given, the title of the track is used (for new songs),
        or the existing title is kept (for songs already in the library).
        Returns 'added' or 'updated', or None if the song is unknown.
        Raises an exception if the library file could not be written.
        '''
        with self._library_lock:
            if ytid in self.library.songs:
                self.library.set_tags(ytid, tags)
                if title: self.library.songs[ytid].title = title
                result = 'updated'
            else:
                track = self.find_track(ytid)
                if track is None: return None
                duration = track.duration
                # fall back to the duration mpv found while playing
                if duration is None and track is self.player.current_track: duration = self.player.duration
                if duration is not None: duration = round(duration)
                self.library.append(Song(ytid, title=title or track.title, duration=duration, tags=tags))
                result = 'added'
            self.library.save()
        # show the new title right away for this song in the player and queue
        if title: self.rename_tracks(ytid, title)
        self.notify() # the "in library" status may have changed
        return result

    def run_command(self, name):
        commands = {
            'toggle': self.player.toggle_pause,
            'next': self.controller.next,
            'previous': self.controller.previous,
            'stop': self.player.stop,
        }
        if name not in commands: return False
        with self._command_lock:
            commands[name]()
        self.notify()
        return True

    def close(self):
        self.closing = True
        self.notify()
        self.player.close()


class MuseRequestHandler(BaseHTTPRequestHandler):
    '''
    Translation layer between raw HTTP requests and the MuseWebApp.
    Translates HTTP requests into MuseWebApp calls.
    A new instance is created for every request (on its own thread).
    '''

    # set the MuseWebApp instance this object is connected to
    app = None # set in run_server

    # keep the terminal quiet (default prints every request)
    def log_message(self, format, *args):
        pass

    # ------------------------------------------------------------------ #
    # Routing
    # ------------------------------------------------------------------ #
    def do_GET(self):
        '''
        Handle an incoming GET request
        '''
        # get the GET request URL.
        # note: the GET URL decides what type of response should be sent.
        url = urlparse(self.path)
        if url.path == '/':
            # send static index html (the base web page layout)
            self.send_static('index.html')
        elif url.path.startswith('/static/'):
            # send static helper files needed by the web page
            self.send_static(url.path[len('/static/'):])
        elif url.path == '/api/state':
            # send full state of the MuseWebApp instance
            self.send_json(self.app.snapshot())
        elif url.path == '/api/events':
            # open a continuous stream
            # (this is used to send the MuseWebApp state every fixed time interval
            # and/or every time the state changes)
            self.send_events()
        elif url.path == '/api/connect':
            # send URL for other devices to connect
            self.send_json({'url': self.app.remote_url, 'qr': segno is not None})
        elif url.path == '/api/qr.svg':
            # make and send QR code for other devices to connect
            if self.app.remote_url is None or segno is None: return self.send_error(404)
            buffer = io.BytesIO()
            segno.make(self.app.remote_url, micro=False).save(buffer, kind='svg',
                    border=2, dark='#000', light='#fff', omitsize=True, xmldecl=False)
            self.send_bytes(buffer.getvalue(), 'image/svg+xml')
        elif url.path == '/api/library':
            # send all saved songs and tags
            self.send_json(self.app.library_info())
        elif url.path == '/api/library/song':
            # send the library info of one song
            ytid = parse_qs(url.query).get('ytid', [''])[0]
            self.send_json(self.app.library_song_info(ytid))
        elif url.path == '/api/search':
            # perform a youtube search and return the result
            query = parse_qs(url.query).get('q', [''])[0].strip()
            if not query: return self.send_json([])
            try: self.send_json(self.app.search(query))
            except Exception as exc: self.send_json({'error': str(exc)}, status=502)
        else:
            self.send_error(404)

    def do_POST(self):
        '''
        Handle an incoming POST request
        '''
        url = urlparse(self.path)
        if not url.path.startswith('/api/'): return self.send_error(404)
        name = url.path[len('/api/'):]
        if name == 'play':
            ok = self.app.play(self.read_json().get('ytid'))
        elif name == 'queue':
            body = self.read_json()
            ok = self.app.queue(body.get('ytid'), body.get('where', 'end'))
        elif name == 'library/play-song':
            ok = self.app.play_library_song(self.read_json().get('ytid'))
        elif name == 'library/play-selection':
            ok = self.app.play_library_selection(self.read_json().get('tag'))
        elif name == 'library/remove':
            try: ok = self.app.remove_library_song(self.read_json().get('ytid'))
            except Exception as exc:
                print(f'ERROR: could not save the library: {exc}')
                return self.send_json({'ok': False, 'error': 'the library could not be saved'}, status=500)
        elif name == 'library/save':
            body = self.read_json()
            tags = body.get('tags') or []
            if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
                return self.send_json({'ok': False, 'error': 'invalid tags'}, status=400)
            tags = [t for t in tags if t.strip()] # skip empty tags
            title = body.get('title')
            if title is not None and not isinstance(title, str):
                return self.send_json({'ok': False, 'error': 'invalid title'}, status=400)
            title = ' '.join(title.split()) if title else None # no stray or double spaces
            try: result = self.app.save_library_song(body.get('ytid'), tags, title=title)
            except Exception as exc:
                print(f'ERROR: could not save the library: {exc}')
                return self.send_json({'ok': False, 'error': 'the library could not be saved'}, status=500)
            if result is None: return self.send_json({'ok': False}, status=404)
            return self.send_json({'ok': True, 'result': result})
        else:
            ok = self.app.run_command(name)
        if ok: self.send_json({'ok': True})
        else: self.send_json({'ok': False}, status=404)

    # ------------------------------------------------------------------ #
    # Response helpers
    # ------------------------------------------------------------------ #
    def read_json(self):
        length = int(self.headers.get('Content-Length') or 0)
        if length == 0: return {}
        try: return json.loads(self.rfile.read(length))
        except ValueError: return {}

    def send_json(self, data, status=200):
        body = json.dumps(data).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_bytes(self, body, content_type):
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, name):
        # only serve plain files directly inside the static directory
        # (basename strips any '../' tricks)
        name = os.path.basename(name)
        path = os.path.join(STATIC_DIR, name)
        if not os.path.isfile(path): return self.send_error(404)
        with open(path, 'rb') as f: body = f.read()
        self.send_response(200)
        content_type = CONTENT_TYPES.get(os.path.splitext(name)[1], 'application/octet-stream')
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache') # always pick up edits
        self.end_headers()
        self.wfile.write(body)

    def send_events(self):
        '''
        Open a continuous data stream.
        Uses the "server-sent events" protocol: keep the response open and write a
        new piece once in a while; the browser side is configured to not wait
        for the response to finish, but to act on every new piece it recieves
        (flagged by newlines).
        In this case: write a 'data: <MuseWebApp state>' message on every change,
        and at least once per second.
        The track list is only included when it changed, to keep messages small.
        '''
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        last_signature = None
        try:
            while not self.app.closing:
                # check if tracklist changed
                signature = self.app.tracklist_signature()
                # make message to send
                data = self.app.snapshot(include_tracklist=(signature != last_signature))
                last_signature = signature
                # send message
                self.wfile.write(f'data: {json.dumps(data)}\n\n'.encode('utf-8'))
                self.wfile.flush()
                # wait one second or untils something changed
                # (whichever comes first)
                self.app.wait_for_change(timeout=1.0)
        except (BrokenPipeError, ConnectionResetError):
            pass # browser tab closed or reloaded


def get_lan_address():
    '''
    Best guess of this machine's address on the local network.
    '''
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('10.255.255.255', 1))
            return s.getsockname()[0]
    except OSError:
        return None


def parse_host(host):
    '''
    Translate the user-friendly host aliases into addresses:
    - 'localhost': 127.0.0.1, the loopback connection inside this device only.
    - 'all': 0.0.0.0, all addresses of this device, including on the local network.
    Any other value is assumed to be an address already, and returned as is.
    '''
    aliases = {'localhost': '127.0.0.1', 'all': '0.0.0.0'}
    return aliases.get(host, host)


def create_server(host, port, auto_start=8765, auto_tries=100):
    '''
    Create the HTTP server, listening on the given host and port.
    The port can be a number (as int or str), or 'auto', which picks the first
    free port counting up from auto_start (at most auto_tries ports are tried).
    '''

    # case of a fixed port
    if port != 'auto':
        try: port = int(port)
        except ValueError: raise ValueError(f'Invalid port {port!r}: must be a number or "auto".')
        if not 0 <= port <= 65535: raise ValueError(f'Invalid port {port}: must be between 0 and 65535.')
        return ThreadingHTTPServer((host, port), MuseRequestHandler)

    # case of automatic port
    for candidate in range(auto_start, auto_start + auto_tries):
        try:
            return ThreadingHTTPServer((host, candidate), MuseRequestHandler)
        except OSError as exc:
            # if it's an unrelated error, still raise it
            if exc.errno != errno.EADDRINUSE: raise
            # else continue with the next port to try
            else: pass
    raise OSError(errno.EADDRINUSE,
            f'No free port found between {auto_start} and {auto_start + auto_tries - 1}.')


def get_remote_url(host, port):
    '''
    Address other devices can use, or None if the server only listens locally
    '''
    if host in ('127.0.0.1', 'localhost', '::1'): return None
    if host in ('0.0.0.0', ''): host = get_lan_address()
    if host is None: return None
    return f'http://{host}:{port}'


def get_lock_path():
    '''
    Path of the file that makes sure only one Muse web server runs at a time.
    Preferably in the user's runtime directory (which is cleared on reboot),
    otherwise in the temporary directory (with the user id in the name,
    since that one is shared between users).
    '''
    directory = os.environ.get('XDG_RUNTIME_DIR') or tempfile.gettempdir()
    return os.path.join(directory, f'muse-web-{os.getuid()}.lock')


def claim_single_instance():
    '''
    Try to become the only running Muse web server.
    Returns:
    - (lock_file, None) if this process is now the only instance;
      keep lock_file open for as long as the server runs.
    - (None, port) if another instance is already running, on that port
      (port is None if it could not be read).
    How it works: the lock file is locked with flock, a lock that the
    operating system releases automatically when the process ends (even after
    a crash), so a file left over from an earlier run never blocks a new start.
    The running instance writes its port into the file, for others to read.
    '''
    lock_file = open(get_lock_path(), 'a+')
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return lock_file, None
    except BlockingIOError:
        pass # locked by another instance

    # read the port of the other instance
    # (retry for a few seconds, in case it is still starting up)
    for _ in range(50):
        lock_file.seek(0)
        content = lock_file.read().strip()
        if content.isdigit():
            lock_file.close()
            return None, int(content)
        time.sleep(0.1)
    lock_file.close()
    return None, None


def write_instance_port(lock_file, port):
    '''
    Write the port of this instance into the lock file
    '''
    lock_file.seek(0)
    lock_file.truncate()
    lock_file.write(str(port))
    lock_file.flush()


def has_display():
    '''
    Whether there is a graphical session to open a browser in.
    Without one (e.g. over ssh), python's webbrowser module falls back
    to text-mode browsers that would take over the terminal.
    '''
    return bool(os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))


def run_server(host='localhost', port=8765, open_browser=True, library_path=None):
    '''
    Start the web interface and block until Ctrl+C.
    If Muse is already running, open its page in the browser instead.
    Input arguments:
    - host: 'localhost' (this device only), 'all' (also other devices
      on the local network), or an explicit address.
    - port: port number, or 'auto' to pick the first free one from 8765 upwards.
    - open_browser: whether to open the page in the default browser.
    - library_path: JSON file with the library of saved songs
      (default: database/database.json in the Muse directory).
    '''

    # only one instance at a time: if another one is running,
    # just (re)open its page and stop here
    lock_file, running_port = claim_single_instance()
    if lock_file is None:
        if running_port is None:
            print('Muse seems to be running already, but its address could not be found.')
            return
        url = f'http://localhost:{running_port}'
        print(f'Muse is already running, at {url}')
        if open_browser and has_display():
            # note: not in a thread like below, since this process exits right away;
            #       the browser itself is started as an independent process.
            webbrowser.open(url)
        return

    # run the server; release the lock when done
    try: _run_server(lock_file, host=host, port=port, open_browser=open_browser,
                     library_path=library_path)
    finally: lock_file.close()


def _run_server(lock_file, host='localhost', port=8765, open_browser=True, library_path=None):
    '''
    Internal part of run_server, once this process holds the single-instance lock
    '''

    # create the server first, so that a port problem
    # is reported before the player is started.
    host = parse_host(host)
    try:
        server = create_server(host, port)
    except ValueError as exc:
        print(f'ERROR: {exc}')
        return
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE: raise
        if port == 'auto': print(f'ERROR: {exc.strerror}')
        else: print(f'ERROR: port {port} is already in use (is Muse already running?).'
                    + ' Choose another one with --port, or use --port auto.')
        return
    server.daemon_threads = True # don't wait for open event streams on exit
    port = server.server_address[1] # the actual port, in case it was picked automatically
    write_instance_port(lock_file, port) # so a second start can find this one

    # initialize the player etc.
    app = MuseWebApp(library_path=library_path or DEFAULT_LIBRARY)
    MuseRequestHandler.app = app
    app.remote_url = get_remote_url(host, port)
    local_url = f'http://localhost:{port}'

    # print where to connect
    print('=== Muse web interface ===')
    print(f'Open {local_url} in a browser.')
    if app.remote_url is not None:
        print(f'From other devices on your network: {app.remote_url}')
        if segno is not None:
            print('or scan this code with your phone:')
            segno.make(app.remote_url, micro=False).terminal(compact=True)
        else:
            print('(install the "segno" package to show a QR code here)')
    else:
        print('(use --host all to allow connections from other devices)')
    print('Press Ctrl+C to quit.')

    # open the page in the default browser
    # notes:
    # - only with a graphical session, see has_display.
    # - in a thread, since some browsers only return once they are closed.
    if open_browser and has_display():
        threading.Thread(target=webbrowser.open, args=(local_url,), daemon=True).start()

    # run until interrupted
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        app.close()
        server.server_close()
