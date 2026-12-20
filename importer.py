import json
from pathlib import Path
from datetime import datetime, timedelta
import sys
import hashlib
import urllib.parse
import urllib.request
import urllib.error
import time
import socket
print("Run started at", datetime.now())
DAILY_LIMIT = 2800
DRY_RUN = False
with open("config.json", encoding="utf-8") as f:
    config = json.load(f)

API_KEY = config['api_key']
API_SECRET = config['api_secret']
def sign(params):
    joined = ""
    for name in sorted(params):
        joined = joined + name + params[name]
    joined = joined + API_SECRET
    return hashlib.md5(joined.encode("utf-8")).hexdigest()
print(len(API_KEY), len(API_SECRET))

def describe(play):
    message = f"{play['master_metadata_album_artist_name']} - {play['master_metadata_track_name']}"
    return message

def get_start(play):
    return play['startTime']

def save_progress(next_index, last_end):
    progress = {'next_index': next_index, 'last_end': last_end.isoformat()}
    with open("progress.json", "w", encoding="utf-8") as f:
        json.dump(progress, f)

def internet_is_up():
    try: 
        socket.gethostbyname("ws.audioscrobbler.com")
        return True
    except OSError:
        return False

def count_before_limit(reply):
    results = reply['scrobbles']['scrobble']
    if not isinstance(results, list):
        results = [results]
    k = 0
    for result in results:
        if result['ignoredMessage']['code'] == '5':
            return k
        k = k + 1
    return None

def report_ignored(reply, group):
    results = reply['scrobbles']['scrobble']
    if not isinstance(results, list):
        results = [results]
    k = 0
    for result in results:
        code = result['ignoredMessage']['code']
        if code != '0' and code != '5':
            print(f"ignored: {describe(group[k])} (reason code {code})")
        k = k + 1

folder = Path.home() / "spotify-data"
all_plays = []
for file in sorted(folder.glob("Streaming_History_Audio*.json")):
    print(file.name)
    with open(file, encoding="utf-8") as f:
        batch = json.load(f)
    all_plays.extend(batch)
print(len(all_plays))

good_plays = []
for play in all_plays:
    artistName = play['master_metadata_album_artist_name']
    trackName = play['master_metadata_track_name']
    msPlayed = play['ms_played']
    if msPlayed > 30000 and artistName is not None and trackName is not None and not play['incognito_mode']:
        moment = datetime.strptime(play['ts'], "%Y-%m-%dT%H:%M:%SZ")
        start = moment - timedelta(milliseconds=msPlayed)
        play['startTime'] = start
        good_plays.append(play)
good_plays.sort(key=get_start)
print(len(good_plays))
print(describe(good_plays[0]))
print(good_plays[0]['startTime'],
good_plays[-1]['startTime'])

end = datetime.now()
progress_file = Path("progress.json")
if progress_file.exists():
    with open(progress_file, encoding="utf-8") as f:
        saved = json.load(f)
    start_index = saved['next_index']
    begin = datetime.fromisoformat(saved['last_end'])
else:
    start_index = 0
    begin = end - timedelta(hours=24)
print(start_index)

oldest_allowed = end - timedelta(days=13)
if begin < oldest_allowed:
    begin = oldest_allowed
if end - begin < timedelta(hours=20):
    sys.exit("Last run was less than 20 hours ago, so skipping today to keep timestamps spread out.")

todays_plays = good_plays[start_index : start_index + DAILY_LIMIT]
if len(todays_plays) == 0:
    sys.exit("All plays have been scrobbled :D")
gap = (end - begin) / len(todays_plays)
print(gap)
i = 0
for play in todays_plays:
    play['newTime'] = (begin + gap * i)
    i = i + 1
print(todays_plays[0]['newTime'])
print(todays_plays[-1]['newTime'])

def call_lastfm(params):
    params = dict(params)
    params['api_key'] = API_KEY
    params['api_sig'] = sign(params)
    params['format'] = 'json'
    body = urllib.parse.urlencode(params).encode("utf-8")
    request = urllib.request.Request("https://ws.audioscrobbler.com/2.0/", data=body, headers={'User-Agent': 'spotify-importer/0.1'})
    try:
        with urllib.request.urlopen(request) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as error:
        reply = json.load(error)  
    return reply

for attempt in range(60):
    if internet_is_up():
        break
    print("No internet yet. Connect to Wi-Fi or your hotspot. Checking again in 30 seconds...")
    time.sleep(30)

if not internet_is_up():
    sys.exit("Still no internet after 30 minutes, so nothing was sent. Run it later by hand.")
if 'session_key' in config:
    SESSION_KEY = config['session_key']
else:
    reply = call_lastfm({'method': 'auth.getToken'})
    token = reply['token']
    print(f"Open this link and allow access: https://www.last.fm/api/auth/?api_key={API_KEY}&token={token}")
    input("Press Enter after you've allowed access...")
    session_reply = call_lastfm({'method': 'auth.getSession', 'token': token})
    SESSION_KEY = session_reply['session']['key']
    config['session_key'] = SESSION_KEY
    with open("config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
print("Logged in. Session key length:", len(SESSION_KEY))

for pos in range(0, len(todays_plays), 50):
    group = todays_plays[pos : pos + 50]
    params = {'method': 'track.scrobble', 'sk': SESSION_KEY}
    j=0
    for play in group:
        params[f'artist[{j}]'] = play['master_metadata_album_artist_name']
        params[f'track[{j}]'] = play['master_metadata_track_name']
        params[f'timestamp[{j}]'] = str(int(play['newTime'].timestamp()))
        album = play['master_metadata_album_album_name']
        if album is not None:
            params[f'album[{j}]'] = album
        j = j + 1
    if DRY_RUN:
        print(f"Would send {len(group)} scrobbles, starting with {params['artist[0]']} - {params['track[0]']}")
    else:
        for attempt in range(3):
            reply = call_lastfm(params)
            if 'error' in reply and reply['error'] in (11, 16):
                print("Last.fm is busy, waiting 30 seconds and trying again...")
                time.sleep(30)
            else:
                break
        if 'error' in reply and reply['error'] == 9:
            sys.exit("Your Last.fm log in stopped working. Delete the session_key line from config.json, then run again to log in.")
        if 'error' in reply:
            sys.exit(f"Last.fm error {reply['error']}: {reply['message']}")
        attr = reply['scrobbles']['@attr']
        print(f"Sent group starting at {pos}: accepted {attr['accepted']}, ignored {attr['ignored']}")
        report_ignored(reply, group)
        keep = count_before_limit(reply)
        if keep is not None:
            if keep > 0:
                save_progress(start_index + pos + keep, group[keep - 1]['newTime'] + gap)
            sys.exit("Daily scrobble limit reached. Progress saved, so run again tomorrow!")
        save_progress(start_index + pos + len(group), group[-1]['newTime'] + gap)
        time.sleep(1)