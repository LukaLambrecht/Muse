import os
import sys
import yt_dlp
import argparse


def download_youtube_audio(url, config):
    with yt_dlp.YoutubeDL(config) as dl:
        info_dict = dl.extract_info(url)
        title = info_dict['title']
        dl.download(url)


if __name__=='__main__':

    # read command line args
    parser = argparse.ArgumentParser()
    parser.add_argument('-u', '--url', required=True)
    args = parser.parse_args()

    # define config for youtube downloader
    config = {
        'format': 'bestaudio',
        'outtmpl': '%(title)s.webm'
    }

    # download
    download_youtube_audio(args.url, config)
