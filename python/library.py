# Library class for interfacing a database of saved songs


import os
import json
import threading
from datetime import datetime

CURRENT_DEFAULT_VERSION = 1


### static helper functions ###

def matches(tags, all_of=(), none_of=(), any_of=()):
    '''Whether a set of tags matches given criteria.'''
    if not isinstance(tags, set): tags = set(tags)
    if not set(all_of) <= tags: return False
    if set(none_of) & tags: return False
    if (any_of and not set(any_of) & tags): return False
    return True

def parse_tag(tag):
    '''Basic tag parsing'''
    parsed = tag.strip(' \n\t').replace(' ', '').lower()
    return parsed

def parse_tags(tags):
    '''Basic tag parsing on multiple provided tags'''
    return set([parse_tag(tag) for tag in tags])


### library classes ###

class Song(object):
    '''
    Internal object for use in library.
    '''
    
    def __init__(self, songid, title=None, duration=None, date=None, tags=None, datefmt=None):
        '''
        Initializer.
        Input arguments:
        - songid: unique identifier for this song, typically the youtube ID.
        - title: title of this song.
        - duration: duration of this song, in seconds.
        - date: date and time associated to this song (e.g. when it was added to the library).
          The date is supposed to be in the format "yyyy-mm-dd hh:mm:ss",
          but this can be modified by passing the datefmt argument.
          By the default, datetime.now() will be used (i.e. the time of the creation of this instance).
        - tags: set of tags assocated to this song (for dynamic selections).
        '''
        self.id = songid
        self.title = title
        self.duration = duration
        self.tags = set() if tags is None else parse_tags(tags)
        self.datefmt = "%Y-%m-%d %H:%M:%S" if datefmt is None else datefmt

        # date parsing
        if date is not None: self.date = datetime.strptime(date, self.datefmt)
        else: self.date = datetime.now()

    @classmethod
    def from_json_dict(cls, info):
        '''Make a Song object from a dict in json format.'''
        if not "id" in info.keys():
            raise Exception(f'Required key "id" not found. Provided dict is: {info}.')
        songid = info["id"]
        title = info.get("title", None)
        duration = info.get("duration", None)
        date = info.get("date", None)
        tags = info.get("tags", None)
        if tags is not None: tags = set(tags)
        return Song(songid, title=title, duration=duration, date=date, tags=tags)

    def to_json_dict(self):
        '''Make a dict representation in json format from a Song object.'''
        info = {
            "id": self.id,
            "title": self.title,
            "duration": self.duration,
            "date": self.date.strftime(self.datefmt),
            "tags": sorted(list(self.tags))
        }
        return info


class Library(object):

    def __init__(self, info, filepath=None):
        '''
        Initializer.
        Input arguments:
        - info: a dictionary containing all info in expected format.
        '''

        # store version and filepath
        self.version = info.get("version", CURRENT_DEFAULT_VERSION)
        self.filepath = filepath

        # make dict of songs
        self.songs = {}
        for songid, songinfo in info.get("songs", {}).items():
            if "id" not in songinfo.keys(): songinfo = dict(songinfo, id=songid)
            self.songs[songid] = Song.from_json_dict(songinfo)

        # create a lock to avoid corruption by concurrent operations
        self._lock = threading.RLock()

    ### loading and saving ###

    @classmethod
    def from_json(cls, jsonfile, allow_missing=False):
        '''Load library from a json file.'''
        if os.path.exists(jsonfile):
            with open(jsonfile, 'r') as f:
                info = json.load(f)
        elif allow_missing: info = {"version": CURRENT_DEFAULT_VERSION}
        else: raise Exception(f'File {jsonfile} does not exist.')
        return Library(info, filepath=jsonfile)

    def save(self, jsonfile=None):
        '''
        Save current library to a json file.
        Note: the writing is done atomically by first writing a temp file
              and them replacing the exiting file with it; this avoids file
              corruption if the process is interrupted midway.
        '''
        with self._lock:

            # make data to write
            songs = {}
            for songid, song in self.songs.items():
                songinfo = song.to_json_dict()
                _ = songinfo.pop("id")
                songs[songid] = songinfo
            info = {"version": self.version, "songs": songs}

            # choose file to write to
            if jsonfile is None:
                if self.filepath is None:
                    raise Exception('No jsonfile provided to write to.')
                else: jsonfile = self.filepath

            # write
            tmpfile = jsonfile + '.tmp'
            with open(tmpfile, 'w') as f:
                json.dump(info, f, indent=2)
            os.replace(tmpfile, jsonfile)

    ### basic getters ###

    def get_tag_counts(self):
        '''Get all tags in the library, plus their occurence counts.'''
        with self._lock:
            counts = {}
            for song in self.songs.values():
                for tag in song.tags:
                    if tag in counts.keys(): counts[tag] += 1
                    else: counts[tag] = 1
            return counts

    ### adding and removing songs ###

    def append(self, song):
        '''Append a song to the library.'''

        # parse song info to Song object if not yet done so
        if not isinstance(song, Song): song = Song.from_json_dict(song)

        # enable lock
        with self._lock:

            # check if the song id is already present
            if song.id in self.songs.keys():
                raise Exception(f'Song with ID {song.id} is already present.')

            # add to list
            self.songs[song.id] = song

    def remove(self, songid):
        '''Remove a song from the library.'''
        
        # enable lock
        with self._lock:

            # check if the song id is present
            if songid not in self.songs.keys():
                raise Exception(f'Song with ID {songid} not found.')

            # remove from list
            _ = self.songs.pop(songid)

    ### modifying tags ###

    def add_tag(self, songid, tag):
        '''Add tag to a song.'''
        with self._lock:
            self.songs[songid].tags.add(parse_tag(tag))

    def add_tags(self, songid, tags):
        '''Add multiple tags to a song.'''
        with self._lock:
            self.songs[songid].tags |= parse_tags(tags)

    def set_tags(self, songid, tags):
        '''Set tags for a song.'''
        with self._lock:
            self.songs[songid].tags = parse_tags(tags)

    def remove_tag(self, songid, tag):
        '''Remove tag from a song.'''
        with self._lock:
            self.songs[songid].tags.discard(parse_tag(tag))

    def delete_tag(self, tag):
        '''Delete all occurences of a tag.'''
        with self._lock:
            for songid in self.songs.keys():
                self.remove_tag(songid, tag)

    ### selection by tags ###

    def select(self, **kwargs):
        '''
        Select all songs matching criteria.
        Returns list of selected IDs.
        '''
        with self._lock:
            # parse tags
            kwargs = {key: parse_tags(val) for key, val in kwargs.items()}
            # do selection
            selected = []
            for songid, song in self.songs.items():
                if matches(song.tags, **kwargs): selected.append(songid)
            return selected
