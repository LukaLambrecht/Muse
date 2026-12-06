# Main dispatcher


import argparse


if __name__=='__main__':

    # read command line args
    parser = argparse.ArgumentParser(description='Muse audio player')
    parser.add_argument('-m', '--mode', default='cli', choices=['cli', 'web'],
                        help='Interface to start. Choose from "cli" or "web". Default: "cli".')
    parser.add_argument('--host', default='localhost',
                        help='Address to listen on (web mode only).'
                        +' You can use "localhost" as an alias for 127.0.0.1:'
                        +' a virtual loopback connection inside this device'
                        +' (requires no network, remote connection disabled).'
                        +' You can also use "all" as an alias for 0.0.0.0:'
                        +' listen to all addresses, both the localhost and the'
                        +' current IP address on local network.'
                        +' Default: "localhost".')
    parser.add_argument('--port', default='auto',
                        help='Port to listen on (web mode only).'
                        +' You can use "auto" to pick a free port automatically.'
                        +' Default: "auto".')
    parser.add_argument('--no-browser', action='store_true',
                        help='web mode only: do not open the page in a browser automatically')
    parser.add_argument('--library', default=None,
                        help='JSON file with the library of saved songs.'
                        +' If the file does not exist, Muse starts with an empty library.'
                        +' Note: when started with muse.sh, relative paths are relative'
                        +' to the Muse directory.'
                        +' Default: database/database.json in the Muse directory.')
    args = parser.parse_args()

    # start the requested interface
    # (imported here, so each mode only loads what it needs)
    if args.mode == 'web':
        from web.server import run_server
        run_server(host=args.host, port=args.port, open_browser=not args.no_browser,
                   library_path=args.library)
    else:
        from cli.musecli import musecli_main
        musecli_main(library_path=args.library)
