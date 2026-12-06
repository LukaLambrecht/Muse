# Tools for interacting with the search function


import os
import sys
import yt_dlp


class SearchResult(object):
    '''
    Basic object returned by search functions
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
    def from_ytdlp_query_result(self, query_result):
        '''
        Initializer from yt_dlp query result entry
        '''
        instance = SearchResult(
            title = query_result["title"],
            url = query_result["url"],
            duration = query_result.get("duration"),
            ytid = query_result["id"]
        )
        return instance


def ytdlp_query(query, **kwargs):
    '''
    Execute a query with yt_dlp.YoutubeDL.extract_info.
    Note: the provided query is assumed to be valid;
          see helper functions below for query formatting
          for specific cases.
    Note: if the query did not return any valid results,
          and empty list is returned.
    '''

    # define default search options
    opts = {
        "quiet": True,
        "extract_flat": True
    }

    # update search options with provided arguments
    opts.update(kwargs)

    # execute query
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(query, download=False)

    # make a list of results
    results = []
    if "entries" in info.keys():
        results = [SearchResult.from_ytdlp_query_result(entry) for entry in info["entries"]]
    return results


def search(query, max_results=10, **kwargs):
    '''
    Execute a free-text query and return the results
    '''
    querystr = f'ytsearch{max_results}:{query}'
    return ytdlp_query(querystr, **kwargs)


def get_radio_playlist(ytid, max_results=10, **kwargs):
    '''
    Extract youtube's radio playlist starting from a provided track ID.
    Note: the seed id is excluded from the returned results.
    '''

    # make query and options
    querystr = f'https://www.youtube.com/watch?v={ytid}&list=RD{ytid}'
    opts = {"playlist_items": f'2-{max_results+1}'}
    opts.update(kwargs)

    # execute query
    return ytdlp_query(querystr, **opts)


def cli_search_and_select(query=None, **search_kwargs):
    '''
    Manage a CLI search and select procedure
    '''

    # input search query
    if query is None: query = input('Search:> ')

    # execute the search
    results = search(query, **search_kwargs)

    # print search results
    print('--------------------')
    print('Search results:')
    for idx, result in enumerate(results): print(f'{idx+1}: {result.to_short_string()}')
    print('--------------------')

    # input next action
    actions = 'Actions:\n'
    actions += '  - <number>   -> select this song and switch to it.\n'
    actions += '  - <number> a -> append to queue.\n'
    actions += '  - <number> i -> insert in queue.\n'
    actions += '  - q          -> cancel.\n'
    actions += '  - n          -> new search.'
    print(actions)
    choice = input('Choice:> ')
    choice = choice.strip(' \n\t').lower()
    flavour = None
    if ' ' in choice: choice, flavour = choice.split(' ', 1)

    # switch next action
    if choice=='n': return cli_search_and_select(**search_kwargs)
    elif choice=='q': return None
    else:
        try:
            songidx = int(choice) - 1
            song = results[songidx]
        except:
            print('Error: invalid index; skipping.')
            return None
        action = 'switch'
        if flavour == 'a': action = 'append'
        elif flavour == 'i': action = 'insert'
        return (song, action)
