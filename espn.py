"""Getting games from ESPN's public scoreboard feed. Shared by nba.py, nfl.py and nhl.py."""

from datetime import date, timedelta
from typing import NamedTuple

import requests

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/{league}/scoreboard"

# When a league has no games on the day, this is how many more days to look
# through for its next ones. Two weeks covers the longest break during a season,
# the one before the Super Bowl.
LOOK_AHEAD_DAYS = 14

# Reusing one connection for every request is much faster than reconnecting.
session = requests.Session()


class Schedule(NamedTuple):
    games: list
    day: date  # the day the games are on
    is_next: bool  # True if the day asked for had no games, so these are the next ones


def get_scoreboard(league, day, **params):
    response = session.get(
        ESPN_SCOREBOARD_URL.format(league=league),
        params={"dates": day.strftime("%Y%m%d"), **params},
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def find_games(league, day, read_games, **params):
    """Get a league's games for day or, if it has none, for its next day that does.

    league is ESPN's name for it, like "basketball/nba". read_games(events, day)
    turns ESPN's events into the list of games to show. When nothing is coming
    up soon either, like in the off-season, the list is empty.
    """
    scoreboard = get_scoreboard(league, day, **params)
    games = read_games(scoreboard.get("events", []), day)
    if games:
        return Schedule(games, day, is_next=False)

    # ESPN says when the league's season starts and ends, so days outside it can
    # be passed over without asking for them.
    season = (scoreboard.get("leagues") or [{}])[0]
    season_start = (season.get("calendarStartDate") or "0000")[:10]
    season_end = (season.get("calendarEndDate") or "9999")[:10]

    for ahead in range(1, LOOK_AHEAD_DAYS + 1):
        later = day + timedelta(days=ahead)
        if season_start <= later.isoformat() <= season_end:
            games = read_games(get_scoreboard(league, later, **params).get("events", []), later)
            if games:
                return Schedule(games, later, is_next=True)

    return Schedule([], day, is_next=False)


def count(schedule, label):
    """'12 NBA games', '1 NBA game', '5 NBA games (for Friday, December 25)'"""
    number = len(schedule.games)
    text = f"{number} {label}{'' if number == 1 else 's'}"
    if schedule.is_next:
        text += f" (for {schedule.day:%A}, {schedule.day:%B} {schedule.day.day})"
    return text


def print_games(league, schedule):
    if schedule.is_next:
        print(f"\n{league}: no games, so showing the next ones: {count(schedule, 'game')}")
    else:
        print(f"\n{league}: {count(schedule, 'game')}")
    for game in schedule.games:
        print(f"  {game['display_time']:<28}{game['event']}")
