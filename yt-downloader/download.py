# Download audio from YouTube to local disk.
#
# Standalone tool: it does not use any other part of Muse.
# It can download either:
# - one or more songs given by their url, e.g.:
#   python download.py -u https://www.youtube.com/watch?v=...
# - (parts of) a Muse library, i.e. a database json file, e.g.:
#   python download.py -d ../database/music.json -t cd7 cd8 -o ~/Music/muse
#   (with tags, only songs that have at least one of the tags are downloaded;
#    without tags, all songs in the library are downloaded).
#
# Files that already exist in the provided output folder are skipped,
# so an interrupted download can simply be restarted.


import os
import sys
import re
import json
import argparse
import yt_dlp
from yt_dlp.utils import sanitize_filename


def clean_tag(tag):
    '''
    Same tag clean-up as the Muse library does (lowercase, no spaces),
    so that tags given on the command line match the ones in the file.
    '''
    return re.sub(r'[\s()&|!]', '', tag).lower()


def read_library(path, tags=None):
    '''
    Read the songs from a Muse library (database json file).
    If tags are given, only keep songs that have at least one of them.
    Returns a list of (youtube id, title) tuples, sorted by title.
    '''
    with open(path, 'r') as f:
        info = json.load(f)
    wanted = None if not tags else {clean_tag(tag) for tag in tags}
    songs = []
    for ytid, song in info.get('songs', {}).items():
        if wanted is not None and not wanted & set(song.get('tags', [])): continue
        songs.append((ytid, song.get('title') or ytid))
    return sorted(songs, key=lambda song: song[1].casefold())


class QuietLogger(object):
    '''
    Swallow yt-dlp's own messages; errors are reported in the summary instead
    '''
    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def download_audio(url, outdir='.', filename=None):
    '''
    Download the audio of one YouTube video.
    Input arguments:
    - url: url of the video.
    - outdir: directory to write to.
    - filename: file name without extension (default: the YouTube title).
    Returns 'downloaded' or 'skipped' (if the file exists already).
    '''
    # name of the output file; the extension is filled in by yt-dlp.
    # note: a fixed name is used as a template, so '%' must be escaped,
    #       and characters that are not allowed in file names are replaced.
    name = '%(title)s' if filename is None else sanitize_filename(filename).replace('%', '%%')
    config = {
        'format': 'bestaudio/best',
        'outtmpl': os.path.join(outdir, f'{name}.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
        'noprogress': True,
        'logger': QuietLogger(),
    }
    with yt_dlp.YoutubeDL(config) as ydl:
        # first look up the video (without downloading) to find the file name,
        # then download it, unless that file is there already
        info = ydl.extract_info(url, download=False)
        path = ydl.prepare_filename(info)
        if os.path.exists(path): return 'skipped'
        ydl.process_info(info)
    return 'downloaded'


def download_all(items, outdir='.', dry_run=False):
    '''
    Download a list of (url, file name) pairs (file name can be None),
    continuing with the next one if one of them fails.
    '''
    os.makedirs(outdir, exist_ok=True)
    counts = {'downloaded': 0, 'skipped': 0, 'failed': 0}
    failed = []
    for i, (url, filename) in enumerate(items, 1):
        label = filename or url
        if dry_run:
            print(f'[{i}/{len(items)}] would download: {label}')
            continue
        print(f'[{i}/{len(items)}] {label} ... ', end='', flush=True)
        try:
            result = download_audio(url, outdir=outdir, filename=filename)
        except Exception as exc:
            result = 'failed'
            failed.append((label, url, exc))
        counts[result] += 1
        print(result)

    # summary
    if dry_run: return
    print(f'Done: {counts["downloaded"]} downloaded, {counts["skipped"]} skipped (already there),'
          f' {counts["failed"]} failed.')
    for label, url, exc in failed:
        message = str(exc).removeprefix('ERROR: ')
        print(f'  failed: {label}' + (f' ({url})' if label != url else '') + f': {message}')


if __name__=='__main__':

    # read command line args
    parser = argparse.ArgumentParser(description='Download audio from YouTube to local disk.')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('-u', '--url', nargs='+',
                        help='Url(s) of the YouTube video(s) to download.')
    source.add_argument('-d', '--database',
                        help='Muse library (database json file) to download songs from.')
    parser.add_argument('-t', '--tags', nargs='+', default=None,
                        help='With --database: only download songs with at least one of these tags.'
                        +' Default: all songs.')
    parser.add_argument('-o', '--outdir', default='.',
                        help='Directory to download to (created if needed). Default: current directory.')
    parser.add_argument('-n', '--dry-run', action='store_true',
                        help='Only list what would be downloaded.')
    args = parser.parse_args()
    if args.tags and not args.database: parser.error('--tags can only be used with --database')

    # make the list of things to download
    if args.url:
        items = [(url, None) for url in args.url]
    else:
        songs = read_library(args.database, tags=args.tags)
        if not songs:
            print('No songs found' + (f' with tags {", ".join(args.tags)}.' if args.tags else '.'))
            sys.exit(1)
        items = [(f'https://www.youtube.com/watch?v={ytid}', title) for ytid, title in songs]

    # download
    download_all(items, outdir=args.outdir, dry_run=args.dry_run)
