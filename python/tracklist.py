# Queue definition as list of tracks


# import external modules
import os
import sys
import time
import threading

# import local modules
thisdir = os.path.dirname(__file__)
topdir = os.path.abspath(os.path.join(thisdir, '..'))
sys.path.append(topdir)
from python.search import get_radio_playlist
from python.track import Track


class Tracklist(object):

    def __init__(self, auto_append=False):
        self.tracklist = []
        self.trackidx = -1
        self.auto_append = auto_append
        
        # internals
        # initialize a (reentrant) lock for multithreading work
        self._lock = threading.RLock()
        # initialize a separate thread for fetching work
        self._fetch_thread = None

    def to_dict(self):
        info = {attr: getattr(self, attr) for attr in vars(self)}
        info.pop("tracklist")
        info["ntracks"] = len(self.tracklist)
        return info

    def __str__(self):
        return str(self.to_dict())

    def ntracks(self, only_past=False, only_future=False):
        ntracks = len(self.tracklist)
        if only_past: ntracks = max(self.trackidx, 0)
        elif only_future: ntracks -= (self.trackidx + 1)
        return ntracks

    def append(self, track, skip_auto=False):
        '''
        Add a track at the end of the queue.
        With skip_auto, add it before the first upcoming track that was added
        automatically (youtube radio) instead, or at the end if there is none.
        '''
        with self._lock:
            position = len(self.tracklist)
            if skip_auto:
                for idx in range(self.trackidx + 1, len(self.tracklist)):
                    if getattr(self.tracklist[idx], 'origin', None) == 'radio':
                        position = idx
                        break
            self.tracklist.insert(position, track)

    def insert(self, track):
        '''
        Add a track right after the current one, keeping the rest of the queue
        '''
        with self._lock:
            self.tracklist.insert(self.trackidx + 1, track)

    def next(self):
        '''
        Point to next track and return it
        '''

        # basic case when a next track is available
        if len(self.tracklist) > self.trackidx + 1:
            self.trackidx += 1
            self.check_append_radio()
            return self.tracklist[self.trackidx]

        # check if fetching is in progress, and if so, wait until it finishes
        if self.is_fetching():
            while self.is_fetching():
                print('Fetching...', end='\r')
                time.sleep(0.5)
            print()
            return self.next()

        # else do nothing
        else:
            print('WARNING in Tracklist.next: queue is exhausted.')
            return None

    def previous(self):
        '''
        Point to previous track and return it
        '''
        if self.trackidx > 0:
            self.trackidx -= 1
            return self.tracklist[self.trackidx]
        else:
            print('WARNING in Tracklist.previous: already at oldest.')
            return None

    def switch(self, track):
        '''
        Remove all future tracks from the queue,
        insert a new track after the current one,
        and point to it.
        '''
        with self._lock:
            # parse tracks from either a list or a single track
            tracks_to_add = track if isinstance(track, list) else [track]
            # remove all tracks in the current list beyond the currently selected one
            self.tracklist = self.tracklist[:self.trackidx+1]
            # add tracks
            for track in tracks_to_add: self.tracklist.append(track)
            self.trackidx += 1
            self.check_append_radio()

    def fetch_append_radio(self, seed_id, max_append=5):
        '''
        Fetch the automatic youtube radio mix and append a bunch of them.
        Input arguments:
        - seed_id: track id of the seed track for which to fetch the radio playlist.
        - max_append: maximum number of tracks to append.
        '''

        # check seed id
        if seed_id is None:
            print(f'WARNING in Tracklist.fetch_append_radio: invalid seed track ID.')
            return

        # get radio playlist
        results = get_radio_playlist(seed_id, max_results=max_append)
        if len(results) == 0:
            print(f'WARNING in Tracklist.fetch_append_radio: radio playlist is empty.')
            return

        # add to queue
        with self._lock:
            for result in results:
                self.tracklist.append(Track.from_searchresult(result, origin='radio'))

    def check_append_radio(self, **kwargs):
        '''
        Check if conditions are met to call append_radio, and if so, do so.
        '''
        if not self.auto_append: return
        with self._lock:
            # note: check and retrieve indices under a lock to avoid race conditions,
            # but the actual fetching is done in a separate thread outside the lock.
            if self.trackidx < 0: return
            if self.trackidx < len(self.tracklist) - 1: return
            if self.is_fetching(): return
            seed_id = self.tracklist[self.trackidx].ytid
        # start the fetching on a worker thread
        self._fetch_thread = threading.Thread(
            target = self.fetch_append_radio,
            args = (seed_id,),
            daemon = True
        )
        self._fetch_thread.start()

    def is_fetching(self):
        return (self._fetch_thread is not None and self._fetch_thread.is_alive())
