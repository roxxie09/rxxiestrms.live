"""Keep the weekly wrestling shows on fighting.html.

Every show in SHOWS is always on the page, on its next date. Once that day has
passed, its row comes off and next week's goes on. The other events on the page
are never touched, and neither is a show you've changed by hand.

Running this also updates the NBA, NFL and NHL pages for the same day (see
run_all.py). Add "only" to leave those alone.

    python fighting.py                  from today on (from 9 PM Pacific on: from tomorrow)
    python fighting.py 12-25-26         from a specific day on (12-25-2026 and 2026-12-25 work too)
    python fighting.py 12-25-26 only    just fighting.html
"""

import calendar
import re
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple

from bs4 import BeautifulSoup


HTML_PATH = Path(__file__).resolve().parent / "fighting.html"

# The day each show is on, its name, and the page it plays on. TNA has no page of
# its own, so it gets the first ppv-streams page nothing else is using that day.
SHOWS = [
    ("Monday", "WWE RAW", "wwe-streams"),
    ("Tuesday", "WWE NXT", "wwe-streams"),
    ("Wednesday", "AEW", "aew"),
    ("Thursday", "TNA", "ppv-streams"),
    ("Friday", "WWE Smackdown", "wwe-streams"),
]
SHOW_TIME = time(17, 0)  # 5:00 PM Pacific, for all of them

TABLE_BODY = re.compile(r'<table[^>]*\bid="eventsTable".*?<tbody[^>]*>\s*(?P<rows>.*?)</tbody>', re.S)
TABLE_ROW = re.compile(r"<tr\b[^>]*>.*?</tr>\s*", re.S)


class Row(NamedTuple):
    start: int  # where the row starts and ends in the page's text
    end: int
    name: str
    page: str  # the end of its link, like "ppv-streams-1"
    when: datetime | None  # None if the start time isn't an actual time, like "TBD"


def next_date(weekday, day):
    """The first date from day on that is a weekday ("Monday")."""
    days_ahead = (list(calendar.day_name).index(weekday) - day.weekday()) % 7
    return day + timedelta(days=days_ahead)


def format_time(when):
    """'December 21, 2026 5:00 PM', which is what countdownfinal3.js expects."""
    return f"{when:%B} {when.day}, {when.year} {when.strftime('%I:%M %p').lstrip('0')}"


def read_rows(html):
    """The events in the page's table, from top to bottom."""
    body = TABLE_BODY.search(html)
    rows = []
    for match in TABLE_ROW.finditer(html, body.start("rows"), body.end("rows")):
        row = BeautifulSoup(match.group(), "html.parser")
        link, time_cell = row.find("a"), row.find(class_="event-start-time")
        if link is None or time_cell is None:
            continue
        try:
            when = datetime.strptime(" ".join(time_cell.get_text().split()), "%B %d, %Y %I:%M %p")
        except ValueError:
            when = None
        rows.append(Row(
            start=match.start(),
            end=match.end(),
            name=" ".join(link.get_text().split()),
            page=link.get("href", "").rstrip("/").rsplit("/", 1)[-1],
            when=when,
        ))
    return rows


def is_show(row, name, date):
    """Whether a row in the coming week is this show, even if it was changed by hand.

    That's a row with the show's name on any day, in case it moved that week, or
    a special edition like "WWE RAW (Double Header)" on its usual day.
    """
    row_name, name = row.name.lower(), name.lower()
    return row_name == name or (row.when.date() == date and row_name.startswith(name))


def free_ppv_page(rows):
    """The first ppv-streams page that none of the rows are on."""
    taken = {row.page for row in rows}
    number = 1
    while f"ppv-streams-{number}" in taken:
        number += 1
    return f"ppv-streams-{number}"


def add_row(html, name, page, when):
    """Add an event to the table, in front of the first one that starts later."""
    rows = read_rows(html)
    later = [row.start for row in rows if row.when and row.when > when]
    if later:
        position = later[0]
    elif rows:
        position = rows[-1].end
    else:
        position = TABLE_BODY.search(html).start("rows")

    newline = "\r\n" if "\r\n" in html else "\n"
    new_row = newline.join([
        "<tr>",
        f'<td><a href="https://roxiestreams.info/{page}">{name}</a></td>',
        f'<td class="event-start-time">{format_time(when)}</td>',
        '<td><span class="countdown-timer"></span></td>',
        "</tr>",
        "",
    ])
    return html[:position] + new_row + html[position:]


def update(day):
    """Put every show on fighting.html for the week from day on. Returns a line saying how many were added."""
    print(f"Weekly wrestling shows from {day:%A}, {day:%B} {day.day}, {day.year} on:")

    # newline="" keeps the page's own line endings, here and when saving.
    with open(HTML_PATH, encoding="utf-8", newline="") as f:
        original = html = f.read()
    if TABLE_BODY.search(html) is None:
        sys.exit(f"Couldn't find the table with id='eventsTable' in {HTML_PATH.name}, so it was not changed.")

    show_names = {name.lower() for _, name, _ in SHOWS}
    for row in reversed(read_rows(html)):  # bottom up, so taking one off doesn't move the others
        if row.name.lower() in show_names and row.when and row.when.date() < day:
            html = html[:row.start] + html[row.end:]
            print(f"  Took off {row.name} ({format_time(row.when)})")

    added = 0
    for date, name, page in sorted((next_date(weekday, day), name, page) for weekday, name, page in SHOWS):
        week = [row for row in read_rows(html) if row.when and day <= row.when.date() < day + timedelta(days=7)]
        listed = next((row for row in week if is_show(row, name, date)), None)
        if listed:
            print(f"  {format_time(listed.when):<28}{listed.name} (already there)")
            continue

        if page == "ppv-streams":
            page = free_ppv_page(row for row in week if row.when.date() == date)
        when = datetime.combine(date, SHOW_TIME)
        html = add_row(html, name, page, when)
        added += 1
        print(f"  {format_time(when):<28}{name} -> {page}")

    if html != original:
        with open(HTML_PATH, "w", encoding="utf-8", newline="") as f:
            f.write(html)

    result = f"Added {added} show{'' if added == 1 else 's'} to {HTML_PATH.name}"
    if added < len(SHOWS):
        result += f" ({len(SHOWS) - added} already there)"
    return result + "."


if __name__ == "__main__":
    sys.dont_write_bytecode = True  # so no .pyc files get left in the site's folder
    import run_all
    run_all.run("fighting")
