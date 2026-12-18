"""Update nhl.html with a day's NHL games.

The schedule comes straight from ESPN's public scoreboard feed.

    python nhl.py             today's games (from 9 PM Pacific on: tomorrow's)
    python nhl.py 12-20-26    a specific day (12-20-2026 and 2026-12-20 work too)
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup


HTML_PATH = Path(__file__).resolve().parent / "nhl.html"

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard"

PACIFIC = ZoneInfo("America/Los_Angeles")

# With no date typed, running at or after this hour (Pacific time) gets
# tomorrow's games instead of today's, since tonight's are over by then.
NEXT_DAY_FROM_HOUR = 21

# These games aren't being played, so they don't get a row or a stream link.
SKIP_STATUSES = {"STATUS_POSTPONED", "STATUS_CANCELED"}


def pick_day(args):
    """The date typed after the script name, or else today (tomorrow from 9 PM Pacific on)."""
    if args:
        for fmt in ("%m-%d-%y", "%m-%d-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(args[0], fmt).date()
            except ValueError:
                pass
        sys.exit(f"Couldn't read the date {args[0]!r}. Type it like 12-25-26, 12-25-2026 or 2026-12-25.")

    now = datetime.now(PACIFIC)
    if now.hour >= NEXT_DAY_FROM_HOUR:
        now += timedelta(days=1)
    return now.date()


def format_day(day):
    """'December 18, 2026'"""
    return f"{day:%B} {day.day}, {day.year}"


def count(games, label):
    """'9 NHL games', '1 NHL game', '0 NHL games'"""
    return f"{len(games)} {label}{'' if len(games) == 1 else 's'}"


def print_games(league, games):
    print(f"\n{league}: {count(games, 'game')}")
    for game in games:
        print(f"  {game['display_time']:<28}{game['event']}")


def team_name(team):
    return team.get("displayName") or team.get("shortDisplayName") or "TBD"


def fetch_games(day):
    """Get one day's NHL games from ESPN, earliest first.

    Start times are Pacific, like 'December 18, 2026 04:00 PM', which is what
    countdownfinal3.js expects.
    """
    response = requests.get(ESPN_SCOREBOARD_URL, params={"dates": day.strftime("%Y%m%d")}, timeout=20)
    response.raise_for_status()

    games = []
    # ESPN's dates all use the same format, so sorting the text sorts by time.
    # Games at the same time keep ESPN's order.
    for event in sorted(response.json().get("events", []), key=lambda event: event["date"]):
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


def main():
    day = pick_day(sys.argv[1:])
    print(f"Getting NHL games for {day:%A}, {format_day(day)} from ESPN...")

    try:
        games = fetch_games(day)
    except (requests.RequestException, KeyError, ValueError) as error:
        sys.exit(f"Couldn't get the schedule from ESPN, so {HTML_PATH.name} was not changed.\n  {error}")

    print_games("NHL", games)

    update_games_in_html(HTML_PATH, games)
    print(f"\nAdded {count(games, 'NHL game')} to {HTML_PATH.name}.")


if __name__ == '__main__':
    main()
