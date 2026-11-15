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
        return f'{self.title} ({self.duration}s)'

    @classmethod
    def from_searchresult(self, searchresult):
        instance = Track(
            title = searchresult.title,
            url = searchresult.url,
            duration = searchresult.duration,
            ytid = searchresult.ytid
        )
        return instance
