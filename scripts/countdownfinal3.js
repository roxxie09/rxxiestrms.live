// Returns the Los Angeles UTC offset in minutes at a given moment
// (-420 during daylight time, -480 during standard time)
function getPacificOffsetMinutes(utcMs) {
    var parts = new Intl.DateTimeFormat('en-US', {
        timeZone: 'America/Los_Angeles',
        hourCycle: 'h23',
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', second: '2-digit'
    }).formatToParts(new Date(utcMs));

    var v = {};
    parts.forEach(function(p) { v[p.type] = Number(p.value); });

    var laWallClockAsUTC = Date.UTC(v.year, v.month - 1, v.day, v.hour, v.minute, v.second);
    return (laWallClockAsUTC - utcMs) / 60000;
}

// Treats the date string as Pacific time, handling PDT/PST automatically
function parseAsPST(dateStr) {
    var d = new Date(dateStr); // only used to read the numbers out of the string
    var wallAsUTC = Date.UTC(d.getFullYear(), d.getMonth(), d.getDate(),
                             d.getHours(), d.getMinutes());

    // Guess the offset, then re-check it at the resulting moment.
    // The second check catches events near a time change.
    var offset = getPacificOffsetMinutes(wallAsUTC);
    var utc = wallAsUTC - offset * 60000;
    var checkOffset = getPacificOffsetMinutes(utc);
    if (checkOffset !== offset) {
        utc = wallAsUTC - checkOffset * 60000;
    }
    return new Date(utc);
}

// The schedule has no end times: a game counts as live for this many hours after its start.
// MultiView uses it for its list too.
function liveHours(sport, name) {
    if (/redzone/i.test(name)) return 8;
    return { soccer: 4, nba: 4, wnba: 4, fighting: 12, motorsports: 25 }[sport] || 6;
}

function initializeCountdowns() {
    var page = location.pathname.replace(/\/+$/, '').split('/').pop().replace('.html', '');
    // on the home page a row says LIVE until it's taken out: some are a whole day of games
    var isSport = /^(soccer|mlb|nba|nfl|nhl|fighting|motorsports)$/.test(page);
    var games = [];

    document.querySelectorAll('.countdown-timer').forEach(function(timerElement) {
        // Find the sibling start-time <td> in the same row
        var row = timerElement.closest('tr');
        var timeTd = row ? row.querySelector('.event-start-time') : null;
        var startStr = timeTd ? timeTd.textContent.trim() : timerElement.getAttribute('data-start');

        var start;
        // a time with a typo in it: only this row goes without a countdown, not the whole page
        try { start = parseAsPST(startStr).getTime(); } catch (e) { return; }
        var end = isSport ? start + liveHours(page, row ? row.textContent : '') * 3600000 : Infinity;
        games.push({ timer: timerElement, start: start, end: end });
    });

    function update() {
        var now = new Date().getTime();
        games.forEach(function(game) {
            var distance = game.start - now;
            var text = "LIVE";
            if (distance >= 0) {
                var days = Math.floor(distance / (1000 * 60 * 60 * 24));
                var hours = Math.floor((distance % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
                var minutes = Math.floor((distance % (1000 * 60 * 60)) / (1000 * 60));
                var seconds = Math.floor((distance % (1000 * 60)) / 1000);
                text = days + "d " + hours + "h " + minutes + "m " + seconds + "s";
            } else if (now > game.end) {
                text = "ENDED";
            }
            if (game.timer.textContent === text) return;
            game.timer.textContent = text;
            game.timer.style.color = text === "ENDED" ? "#9a9a9a" : "#ff0000";
            game.timer.style.fontWeight = "bold";
        });
    }
    update();
    setInterval(update, 1000);
}

function localizeStartTimes() {
    document.querySelectorAll('.event-start-time').forEach(function(cell) {
        var originalText = cell.textContent.trim();
        if (!originalText) return;
        var date;
        try { date = parseAsPST(originalText); } catch (e) { return; }
        var full = date.toLocaleString([], {
            month: 'short',
            day: 'numeric',
            year: 'numeric',
            hour: 'numeric',
            minute: '2-digit',
        });
        // phones: without the year, so it fits under the countdown
        var short = date.toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
        cell.innerHTML = '<span class="d-none d-md-inline">' + full + '</span>'
            + '<span class="d-md-none">' + short + '</span>';
    });
}

// A name on two lines: "vs" goes down with the second team
function keepVsWithTeam() {
    document.querySelectorAll('#eventsTable td a, .schedule-table td a').forEach(function(link) {
        if (link.children.length) return;
        link.textContent = link.textContent.trim().replace(/\s+(vs\.?)\s+/gi, ' $1\u00a0');
    });
}

// A table without games says so
function markEmptyTables() {
    document.querySelectorAll('#eventsTable, .schedule-table').forEach(function(table) {
        if (table.tBodies.length && !table.querySelector('td')) {
            table.tBodies[0].innerHTML = '<tr><td colspan="3">Nothing scheduled right now</td></tr>';
        }
    });
}

initializeCountdowns();
localizeStartTimes();
keepVsWithTeam();
markEmptyTables();