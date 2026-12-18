"""Update nba.html with a day's NBA and WNBA games.

The schedule comes straight from ESPN's public scoreboard feed, so there's no
page source to paste anywhere.

    python nba.py             today's games (from 9 PM Pacific on: tomorrow's)
    python nba.py 12-25-26    a specific day (12-25-2026 and 2026-12-25 work too)
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup


HTML_PATH = Path(__file__).resolve().parent / "nba.html"

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/{league}/scoreboard"

PACIFIC = ZoneInfo("America/Los_Angeles")

# With no date typed, running at or after this hour (Pacific time) gets
# tomorrow's games instead of today's, since tonight's are over by then.
NEXT_DAY_FROM_HOUR = 21

# ESPN already gives full team names. This only lists the ones the site shows
# differently from ESPN.
TEAM_NAME_OVERRIDES = {
    "LA Clippers": "Los Angeles Clippers",
}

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
    """'12 NBA games', '1 NBA game', '0 NBA games'"""
    return f"{len(games)} {label}{'' if len(games) == 1 else 's'}"


def print_games(league, games):
    print(f"\n{league}: {count(games, 'game')}")
    for game in games:
        print(f"  {game['display_time']:<28}{game['event']}")


def team_name(team):
    name = team.get("displayName") or team.get("shortDisplayName") or "TBD"
    return TEAM_NAME_OVERRIDES.get(name, name)


def fetch_games(league, day):
    """Get one day's games for league ("nba" or "wnba") from ESPN, earliest first.

    Start times are Pacific, like 'December 18, 2026 4:00 PM', which is what
    countdownfinal3.js expects.
    """
    response = requests.get(
        ESPN_SCOREBOARD_URL.format(league=league),
        params={"dates": day.strftime("%Y%m%d")},
        timeout=20,
    )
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
            display_time = f"{format_day(start)} {start.strftime('%I:%M %p').lstrip('0')}"
        else:
            display_time = f"{format_day(day)} TBD"

        games.append({"event": matchup, "display_time": display_time})
    return games


def build_league_section(soup, title_text, games, stream_prefix):
    wrapper = soup.new_tag("div", **{"class": "league-section"})
    heading = soup.new_tag("h2")
    heading.string = title_text
    wrapper.append(heading)

    table = soup.new_tag("table")
    table["class"] = "schedule-table"

    thead = soup.new_tag("thead")
    tr_head = soup.new_tag("tr")
    for col in ["Event", "Start Time", "Countdown"]:
        th = soup.new_tag("th")
        th.string = col
        tr_head.append(th)
    thead.append(tr_head)
    table.append(thead)

    tbody = soup.new_tag("tbody")
    for idx, game in enumerate(games, 1):
        tr = soup.new_tag("tr")

        td_event = soup.new_tag("td")
        a = soup.new_tag("a", href=f"https://roxiestreams.info/{stream_prefix}-streams-{idx}")
        a.string = game["event"]
        td_event.append(a)
        tr.append(td_event)

        td_time = soup.new_tag("td")
        td_time["class"] = "event-start-time"
        td_time.string = game["display_time"]
        tr.append(td_time)

        td_countdown = soup.new_tag("td")
        span = soup.new_tag("span", **{"class": "countdown-timer"})
        td_countdown.append(span)
        tr.append(td_countdown)

        tbody.append(tr)

    table.append(tbody)
    wrapper.append(table)
    return wrapper


def update_combined_games_in_html(html_path, nba_games, wnba_games):
    with open(html_path, encoding="utf-8") as f:
        soup = BeautifulSoup(f, "html.parser")

    main_table = soup.find("table", id="eventsTable") or soup.find("table", class_="schedule-table")
    if main_table is None:
        sys.exit(f"Couldn't find the NBA games table in {html_path.name}, so it was not changed.")

    main_tbody = main_table.find("tbody")
    if main_tbody is None:
        sys.exit(f"Couldn't find the NBA games table body in {html_path.name}, so it was not changed.")

    for tr in list(main_tbody.find_all("tr")):
        tr.decompose()

    for idx, game in enumerate(nba_games, 1):
        tr = soup.new_tag("tr")

        td_event = soup.new_tag("td")
        a = soup.new_tag("a", href=f"https://roxiestreams.info/nba-streams-{idx}")
        a.string = game["event"]
        td_event.append(a)
        tr.append(td_event)

        td_time = soup.new_tag("td")
        td_time["class"] = "event-start-time"
        td_time.string = game["display_time"]
        tr.append(td_time)

        td_countdown = soup.new_tag("td")
        span = soup.new_tag("span", **{"class": "countdown-timer"})
        td_countdown.append(span)
        tr.append(td_countdown)

        main_tbody.append(tr)

    old_wnba_section = soup.find("div", id="wnba-section")
    if old_wnba_section:
        old_wnba_section.decompose()

    wnba_container = soup.new_tag("div", id="wnba-section")
    wnba_section = build_league_section(soup, "WNBA Games", wnba_games, "wnba")
    wnba_container.append(wnba_section)

    if main_table.parent is not None:
        main_table.insert_after(wnba_container)
    elif soup.body is not None:
        soup.body.append(wnba_container)
    else:
        soup.append(wnba_container)

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(str(soup.prettify(formatter="minimal")))


def main():
    day = pick_day(sys.argv[1:])
    print(f"Getting NBA and WNBA games for {day:%A}, {format_day(day)} from ESPN...")

    try:
        nba_games = fetch_games("nba", day)
        wnba_games = fetch_games("wnba", day)
    except (requests.RequestException, KeyError, ValueError) as error:
        sys.exit(f"Couldn't get the schedule from ESPN, so {HTML_PATH.name} was not changed.\n  {error}")

    print_games("NBA", nba_games)
    print_games("WNBA", wnba_games)

    update_combined_games_in_html(HTML_PATH, nba_games, wnba_games)
    print(f"\nAdded {count(nba_games, 'NBA game')} and {count(wnba_games, 'WNBA game')} to {HTML_PATH.name}.")


if __name__ == "__main__":
    main()
