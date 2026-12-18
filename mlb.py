"""Update mlb.html with a day's MLB games.

The schedule comes straight from MLB's official stats feed.

    python mlb.py             today's games (from 9 PM Pacific on: tomorrow's)
    python mlb.py 7-4-26      a specific day (07-04-2026 and 2026-07-04 work too)
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup


HTML_PATH = Path(__file__).resolve().parent / "mlb.html"

MLB_SCHEDULE_URL = "https://statsapi.mlb.com/api/v1/schedule/games/"

PACIFIC = ZoneInfo("America/Los_Angeles")

# With no date typed, running at or after this hour (Pacific time) gets
# tomorrow's games instead of today's, since tonight's are over by then.
NEXT_DAY_FROM_HOUR = 21

# These games aren't being played, so they don't get a row or a stream link.
SKIP_STATES = {"Postponed", "Cancelled"}


def pick_day(args):
    """The date typed after the script name, or else today (tomorrow from 9 PM Pacific on)."""
    if args:
        for fmt in ("%m-%d-%y", "%m-%d-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(args[0], fmt).date()
            except ValueError:
                pass
        sys.exit(f"Couldn't read the date {args[0]!r}. Type it like 7-4-26, 07-04-2026 or 2026-07-04.")

    now = datetime.now(PACIFIC)
    if now.hour >= NEXT_DAY_FROM_HOUR:
        now += timedelta(days=1)
    return now.date()


def format_day(day):
    """'July 4, 2026'"""
    return f"{day:%B} {day.day}, {day.year}"


def count(games, label):
    """'15 MLB games', '1 MLB game', '0 MLB games'"""
    return f"{len(games)} {label}{'' if len(games) == 1 else 's'}"


def print_games(league, games):
    print(f"\n{league}: {count(games, 'game')}")
    for game in games:
        print(f"  {game['display_time']:<28}{game['event']}")


def fetch_games(day):
    """Get one day's MLB games, in MLB's order.

    Start times are Pacific, like 'July 4, 2026 04:05 PM', which is what
    countdownfinal3.js expects.
    """
    response = requests.get(MLB_SCHEDULE_URL, params={"sportId": 1, "date": day.isoformat()}, timeout=20)
    response.raise_for_status()

    games = []
    for game_date in response.json().get("dates", []):
        for game in game_date.get("games", []):
            away_team = game["teams"]["away"]["team"]["name"]
            home_team = game["teams"]["home"]["team"]["name"]
            matchup = f"{away_team} vs {home_team}"

            state = game.get("status", {}).get("detailedState", "")
            if state in SKIP_STATES:
                print(f"  Skipping {matchup} ({state.lower()})")
                continue

            start = datetime.fromisoformat(game["gameDate"].replace("Z", "+00:00")).astimezone(PACIFIC)
            games.append({"event": matchup, "display_time": f"{format_day(start)} {start:%I:%M %p}"})
    return games


def update_games_in_html(html_path, games):
    with open(html_path, 'r', encoding='utf-8') as f:
        soup = BeautifulSoup(f, 'html.parser')

    table = soup.find('table', id='eventsTable')
    if table is None:
        sys.exit(f"Couldn't find the table with id='eventsTable' in {html_path.name}, so it was not changed.")
    tbody = table.find('tbody')
    if tbody is None:
        sys.exit(f"Couldn't find the <tbody> under eventsTable in {html_path.name}, so it was not changed.")

    # Clear existing rows
    for tr in list(tbody.find_all('tr')):
        tr.decompose()

    for idx, game in enumerate(games, start=1):
        stream_url = f"https://roxiestreams.info/mlb-streams-{idx}"
        tr = soup.new_tag('tr')

        # Event name cell
        td1 = soup.new_tag('td')
        a = soup.new_tag('a', href=stream_url)
        a.string = game['event']
        td1.append(a)
        tr.append(td1)

        # Start time cell — class="event-start-time", plain text, JS localizes it
        td2 = soup.new_tag('td')
        td2['class'] = 'event-start-time'
        td2.string = game['display_time']
        tr.append(td2)

        # Countdown cell — empty span, JS reads time from sibling td
        td3 = soup.new_tag('td')
        span = soup.new_tag('span', **{'class': 'countdown-timer'})
        td3.append(span)
        tr.append(td3)

        tbody.append(tr)

    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(str(soup.prettify(formatter="minimal")))


def main():
    day = pick_day(sys.argv[1:])
    print(f"Getting MLB games for {day:%A}, {format_day(day)} from MLB...")

    try:
        games = fetch_games(day)
    except (requests.RequestException, KeyError, ValueError) as error:
        sys.exit(f"Couldn't get the schedule from MLB, so {HTML_PATH.name} was not changed.\n  {error}")

    print_games("MLB", games)

    update_games_in_html(HTML_PATH, games)
    print(f"\nAdded {count(games, 'MLB game')} to {HTML_PATH.name}.")


if __name__ == '__main__':
    main()
