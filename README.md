# spotify-importer

Imports your whole Spotify listening history into [Last.fm](https://www.last.fm), a little each day, until it's all there.

This was my first Python script. It uses only Python's standard library, so there's nothing to install with pip.

## What it does

1. Reads your Spotify **Extended Streaming History** files (every year you've had an account).
2. Keeps only real listens:
   - played for more than 30 seconds
   - has an artist and a track name (skips podcasts and removed songs)
   - not from a private (incognito) session
3. Sorts them oldest first.
4. Waits for an internet connection, if there isn't one yet.
5. Sends up to 2,800 per run to Last.fm, in groups of 50, then saves where it stopped.
6. Prints any play Last.fm refuses, with the reason.
7. The next run picks up right after the last play that got through.

### Important: the dates are not your real listening dates

Last.fm ignores scrobbles older than about two weeks, and only accepts around 2,800 scrobbles per day. So instead of the real Spotify dates, each run spreads its plays **evenly across the time since the last run** (usually the last 24 hours, about 31 seconds apart). The **order** of your history is kept, and so are your play counts, but the timestamps on Last.fm are the import dates.

With about 220,000 plays, the whole import takes roughly 80 daily runs.

## What you need

- Python 3
- A Last.fm account
- A Last.fm API account (free): create one at <https://www.last.fm/api/account/create> to get an **API key** and **shared secret**
- Your Spotify Extended Streaming History: request it from Spotify's **Account → Privacy** page and pick "Extended streaming history." It can take a few weeks to arrive.

## Setup

**1. Put the Spotify files in place.** Copy the `Streaming_History_Audio_*.json` files into a folder called `spotify-data` in your home folder:

```
~/spotify-data/Streaming_History_Audio_2017.json
~/spotify-data/Streaming_History_Audio_2018.json
...
```

Only the `Audio` files are used. The video files and other account files can be left out.

**2. Create `config.json`** in the project folder with your Last.fm API details:

```json
{
  "api_key": "YOUR-API-KEY",
  "api_secret": "YOUR-SHARED-SECRET"
}
```

This file is in `.gitignore`, so it never gets uploaded. Never share it.

**3. Try a dry run.** At the top of `importer.py`, set:

```python
DRY_RUN = True
```

Then run it from the project folder:

```bash
cd ~/spotify-importer
python3 importer.py
```

The first time, it prints a link. Open it, allow access on Last.fm, then press Enter. The script saves a **session key** into `config.json`, so you only do this once.

In dry-run mode it prints what it **would** send (`Would send 50 scrobbles, starting with ...`) without sending anything.

**4. Do it for real.** Set `DRY_RUN = False` and run it again. You should see lines like:

```
Sent group starting at 0: accepted 50, ignored 0
```

## Settings

At the top of `importer.py`:

| Setting | What it does |
|---|---|
| `DAILY_LIMIT` | How many plays to send per run. Keep it at 2,800 or lower. |
| `DRY_RUN` | `True` = only print what would be sent. `False` = actually send. |

## Running it every day

Run it **once a day**. The script protects itself:

- **Ran it less than 20 hours ago?** It stops before sending anything, so plays don't get squeezed into a short window.
- **Skipped some days?** The next run fills the gap, but never places plays more than 13 days back (Last.fm's limit).
- **Hit Last.fm's daily limit?** It stops, saves the exact spot, and continues next time.
- **Last.fm busy (errors 11 or 16)?** It waits 30 seconds and tries again, up to 3 times.
- **Login stopped working (error 9)?** It tells you to delete `session_key` from `config.json` and run again to log in.
- **No internet?** Before logging in, it checks every 30 seconds for up to 30 minutes, printing `No internet yet. Connect to Wi-Fi or your hotspot...`. That leaves time to connect (handy right after the Mac wakes up, or on a phone hotspot). If there's still no internet after 30 minutes, it stops without sending anything.
- **Last.fm refused a play?** It prints the song and Last.fm's reason code, for example:

  ```
  Sent group starting at 2700: accepted 49, ignored 1
  ignored: Some Artist - Some Song (reason code 1)
  ```

  | Code | Meaning |
  |---|---|
  | 1 | Artist name ignored (Last.fm doesn't trust it) |
  | 2 | Track name ignored |
  | 3 | Timestamp too old |
  | 4 | Timestamp in the future |

  An occasional ignored play is normal. Code 5 (daily limit) isn't listed this way, because it's handled by stopping and saving progress.

Progress is saved after every group of 50, so a crash never loses more than one group or sends anything twice.

### Automatic runs on a Mac (optional)

macOS's built-in scheduler, **launchd**, can run it every evening. Note that macOS blocks scheduled jobs from reading the **Desktop**, **Documents** and **Downloads** folders, so keep both `spotify-importer` and `spotify-data` directly in your home folder.

Create `~/Library/LaunchAgents/local.spotify-importer.plist`, replacing `YOUR-USERNAME` with your Mac username and the Python path with the output of `which python3`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>local.spotify-importer</string>
    <key>ProgramArguments</key>
    <array>
        <string>/opt/homebrew/bin/python3</string>
        <string>-u</string>
        <string>importer.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>/Users/YOUR-USERNAME/spotify-importer</string>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>21</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>/Users/YOUR-USERNAME/spotify-importer/importer.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/YOUR-USERNAME/spotify-importer/importer.log</string>
</dict>
</plist>
```

Check it, turn it on, and test it:

```bash
plutil -lint ~/Library/LaunchAgents/local.spotify-importer.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.spotify-importer.plist
launchctl kickstart gui/$(id -u)/local.spotify-importer
```

See the latest output:

```bash
tail -n 20 ~/spotify-importer/importer.log
```

List every run, one line each:

```bash
grep "Run started" ~/spotify-importer/importer.log
```

Find plays Last.fm refused:

```bash
grep "ignored:" ~/spotify-importer/importer.log
```

Turn it off:

```bash
launchctl bootout gui/$(id -u)/local.spotify-importer
```

If the Mac is asleep at 9 pm, the job runs when it wakes, and then waits up to 30 minutes for you to connect to the internet. If the Mac is off, or there's no internet within 30 minutes, nothing is sent that day. Run it by hand later (`python3 importer.py` from the project folder); the 20-hour check stops it from running twice.

## Files

| File | What it is | On GitHub? |
|---|---|---|
| `importer.py` | The script | Yes |
| `config.json` | API key, shared secret, session key | **No** (gitignored) |
| `progress.json` | Which play to send next, and when the last run ended | No |
| `importer.log` | Output from automatic runs | No |
| `~/spotify-data/` | Your Spotify files (contain personal data) | No, kept outside the project |

## Things to know

- **Don't change the files in `spotify-data` until the import is finished.** Progress is saved as a position in the sorted list. Adding or removing files would shift it, and plays would be skipped or sent twice.
- **It doesn't check what's already on Last.fm.** If you also scrobbled live from Spotify, those listens will appear twice: once from the live scrobble, once from the import.
- **Imported plays mix in with your current listening** on your Last.fm timeline, since they're placed in the last day.
- Once everything is sent, it prints `All plays have been scrobbled :D` and stops. You can then turn off the automatic run.
