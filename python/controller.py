# Controller class

# The controller class holds a tracklist and a player,
# and keeps them synchronized.


class Controller(object):

    def __init__(self, player=None, tracklist=None):
        if player is None: raise Exception('Player object is required.')
        if tracklist is None: raise Exception('Tracklist object is required.')
        self.player = player
        self.tracklist = tracklist

        # register some callbacks
        def on_track_end(*args):
            self.next()
        player.on_track_end.append(on_track_end)

    def next(self):
        '''
        Switch to next track in the track list
        '''
        track = self.tracklist.next()
        if track is not None: self.player.play(track)
        else: self.player.stop()

    def previous(self):
        '''
        Switch to previous track in the track list
        '''

        # if more than 5 seconds into the current song, restart the current one
        if self.player.position is not None and self.player.position > 5:
            self.player.play(self.player.current_track)
            return

        # find previous track
        previous_track = self.tracklist.previous()
        if previous_track is not None:
            self.player.play(previous_track)

    def switch(self, track):
        '''
        Switch to a new track provided by the user.
        Note: this clears all tracks beyond the current one from the queue,
              and switches from the current one to the new one.
        '''
        # parse tracks from either a list or a single track
        if isinstance(track, list):
            # in case an empty list was provided, do nothing.
            if len(track) == 0: return
            tracks = track
            firsttrack = track[0]
        else:
            tracks = [track]
            firsttrack = track
        # make the switch
        self.tracklist.switch(tracks)
        self.player.play(firsttrack)

    def insert(self, track, switch=False):
        '''
        Insert a new track provided by the user.
        Note: this inserts a new track right after the current one in the queue,
              and optionally switches to it, while preserving the rest of the queue.
        '''
        self.tracklist.insert(track)
        if switch: self.next()
        else: self.start_if_idle()

    def append(self, track, skip_auto=False):
        '''
        Append a new track provided by the user.
        Note: this appends a new track at the end of the queue,
              optionally before any auto-added tracks.
        '''
        self.tracklist.append(track, skip_auto=skip_auto)
        self.start_if_idle()

    def start_if_idle(self):
        '''
        If nothing is playing (nothing chosen yet, or the queue had run out),
        start playing the next track in the queue
        '''
        if self.player.current_track is None: self.next()
