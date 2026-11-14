# Command line interface to the Muse audio player


# import external modules
import os
import sys
import six
import readline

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
    def print_player_state(player):
        typed = readline.get_line_buffer()
        print(f"\r[{player.name}]\n> {typed}", end="", flush=True)
    player.on_state_change.append(lambda x: print_player_state(x))
    player.on_error.append(lambda t, msg: print(f"\nError on {t.title}: {msg}"))


def musecli_main():

    # print welcome
    print_welcome()

    # search track
    searchresult = cli_search_and_select()
    if searchresult is None: sys.exit()
    track = Track.from_searchresult(searchresult)
    
    # initialize player
    player = Player()
    customize_player(player)

    # play selected track
    player.play(track)

    # define commands and their actions
    commands = {
        "p": player.toggle_pause,
        "s": player.stop,
    }

    # enter waiting loop for new commands
    while (cmd := six.moves.input("\r> ").strip()) != "q":
        if cmd in commands:
            commands[cmd]()

    # close
    player.close()
