# Tools for interacting with the search function


import os
import sys
import six
import yt_dlp


class SearchResult(object):
    '''
    Basic object returned by search functions
    '''

    def __init__(self, title=None, url=None, duration=None):
        self.title = title
        self.url = url
        self.duration = duration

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
            duration = query_result.get("duration")
        )
        return instance


def search(query, max_results=10, **kwargs):
    '''
    Execute a query and return the results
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
        info = ydl.extract_info(f'ytsearch{max_results}:{query}', download=False)

    # make a list of results
    results = [SearchResult.from_ytdlp_query_result(entry) for entry in info["entries"]]
    return results


def cli_search_and_select(**search_kwargs):
    '''
    Manage a CLI search and select procedure
    '''

    # input search query
    query = six.moves.input('Search: ')

    # execute the search
    results = search(query, **search_kwargs)

    # print search results
    print('Search results:')
    for idx, result in enumerate(results): print(f'{idx+1}: {result.to_short_string()}')

    # input next action
    print('Type a number to select, or q to cancel, or n for a new search.')
    choice = six.moves.input('Choice: ')

    # switch next action
    if choice=='n': return cli_search_and_select(**search_kwargs)
    elif choice=='q': return None
    else: return results[int(choice)-1]
