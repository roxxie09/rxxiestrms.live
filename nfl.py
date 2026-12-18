"""Update nfl.html with a day's NFL and college football games.

The schedule comes straight from ESPN's public scoreboard feed, so there's no
page source to paste anywhere.

    python nfl.py             today's games (from 9 PM Pacific on: tomorrow's)
    python nfl.py 12-20-26    a specific day (12-20-2026 and 2026-12-20 work too)
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

HTML_PATH = Path(__file__).resolve().parent / "nfl.html"

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/football/{league}/scoreboard"

# ESPN's group for every FBS (Division I-A) game, which is what ESPN's college
# football schedule page lists.
FBS_GROUP = 80

PACIFIC = ZoneInfo("America/Los_Angeles")

# With no date typed, running at or after this hour (Pacific time) gets
# tomorrow's games instead of today's, since tonight's are over by then.
NEXT_DAY_FROM_HOUR = 21

# These games aren't being played, so they don't get a row or a stream link.
SKIP_STATUSES = {"STATUS_POSTPONED", "STATUS_CANCELED"}


def pick_day(args: list[str]):
    """The date typed after the script name, or else today (tomorrow from 9 PM Pacific on)."""
    if args:
        for fmt in ("%m-%d-%y", "%m-%d-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(args[0], fmt).date()
            except ValueError:
                pass
        sys.exit(f"Couldn't read the date {args[0]!r}. Type it like 12-20-26, 12-20-2026 or 2026-12-20.")

    now = datetime.now(PACIFIC)
    if now.hour >= NEXT_DAY_FROM_HOUR:
        now += timedelta(days=1)
    return now.date()


def format_day(day) -> str:
    """'Dec 18, 2026'"""
    return f"{day:%b} {day.day}, {day.year}"


def count(games: list[dict], label: str) -> str:
    """'12 NFL games', '1 NFL game', '0 NFL games'"""
    return f"{len(games)} {label}{'' if len(games) == 1 else 's'}"


def print_games(league: str, games: list[dict]) -> None:
    print(f"\n{league}: {count(games, 'game')}")
    for game in games:
        print(f"  {game['display_time']:<28}{game['event']}")


def fetch_games(league: str, day) -> list[dict]:
    """Get one day's games for league ("nfl" or "college-football") from ESPN, earliest first.

    NFL teams get their full names ("Green Bay Packers"). College teams get the
    school names ESPN's schedule page shows ("Texas Tech"). Start times are
    Pacific, like 'Dec 20, 2026 10:00 AM'.
    """
    params = {"dates": day.strftime("%Y%m%d")}
    if league == "college-football":
        params.update(groups=FBS_GROUP, limit=500)
    response = requests.get(ESPN_SCOREBOARD_URL.format(league=league), params=params, timeout=20)
    response.raise_for_status()

    name_field = "displayName" if league == "nfl" else "location"

    def team_name(team: dict) -> str:
        return team.get(name_field) or team.get("displayName") or "TBD"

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

        broadcasts = []
        for broadcast in competition.get("broadcasts", []):
            for name in broadcast.get("names", []):
                name = " ".join((name or "").split())
                if name and name not in broadcasts:
                    broadcasts.append(name)

        games.append({"event": matchup, "display_time": display_time, "broadcasts": broadcasts})
    return games


def is_excluded_cfb_broadcast(broadcasts: list[str]) -> bool:
    """Exclude CFB games with no TV network or an ESPN+/SEC+/MW+ only feed."""
    if not broadcasts:
        return True

    for network in broadcasts:
        compact = network.upper().replace(" ", "")
        is_plus_feed = (
            "ESPN+" in compact
            or "SECNETWORK+" in compact
            or "SECN+" in compact
            or compact == "SEC+"
            or "MW+" in compact
            or "MOUNTAINWEST+" in compact
        )
        if not is_plus_feed:
            return False

    return True


def reusable_broadcast_key(broadcasts: list[str]) -> str | None:
    """Use the first ordinary TV channel as the shared NCAA stream identity."""
    for network in broadcasts:
        compact = network.upper().replace(" ", "")
        is_plus_feed = (
            "ESPN+" in compact
            or "SECNETWORK+" in compact
            or "SECN+" in compact
            or compact == "SEC+"
            or "MW+" in compact
            or "MOUNTAINWEST+" in compact
        )
        if not is_plus_feed:
            return " ".join(network.upper().split())
    return None


def assign_ncaa_stream_numbers(cfb_games: list[dict]) -> None:
    """Reuse one NCAA link for each repeated ordinary TV channel."""
    stream_number_by_broadcast: dict[str, int] = {}
    next_stream_number = 1

    for game in cfb_games:
        broadcast_key = reusable_broadcast_key(game.get("broadcasts", []))

        if broadcast_key in stream_number_by_broadcast:
            game["stream_number"] = stream_number_by_broadcast[broadcast_key]
            continue

        game["stream_number"] = next_stream_number
        stream_number_by_broadcast[broadcast_key] = next_stream_number
        next_stream_number += 1


def append_game_rows(soup: BeautifulSoup, tbody, games: list[dict], stream_prefix: str) -> None:
    for default_index, game in enumerate(games, start=1):
        stream_number = game.get("stream_number", default_index)
        row = soup.new_tag("tr")

        event_cell = soup.new_tag("td")
        event_link = soup.new_tag(
            "a",
            href=f"https://roxiestreams.info/{stream_prefix}-streams-{stream_number}",
        )
        event_link.string = game["event"]
        event_cell.append(event_link)
        row.append(event_cell)

        time_cell = soup.new_tag("td", attrs={"class": "event-start-time"})
        time_cell.string = game["display_time"]
        row.append(time_cell)

        countdown_cell = soup.new_tag("td")
        countdown_cell.append(soup.new_tag("span", attrs={"class": "countdown-timer"}))
        row.append(countdown_cell)

        tbody.append(row)


def build_cfb_section(soup: BeautifulSoup, cfb_games: list[dict]):
    container = soup.new_tag("div", id="cfb-section")
    wrapper = soup.new_tag("div", attrs={"class": "league-section"})
    container.append(wrapper)

    heading = soup.new_tag("h2")
    heading.string = "College Football Games"
    wrapper.append(heading)

    table = soup.new_tag("table", attrs={"class": "schedule-table"})
    wrapper.append(table)

    thead = soup.new_tag("thead")
    header_row = soup.new_tag("tr")
    for label in ("Event", "Start Time (Local)", "Countdown"):
        header = soup.new_tag("th")
        header.string = label
        header_row.append(header)
    thead.append(header_row)
    table.append(thead)

    tbody = soup.new_tag("tbody")
    append_game_rows(soup, tbody, cfb_games, "ncaa")
    table.append(tbody)

    return container


def update_games_in_html(
    output_html_path: Path,
    nfl_games: list[dict],
    cfb_games: list[dict],
) -> None:
    with output_html_path.open(encoding="utf-8") as file:
        soup = BeautifulSoup(file, "html.parser")

    nfl_table = soup.find("table", id="eventsTable")
    if nfl_table is None:
        sys.exit(f"Couldn't find the table with id='eventsTable' in {output_html_path.name}, so it was not changed.")

    nfl_tbody = nfl_table.find("tbody")
    if nfl_tbody is None:
        nfl_tbody = soup.new_tag("tbody")
        nfl_table.append(nfl_tbody)

    nfl_tbody.clear()
    append_game_rows(soup, nfl_tbody, nfl_games, "nfl")

    old_cfb_section = soup.find("div", id="cfb-section")
    if old_cfb_section is not None:
        old_cfb_section.decompose()

    if cfb_games:
        assign_ncaa_stream_numbers(cfb_games)
        nfl_table.insert_after(build_cfb_section(soup, cfb_games))

    # Inject required JS scripts if missing
    body = soup.find("body")
    if body:
        bootstrap_js = soup.find("script", src="js/bootstrap.bundle.min.js")
        if not bootstrap_js:
            bs_tag = soup.new_tag("script", src="js/bootstrap.bundle.min.js")
            body.append(bs_tag)

        countdown_js = soup.find("script", src="scripts/countdownfinal2.js")
        if not countdown_js:
            cd_tag = soup.new_tag("script", src="scripts/countdownfinal2.js")
            body.append(cd_tag)

    with output_html_path.open("w", encoding="utf-8") as file:
        file.write(str(soup.prettify(formatter="minimal")))


def main() -> None:
    day = pick_day(sys.argv[1:])
    print(f"Getting NFL and college football games for {day:%A}, {day:%B} {day.day}, {day.year} from ESPN...")

    try:
        nfl_games = fetch_games("nfl", day)
        all_cfb_games = fetch_games("college-football", day)
    except (requests.RequestException, KeyError, ValueError) as error:
        sys.exit(f"Couldn't get the schedule from ESPN, so {HTML_PATH.name} was not changed.\n  {error}")

    cfb_games = [game for game in all_cfb_games if not is_excluded_cfb_broadcast(game["broadcasts"])]
    left_off = len(all_cfb_games) - len(cfb_games)

    print_games("NFL", nfl_games)
    print_games("College football", cfb_games)
    if left_off:
        print(f"  (left off {left_off} more that are ESPN+/SEC+/MW+ only or have no TV channel)")

    update_games_in_html(HTML_PATH, nfl_games, cfb_games)
    print(f"\nAdded {count(nfl_games, 'NFL game')} and {count(cfb_games, 'college football game')} to {HTML_PATH.name}.")


if __name__ == "__main__":
    main()
