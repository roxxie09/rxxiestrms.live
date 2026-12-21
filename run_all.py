"""Update nba.html, nfl.html, nhl.html and fighting.html in one go, all for the same day.

nba.py, nfl.py, nhl.py and fighting.py all hand over to run() below, so running
any one of them updates all four pages. Running this file does the same. A
league with no games that day gets its next day of games instead (see espn.py).

    python nba.py                  today's games (from 9 PM Pacific on: tomorrow's)
    python nba.py 12-25-26         a specific day (12-25-2026 and 2026-12-25 work too)
    python nba.py 12-25-26 only    just nba.html, leaving the other three pages alone
"""

import sys

sys.dont_write_bytecode = True  # so no .pyc files get left in the site's folder

import traceback
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import fighting
import nba
import nfl
import nhl

# In the order they run. Each has an update(day) that updates its page and
# returns a line saying how much it added.
SPORTS = {"nba": nba, "nfl": nfl, "nhl": nhl, "fighting": fighting}

PACIFIC = ZoneInfo("America/Los_Angeles")

# With no date typed, running at or after this hour (Pacific time) gets
# tomorrow's games instead of today's, since tonight's are over by then.
NEXT_DAY_FROM_HOUR = 21


def pick_day(typed):
    """The date that was typed, or else today (tomorrow from 9 PM Pacific on)."""
    if typed:
        for fmt in ("%m-%d-%y", "%m-%d-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(typed, fmt).date()
            except ValueError:
                pass
        sys.exit(f"Couldn't read the date {typed!r}. Type it like 12-25-26, 12-25-2026 or 2026-12-25.")

    now = datetime.now(PACIFIC)
    if now.hour >= NEXT_DAY_FROM_HOUR:
        now += timedelta(days=1)
    return now.date()


def run(started_from=None):
    """Update every page, or just started_from's (a name in SPORTS, like "nba") if "only" was typed."""
    words = [word.lower() for word in sys.argv[1:]]
    sports = list(SPORTS.values())
    if started_from and "only" in words:
        words.remove("only")
        sports = [SPORTS[started_from]]
    if len(words) > 1:
        sys.exit(f"Didn't understand {' '.join(words)!r}. Type just a date, like: python nba.py 12-25-26\n"
                 "To update only that script's page, add the word only: python nba.py 12-25-26 only")
    day = pick_day(words[0] if words else None)

    results = []
    all_ok = True
    for sport in sports:
        # A problem with one sport mustn't stop the others from being updated.
        try:
            results.append(sport.update(day))
        except SystemExit as stopped:  # the script stopped itself and said why
            results.append(str(stopped))
            all_ok = False
        except Exception as error:
            traceback.print_exc()
            results.append(f"Something went wrong with {sport.HTML_PATH.name}: {error}")
            all_ok = False
        print()

    print(f"Results for {day:%A}, {day:%B} {day.day}, {day.year}:")
    for result in results:
        print("  " + result.replace("\n", "\n  "))
    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    run()
