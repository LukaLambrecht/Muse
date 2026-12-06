# Command line interface to the Muse audio player


# import external modules
import os
import sys
import random
import readline
from functools import partial

# import local modules
thisdir = os.path.dirname(__file__)
topdir = os.path.abspath(os.path.join(thisdir, '..'))
sys.path.append(topdir)
from python.search import cli_search_and_select
from python.track import Track
from python.tracklist import Tracklist
from python.player import Player
from python.controller import Controller
from python.library import load_library, selection_tags


DEFAULT_LIBRARY = os.path.join(topdir, 'database', 'database.json')


def customize_player(player):
    '''
    Customize the player object with callbacks
    '''

    # on state change callback
    def print_player_state(player):
        typed = readline.get_line_buffer()
        print(f"\r[{player.name}]\n> {typed}", end="", flush=True)
    player.on_state_change.append(lambda x: print_player_state(x))

    # on error callback
    player.on_error.append(lambda t, msg: print(f"\nError on {t.title}: {msg}"))


def search_and_play(controller, **kwargs):
    '''
    Search a song and start to play it.
    Note: extended to also allow adding/inserting in the queue
          without starting to play it right away.
    '''

    # search track 
    searchresult = cli_search_and_select(**kwargs)
    if searchresult is None: return
    song, action = searchresult
    track = Track.from_searchresult(song)
    
    # start playing selected track
    # note: this will stop any track that might have been playing already
    if action == 'switch':
        controller.switch(track)
        return

    # other options
    elif action == 'append':
        controller.append(track)
        return
    elif action == 'insert':
        controller.insert(track)
        return

    # fallback if action not recognized
    else:
        msg = f'Error: action "{action}" not recognized; skipping.'
        print(msg)


def select_and_play(controller, library, tag_selection=None):
    '''
    Library equivalent of search_and_play: select on tags and start playing.
    '''

    # first print available tags
    print_library(library)

    # input selection
    if tag_selection is None:
        print('Make a selection based on available tags,')
        print('combined with & (and), | (or), ! (not) and brackets.')
        print('Example: (tagA & tagB) | !tagC. Leave empty to cancel.')
        tag_selection = input('Selection:> ')
    if not tag_selection.strip(): return

    # get selected songs from library
    try:
        ytids = library.select_expr(tag_selection)
    except ValueError as exc:
        print(f'Error: invalid selection: {exc}.')
        return
    unknown = selection_tags(tag_selection) - set(library.get_tag_counts().keys())
    if unknown: print(f'Warning: unknown tag(s): {", ".join(sorted(unknown))}.')
    songs = [library.songs[ytid] for ytid in ytids]
    if len(songs) == 0: print('No songs found in selection.')
    else: print(f'Selected {len(songs)} songs; starting playlist.')

    # add to queue and start playing
    tracks = [Track.from_song(song) for song in songs]
    random.shuffle(tracks)
    controller.switch(tracks)


def view_tracklist(tracklist, past_window=None, future_window=None):
    '''
    Print (part of a) tracklist
    '''

    # initializations
    past_clip = False
    start_index = 0
    future_clip = False
    stop_index = None

    # get list to print
    if past_window is not None and tracklist.ntracks(only_past=True) > past_window:
        past_clip = True
        start_index = tracklist.trackidx - past_window
    if future_window is not None and tracklist.ntracks(only_future=True) > future_window:
        future_clip = True
        stop_index = tracklist.trackidx + future_window + 1
    toprint = tracklist.tracklist[start_index : stop_index]

    # do print
    current_idx = tracklist.trackidx - start_index
    if past_clip: print('      ...')
    for idx, track in enumerate(toprint):
        prefix = '-> ' if idx==current_idx else '   '
        print(prefix + track.to_short_string())
    if future_clip: print('      ...')


def print_library(library, path=None, full=False):
    '''
    Print currently loaded library
    '''

    # initializations
    pathstr = f' ({path})' if path is not None else ''
    nsongs = len(library.songs)
    print('--------------------')
    print(f'Current library{pathstr}: {nsongs} entries.')
    for tag, count in sorted(library.get_tag_counts().items()):
        print(f'  - {tag}: {count} entries')
    if full:
        print('  ----------')
        for songidx, (songid, song) in enumerate(library.songs.items()):
            title = song.title
            print(f'  {songidx+1}: {title}')
    print('--------------------')


def musecli_main(library_path=DEFAULT_LIBRARY):

    # print welcome
    print('--- Welcome to Muse ---')

    # initialize player, track list, and controller
    player = Player()
    customize_player(player)
    tracklist = Tracklist(auto_append=True)
    controller = Controller(player=player, tracklist=tracklist)

    # load library
    library = load_library(library_path or DEFAULT_LIBRARY, allow_missing=True)

    # define commands and their actions
    commands = {
        "p": (player.toggle_pause, "play / pause"),
        "s": (player.stop, "stop"),
        "q": (None, "quit"),
        "search": (partial(search_and_play, controller),
                   "search youtube; optionally use 'search [search terms]'."),
        "select": (partial(select_and_play, controller, library),
                   "choose song(s) from library; optionally use 'select [tag selection]'."),
        "next": (controller.next,
                 "skip to next song in queue"),
        "back": (controller.previous,
                 "skip to previous song in queue"),
        "view": (partial(view_tracklist, tracklist, past_window=2, future_window=2),
                 "view next chunk of track list"),
        "view full": (partial(view_tracklist, tracklist),
                      "view full track list"),
        "lib": (partial(print_library, library, path=library_path),
                "view library (tag view only)"),
        "lib full": (partial(print_library, library, path=library_path, full=True),
                     "view library (full view)")
    }

    # print allowed commands
    print('Instructions:')
    for cmd, (func, doc) in commands.items():
        print(f'  - "{cmd}" -> {doc}')

    # enter waiting loop for new commands
    while (cmd := input("\r> ").strip()) != "q":
        # parsing
        cmd = cmd.strip()
        cmd = ' '.join(cmd.split())
        # strip modifiers
        basecmd = cmd
        kwargs = {}
        if ' ' in cmd:
            basecmd, modifiers = cmd.split(' ', 1)
            # switch
            if basecmd in ['view', 'lib']: basecmd = cmd
            elif basecmd == 'search':
                kwargs["query"] = modifiers
            elif basecmd == 'select':
                kwargs["tag_selection"] = modifiers
        # pick correct action to perform
        if basecmd in commands.keys():
            func, doc = commands[basecmd]
            if func is None:
                print('Error: not yet implemented; skipping.')
                continue
            # execute chosen action
            func(**kwargs)
        else:
            print(f'Error: command "{cmd}" not recognized; skipping.')
            continue

    # close
    player.close()
