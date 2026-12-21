"""Update nhl.html with a day's NHL games.

The schedule comes straight from ESPN's public scoreboard feed.

A league with no games that day gets its next day of games instead.

Running this also updates the NBA, NFL and fighting pages for the same day
(see run_all.py). Add "only" to leave those alone.

    python nhl.py                  today's games (from 9 PM Pacific on: tomorrow's)
    python nhl.py 12-20-26         a specific day (12-20-2026 and 2026-12-20 work too)
    python nhl.py 12-20-26 only    just nhl.html
"""

import sys

sys.dont_write_bytecode = True  # so no .pyc files get left in the site's folder

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

from espn import count, find_games, print_games


HTML_PATH = Path(__file__).resolve().parent / "nhl.html"

PACIFIC = ZoneInfo("America/Los_Angeles")

# These games aren't being played, so they don't get a row or a stream link.
SKIP_STATUSES = {"STATUS_POSTPONED", "STATUS_CANCELED"}


def format_day(day):
    """'December 18, 2026'"""
    return f"{day:%B} {day.day}, {day.year}"


def team_name(team):
    return team.get("displayName") or team.get("shortDisplayName") or "TBD"


def read_games(events, day):
    """Turn ESPN's events for one day into the games to show, earliest first.

    Start times are Pacific, like 'December 18, 2026 04:00 PM', which is what
    countdownfinal3.js expects.
    """
    games = []
    # ESPN's dates all use the same format, so sorting the text sorts by time.
    # Games at the same time keep ESPN's order.
    for event in sorted(events, key=lambda event: event["date"]):
        competition = (event.get("competitions") or [{}])[0]
        sides = {c.get("homeAway"): c.get("team", {}) for c in competition.get("competitors", [])}
        if "home" not in sides or "away" not in sides:
            continue
        matchup = f"{team_name(sides['away'])} vs {team_name(sides['home'])}"

        status = event.get("status", {}).get("type", {}).get("name", "")
        if status in SKIP_STATUSES:
            print(f"  Skipping {matchup} ({status.replace('STATUS_', '').lower()})")
            continue

        if competition.get("timeValid", True):
            start = datetime.fromisoformat(event["date"].replace("Z", "+00:00")).astimezone(PACIFIC)
            display_time = f"{format_day(start)} {start:%I:%M %p}"
        else:
            display_time = f"{format_day(day)} TBD"

        games.append({"event": matchup, "display_time": display_time})
    return games


def update_games_in_html(html_path, games):
    with open(html_path, encoding='utf-8') as f:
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

    for idx, game in enumerate(games, 1):
        tr = soup.new_tag('tr')

        # Event name cell
        td_event = soup.new_tag('td')
        a = soup.new_tag('a', href=f"https://roxiestreams.info/nhl-streams-{idx}")
        a.string = game['event']
        td_event.append(a)
        tr.append(td_event)

        # Start time cell — class="event-start-time", plain text, JS localizes it
        td_time = soup.new_tag('td')
        td_time['class'] = 'event-start-time'
        td_time.string = game['display_time']
        tr.append(td_time)

        # Countdown cell — empty span, JS reads time from sibling td
        td_countdown = soup.new_tag('td')
        span = soup.new_tag('span', **{'class': 'countdown-timer'})
        td_countdown.append(span)
        tr.append(td_countdown)

        tbody.append(tr)

    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(str(soup.prettify(formatter="minimal")))


def update(day):
    """Put one day's NHL games in nhl.html. Returns a line saying how many."""
    print(f"Getting NHL games for {day:%A}, {format_day(day)} from ESPN...")

    try:
        nhl = find_games("hockey/nhl", day, read_games)
    except (requests.RequestException, KeyError, ValueError) as error:
        sys.exit(f"Couldn't get the schedule from ESPN, so {HTML_PATH.name} was not changed.\n  {error}")

    print_games("NHL", nhl)

    update_games_in_html(HTML_PATH, nhl.games)
    return f"Added {count(nhl, 'NHL game')} to {HTML_PATH.name}."


if __name__ == "__main__":
    import run_all
    run_all.run("nhl")
