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
from python.player import Player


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


def search_and_play(player):
    '''
    Search a song and start to play it
    '''

    # search track 
    searchresult = cli_search_and_select()
    if searchresult is None: return
    track = Track.from_searchresult(searchresult)
    
    # start playing selected track
    # note: this will stop any track that might have been playing already
    player.play(track)


def musecli_main():

    # print welcome
    print_welcome()

    # initialize player
    player = Player()
    customize_player(player)

    # search and play track
    search_and_play(player)

    # define commands and their actions
    commands = {
        "p": player.toggle_pause,
        "q": player.stop,
        "s": partial(search_and_play, player)
    }

    # enter waiting loop for new commands
    while (cmd := six.moves.input("\r> ").strip()) != "q":
        if cmd in commands:
            commands[cmd]()

    # close
    player.close()
