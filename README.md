# Muse

A minimalistic music player and YouTube wrapper.

### Introduction
Muse is a very minimalistic music player that wraps around YouTube.
It keeps YouTube's nice features (huge library, automatic playlists, etc.),
while skipping the ads and other annoying / superfluous bits.
To achieve this, Muse uses the [yt-dlp](https://pypi.org/project/yt-dlp/) package.

Muse comes both with a command line interface for hardcore users,
and a graphical interface in the web browser for regular people.
The web interface allows multiple devices to connect to the same player instance,
simply by flashing a QR code, so the queue can be modified by different users
as long as they are connected to the same local network.

### Installation
Clone this repository in a location of your choice as follows:
```
git clone https://github.com/LukaLambrecht/Muse.git
```

Install the required packages in a python virtual environment as follows:
```
./install.sh
```
You can rerun this to update those packages as well.
In particular, this might be needed once in a while for the `yt-dlp` package,
to keep up to date with YouTube's internal changes.

### How to run
For the most basic case, run as follows:
```
./muse.sh
```
Do `./muse.sh -h` to see a list of all options.
In particular, you can choose between the command line and graphical web interfaces.

### Command line interface
Start Muse in the command line interface mode as follows:
```
./muse.sh
```
(or add `--mode cli` to be explicit).

On startup, you should see something like this:

<img src="docs/screenshots/cli_start.png" width="500"/>

Type in some words to search for something to play, for example:

<img src="docs/screenshots/cli_search.png" width="500"/>

Enter the number of the desired option to start the audio. It looks like this:

<img src="docs/screenshots/cli_playing.png" width="500"/>

You can pause, skip to the next or previous song, or do a new search using the commands shown on startup.
Use `view` to show the queue (which is retrieved from YouTube's radio).

### Web interface
Start Muse in graphical (web) interface mode as follows:
```
./muse.sh --mode web
```
By default, only the device that runs Muse can connect to its server.
If you want the option to connect other devices, add the `--host all` option.
Note: this implies all users on your local network can connect to this Muse instance.

On startup, you should see a page like this:

<img src="docs/screenshots/web_start.png" width="800"/>

Use the search bar in the upper right hand corner to search for something to play, for example:

<img src="docs/screenshots/web_search.png" width="800"/>

Click the desired option to start the audio. It looks like this:

<img src="docs/screenshots/web_playing.png" width="800"/>

The list on the right hand side shows the queue (which is retrieved from YouTube's radio).
You can pause, skip to the next or previous song, or do a new search.

Click the button in the upper right hand corner to show a QR code;
you can scan this QR code with your phone to connect to the same web server and control Muse from there.
For devices without a camera, you can enter the shown address manually in the address bar in you web browser.

### Desktop icon
As an alternative to typing `./muse.sh <options>`, you can install a simple clickable Muse icon,
which will appear on the desktop and in the application menu.
To install this icon, run the following command:
```
./install-launcher.sh
```

Clicking the icon does the same as `./muse.sh --mode web --host all`:
it opens a terminal window (showing the address and QR code) and the web page.
Close the terminal window to stop Muse.
Only one instance of the web interface runs at a time:
clicking the icon again (or running `./muse.sh --mode web` again) while Muse is running
simply reopens the existing page in the browser.
Use `./install-launcher.sh --remove` to remove the icon again,
and rerun `./install-launcher.sh` in case you moved the Muse directory.

### Guidelines for remote access
Muse was originally meant to run in minimalistic environments,
in particular a Raspberry Pi with a tiny touchscreen attached.

For setting up Muse (`./install.sh`, `./install-launcher.sh`),
updating it (e.g. with `git pull`), the easiest way is via wireless ssh access
over a local network from a computer.

Once set up, no connection is needed and everything can be run with simple taps
on the Pi's touchscreen.

### Missing features
Some missing features that are planned to be added at some point.
- Adding / inserting a new song to the queue without switching to it right away.
- Keep track of which songs have been played already in this session and skip them if YouTube proposes them again.
- Saving songs to playlists to replay later.
