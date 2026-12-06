# Track class definition


class Track(object):
    '''
    Track class definition
    '''

    def __init__(self, title=None, url=None, duration=None, ytid=None, origin='user'):
        '''
        Initializer.
        Input arguments:
        - title, url, duration (in seconds), ytid (youtube id): info of the track.
        - origin: how the track was added to the queue, one of:
          'user' (chosen by the user, e.g. from a search),
          'library' (from the library of saved songs),
          'radio' (added automatically from youtube's radio playlist).
        '''
        self.title = title
        self.url = url
        self.duration = duration
        self.ytid = ytid
        self.origin = origin

    def to_dict(self):
        return {attr: getattr(self, attr) for attr in vars(self)}

    def __str__(self):
        return str(self.to_dict())

    def to_short_string(self):
        if self.duration is None: return f'{self.title}'
        return f'{self.title} ({self.duration}s)'

    @classmethod
    def from_song(cls, song):
        '''
        Make a Track from a library Song
        (which only stores the youtube id, so the url is built from it)
        '''
        instance = Track(
            title = song.title,
            url = f'https://www.youtube.com/watch?v={song.id}',
            duration = song.duration,
            ytid = song.id,
            origin = 'library'
        )
        return instance

    @classmethod
    def from_searchresult(self, searchresult, origin='user'):
        instance = Track(
            title = searchresult.title,
            url = searchresult.url,
            duration = searchresult.duration,
            ytid = searchresult.ytid,
            origin = origin
        )
        return instance
