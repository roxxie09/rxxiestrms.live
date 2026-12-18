"""Update march-madness.html with a day's NCAA men's tournament (March Madness) games.

The schedule comes straight from ESPN's public scoreboard feed, so there's no
page source to paste anywhere.

    python march.py             today's games (from 9 PM Pacific on: tomorrow's)
    python march.py 3-19-27     a specific day (03-19-2027 and 2027-03-19 work too)
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

HTML_PATH = Path(__file__).resolve().parent / "march-madness.html"

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard"

# ESPN's group for the NCAA men's tournament, First Four through the final.
NCAA_TOURNAMENT_GROUP = 100

PACIFIC = ZoneInfo("America/Los_Angeles")

# With no date typed, running at or after this hour (Pacific time) gets
# tomorrow's games instead of today's, since tonight's are over by then.
NEXT_DAY_FROM_HOUR = 21

# These games aren't being played, so they don't get a row or a stream link.
SKIP_STATUSES = {"STATUS_POSTPONED", "STATUS_CANCELED"}

TEAM_NAME_MAP = {
    'Prairie View A&M': 'Prairie View A&M Panthers',
    'Lehigh': 'Lehigh Mountain Hawks',
    'Miami (OH)': 'Miami (OH) RedHawks',
    'SMU': 'SMU Mustangs',
}


def pick_day(args):
    """The date typed after the script name, or else today (tomorrow from 9 PM Pacific on)."""
    if args:
        for fmt in ("%m-%d-%y", "%m-%d-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(args[0], fmt).date()
            except ValueError:
                pass
        sys.exit(f"Couldn't read the date {args[0]!r}. Type it like 3-19-27, 03-19-2027 or 2027-03-19.")

    now = datetime.now(PACIFIC)
    if now.hour >= NEXT_DAY_FROM_HOUR:
        now += timedelta(days=1)
    return now.date()


def count(games, label):
    """'16 March Madness games', '1 March Madness game'"""
    return f"{len(games)} {label}{'' if len(games) == 1 else 's'}"


def print_games(games):
    print(f"\nMarch Madness: {count(games, 'game')}")
    for game in games:
        channel = f"  [{game['channel']}]" if game['channel'] else ""
        print(f"  {game['time']:<28}{game['event']}{channel}")


def get_full_team_name(team):
    name = team.get('location') or team.get('displayName') or 'TBD'
    return TEAM_NAME_MAP.get(name, name)


def fetch_games(day):
    """Get one day's NCAA tournament games from ESPN, earliest first.

    Start times are Pacific, like 'March 19, 2026 9:15 AM'. Each game also keeps
    its first TV channel, since games on the same channel share a stream link.
    """
    response = requests.get(
        ESPN_SCOREBOARD_URL,
        params={"dates": day.strftime("%Y%m%d"), "groups": NCAA_TOURNAMENT_GROUP, "limit": 500},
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
        matchup = f"{get_full_team_name(sides['away'])} vs {get_full_team_name(sides['home'])}"

        status = event.get("status", {}).get("type", {}).get("name", "")
        if status in SKIP_STATUSES:
            print(f"  Skipping {matchup} ({status.replace('STATUS_', '').lower()})")
            continue

        if competition.get("timeValid", True):
            start = datetime.fromisoformat(event["date"].replace("Z", "+00:00")).astimezone(PACIFIC)
            clock = start.strftime('%I:%M %p').lstrip('0')
            start_text = f"{start:%B %d, %Y} {clock}"
            end_text = f"{start + timedelta(days=1):%B %d, %Y} {clock}"
        else:
            start_text = f"{day:%B %d, %Y} TBD"
            end_text = f"{day + timedelta(days=1):%B %d, %Y} TBD"

        channels = [name for b in competition.get("broadcasts", []) for name in b.get("names", []) if name]

        games.append({
            'event': matchup,
            'time': start_text,
            'channel': channels[0].strip() if channels else '',
            'countdown_start': start_text,
            'countdown_end': end_text,
        })
    return games


def append_or_replace_schedule(html_file_path, new_games, new_date):
    new_date_str = new_date.strftime('%B %d, %Y')

    # Map each TV channel to a stable ncaa-streams index
    channel_index = {}
    next_index = 1

    def get_href_for_game(game):
        nonlocal next_index
        ch = (game.get('channel') or '').strip().upper()
        if not ch:
            # No channel info: just give it its own index
            idx = next_index
            next_index += 1
            return f"https://roxiestreams.info/ncaa-streams-{idx}"

        if ch not in channel_index:
            channel_index[ch] = next_index
            next_index += 1

        idx = channel_index[ch]
        return f"https://roxiestreams.info/ncaa-streams-{idx}"

    with open(html_file_path, 'r', encoding='utf-8') as f:
        soup = BeautifulSoup(f, 'html.parser')

    container = soup.find('div', class_='container container-fluid pt-2 text-white')
    if not container:
        print("Container not found - creating new HTML")
        # Create basic HTML if missing
        html = f"""
<!DOCTYPE html>
<html>
<head><title>March Madness</title></head>
<body>
<div class="container container-fluid pt-2 text-white">
<h1>March Madness Schedule</h1>
<footer>Footer</footer>
</div>
</body>
</html>
        """
        soup = BeautifulSoup(html, 'html.parser')
        container = soup.find('div', class_='container container-fluid pt-2 text-white')

    # Remove any old date sections so only the current date remains
    for header in container.find_all('h2'):
        text = header.get_text(strip=True)

        # 1) Always remove the original static "Upcoming March Madness Events" block
        if text == 'Upcoming March Madness Events':
            table = header.find_next_sibling('table')
            if table:
                table.decompose()
            header.decompose()
            continue

        # 2) Remove any dated sections that are not for the new date
        if text.startswith('March Madness Schedule for '):
            if new_date_str not in text:
                table = header.find_next_sibling('table')
                if table:
                    table.decompose()
                header.decompose()
    # Rest of function exactly like your NBA version...
    existing_headers = container.find_all('h2')
    header_found = False
    for header in existing_headers:
        if new_date_str in header.text:
            next_table = header.find_next_sibling('table')
            if next_table:
                tbody = next_table.find('tbody')
                if tbody:
                    tbody.clear()
                else:
                    tbody = soup.new_tag('tbody')
                    next_table.append(tbody)
                # Build table rows...
                for idx, game in enumerate(new_games, 1):
                    tr = soup.new_tag('tr')

                    td_event = soup.new_tag('td')
                    href = get_href_for_game(game)
                    a = soup.new_tag('a', href=href)
                    a.string = game['event']
                    td_event.append(a)

                    td_time = soup.new_tag('td')
                    td_time.string = game['time']

                    td_countdown = soup.new_tag('td')
                    span = soup.new_tag('span')
                    span['class'] = 'countdown-timer'
                    span['data-start'] = game['countdown_start']
                    span['data-end'] = game['countdown_end']
                    td_countdown.append(span)

                    tr.extend([td_event, td_time, td_countdown])
                    tbody.append(tr)
                header_found = True
                break

    if not header_found:
        # Append new section (same as NBA version)
        new_header = soup.new_tag('h2')
        new_header.string = f"March Madness Schedule for {new_date_str}"
        new_table = soup.new_tag('table', id='eventsTable')

        thead = soup.new_tag('thead')
        tr_head = soup.new_tag('tr')
        for col in ['Event', ' Start Time', 'Countdown']:
            th = soup.new_tag('th')
            th.string = col
            tr_head.append(th)
        thead.append(tr_head)
        new_table.append(thead)

        tbody = soup.new_tag('tbody')
        for idx, game in enumerate(new_games, 1):
            tr = soup.new_tag('tr')

            td_event = soup.new_tag('td')
            href = get_href_for_game(game)
            a = soup.new_tag('a', href=href)
            a.string = game['event']
            td_event.append(a)

            td_time = soup.new_tag('td')
            td_time.string = game['time']

            td_countdown = soup.new_tag('td')
            span = soup.new_tag('span')
            span['class'] = 'countdown-timer'
            span['data-start'] = game['countdown_start']
            span['data-end'] = game['countdown_end']
            td_countdown.append(span)

            tr.extend([td_event, td_time, td_countdown])
            tbody.append(tr)

        new_table.append(tbody)

        footer = container.find('footer')
        if footer:
            # Insert header first, then table, so header appears above the table
            footer.insert_before(new_header)
            footer.insert_before(new_table)
        else:
            container.append(new_header)
            container.append(new_table)

    with open(html_file_path, 'w', encoding='utf-8') as f:
        f.write(soup.prettify())


def main():
    day = pick_day(sys.argv[1:])
    print(f"Getting March Madness games for {day:%A}, {day:%B} {day.day}, {day.year} from ESPN...")

    try:
        games = fetch_games(day)
    except (requests.RequestException, KeyError, ValueError) as error:
        sys.exit(f"Couldn't get the schedule from ESPN, so {HTML_PATH.name} was not changed.\n  {error}")

    print_games(games)

    append_or_replace_schedule(HTML_PATH, games, day)
    print(f"\nAdded {count(games, 'March Madness game')} to {HTML_PATH.name}.")


if __name__ == '__main__':
    main()
