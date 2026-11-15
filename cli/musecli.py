# Command line interface to the Muse audio player


# import external modules
import os
import sys
import six
import readline
from functools import partial

# import local modules
thisdir = os.path.dirname(__file__)
topdir = os.path.abspath(os.path.join(thisdir, '..'))
sys.path.append(topdir)
from python.docs import print_welcome
from python.search import cli_search_and_select
from python.track import Track
from python.tracklist import Tracklist
from python.player import Player
from python.controller import Controller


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


def search_and_play(controller):
    '''
    Search a song and start to play it
    '''

    # search track 
    searchresult = cli_search_and_select()
    if searchresult is None: return
    track = Track.from_searchresult(searchresult)
    
    # start playing selected track
    # note: this will stop any track that might have been playing already
    controller.switch(track)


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


def musecli_main():

    # print welcome
    print_welcome()

    # initialize player, track list, and controller
    player = Player()
    customize_player(player)
    tracklist = Tracklist(auto_append=True)
    controller = Controller(player=player, tracklist=tracklist)

    # search and play track
    search_and_play(controller)

    # define commands and their actions
    commands = {
        "p": player.toggle_pause,
        "s": player.stop,
        "search": partial(search_and_play, controller),
        "next": controller.next,
        "back": controller.previous,
        "view": partial(view_tracklist, tracklist, past_window=2, future_window=2),
        "view-full": partial(view_tracklist, tracklist)
    }

    # enter waiting loop for new commands
    while (cmd := six.moves.input("\r> ").strip()) != "q":
        if cmd in commands:
            commands[cmd]()

    # close
    player.close()
