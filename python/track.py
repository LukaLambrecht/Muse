# Track class definition


class Track(object):
    '''
    Track class definition
    '''

    def __init__(self, title=None, url=None, duration=None, ytid=None):
        self.title = title
        self.url = url
        self.duration = duration
        self.ytid = ytid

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
            ytid = song.id
        )
        return instance

    @classmethod
    def from_searchresult(self, searchresult):
        instance = Track(
            title = searchresult.title,
            url = searchresult.url,
            duration = searchresult.duration,
            ytid = searchresult.ytid
        )
        return instance
