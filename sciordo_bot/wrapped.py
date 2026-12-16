"""Sciordobot Wrapped: end-of-year statistics out of the year's spreadshit.

Usage:
    python -m sciordo_bot.wrapped [--year 2026] [--chat chat_history.json] [--cache wrapped_2026.json]

The poos are read straight from the Google spreadshit of the year (credentials as
for the bot). With --cache the raw sheet values are stored in a JSON file and
reused on the next runs, so the Google API is hit only once.
The optional --chat is the JSON export of the Telegram group.
"""
import argparse
import calendar
import json
import os
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from sciordo_bot.constants import WORKSHIT_TEMPLATE
from sciordo_bot.credentials import SPREADSHIT_IDS, get_credential
from sciordo_bot.logger import get_application_logger

log = get_application_logger()

POO = '💩'
HOURS = range(24)
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
BAR_WIDTH = 30
MONTHS_IT = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto',
             'settembre', 'ottobre', 'novembre', 'dicembre']


def bar(value, max_value):
    return '█' * round(BAR_WIDTH * value / max_value) if max_value else ''


def title(text):
    print()
    print(f"=== {text} ===")


def ranking(counter, unit, top=None, fmt=str):
    items = counter.most_common(top)
    for i, (key, value) in enumerate(items, start=1):
        print(f"  {i}. {fmt(key)}: {value} {unit}")


def hour_range(hour):
    return f"{hour}:00-{hour + 1}:00"


def streaks(days):
    """Longest streak of consecutive days and longest drought between two poos.

    Returns ((streak_length, streak_end), (drought_length, drought_start))."""
    ordered = sorted(days)
    streak = best_streak = 1
    best_streak_end = ordered[0]
    best_drought, drought_start = 0, None
    for prev, curr in zip(ordered, ordered[1:]):
        gap = (curr - prev).days
        if gap == 1:
            streak += 1
        else:
            streak = 1
            if gap - 1 > best_drought:
                best_drought, drought_start = gap - 1, prev + timedelta(days=1)
        if streak > best_streak:
            best_streak, best_streak_end = streak, curr
    return (best_streak, best_streak_end), (best_drought, drought_start)


class Wrapped:
    def __init__(self, year, cache_file=None, chat_history_file=None, spreadshit=None):
        self.year = year
        self.spreadshit = spreadshit
        self.cache_file = cache_file
        self.chat_history_file = chat_history_file
        # one (user, date, hour) entry per poo
        self.poos = []
        self.users = set()  # everyone with a workshit this year, pooers or not
        self.workshits = 0

    # ---------- loading ----------

    def _fetch_values(self):
        if self.cache_file and os.path.exists(self.cache_file):
            log.info(f"Reading cached sheets from {self.cache_file}")
            with open(self.cache_file) as f:
                return json.load(f)
        spreadshit = self.spreadshit
        if spreadshit is None:
            from sciordo_bot.sheet_service import SheetService
            spreadshit = SheetService().get_sheet(SPREADSHIT_IDS[self.year])
        titles = [ws.title for ws in spreadshit.worksheets() if ws.title != WORKSHIT_TEMPLATE]
        # a single API call for all the workshits
        response = spreadshit.values_batch_get([f"'{t}'" for t in titles])
        values = {
            vr['range'].split('!')[0].strip("'"): vr.get('values', [])
            for vr in response['valueRanges']
        }
        if self.cache_file:
            with open(self.cache_file, 'w') as f:
                json.dump(values, f, ensure_ascii=False)
        return values

    def load(self):
        for workshit_title, rows in self._fetch_values().items():
            if workshit_title == WORKSHIT_TEMPLATE:
                continue
            month, user = workshit_title.split('.', 1)
            month = int(month)
            self.users.add(user)
            self.workshits += 1
            # row 1: hours header, rows 2-32: days, last row: totals
            for row in rows[1:32]:
                if not row or '/' not in row[0]:
                    continue
                day = datetime.strptime(row[0], "%m/%d/%Y").date()
                if day.month != month:  # e.g. February 30th
                    continue
                for hour in HOURS:
                    cell = row[hour + 1] if hour + 1 < len(row) else ''
                    for _ in range(cell.count(POO)):
                        self.poos.append((user, day, hour))
        self.poos.sort(key=lambda p: (p[1], p[2]))

    # ---------- stats ----------

    def print(self):
        self.load()
        if not self.poos:
            print("No poos found!")
            return
        self.print_overview()
        self.print_users()
        self.print_streaks()
        self.print_time_of_day()
        self.print_calendar()
        self.print_records()
        self.print_together()
        self.print_special_poos()
        self.print_chat_stats()

    def print_overview(self):
        title(f"Sciordobot Wrapped {self.year}")
        first, last = self.poos[0], self.poos[-1]
        days = (last[1] - first[1]).days + 1
        pooers = {p[0] for p in self.poos}
        print(f"Total poos: {len(self.poos)} 💩")
        print(f"Users who pooed: {len(pooers)} (workshits created for {len(self.users)} users, {self.workshits} workshits)")
        print(f"Poos per day (everyone together): {len(self.poos) / days:.1f}")
        print(f"If laid end to end, at ~20 cm each, they'd be {len(self.poos) * 0.2:.0f} m long")
        print(f"First poo of the year: {first[0]}, {first[1]:%d %B} at {hour_range(first[2])}")
        days_with_poos = len({p[1] for p in self.poos})
        print(f"Days with at least one poo: {days_with_poos}/{days}")

    def print_users(self):
        title("The leaderboard")
        by_user = Counter(p[0] for p in self.poos)
        top = max(by_user.values())
        for i, (user, n) in enumerate(by_user.most_common(), start=1):
            medal = {1: '🥇', 2: '🥈', 3: '🥉'}.get(i, '  ')
            print(f"  {medal} {i}. {user:<3} {n:>4}  {bar(n, top)}")
        print()
        days_by_user = defaultdict(set)
        poos_by_user_month = defaultdict(Counter)
        for user, day, _ in self.poos:
            days_by_user[user].add(day)
            poos_by_user_month[user][day.month] += 1
        print("Most regular (share of days with at least one poo, since the user's first poo):")
        last_day = self.poos[-1][1]
        regularity = {}
        for user, days in days_by_user.items():
            span = (last_day - min(days)).days + 1
            regularity[user] = len(days) / span
        for i, (user, share) in enumerate(sorted(regularity.items(), key=lambda kv: -kv[1]), start=1):
            print(f"  {i}. {user}: {share:.0%} of days")
        print()
        print("Personal best month:")
        for user in sorted(poos_by_user_month, key=lambda u: -sum(poos_by_user_month[u].values())):
            month, n = poos_by_user_month[user].most_common(1)[0]
            print(f"  {user}: {calendar.month_name[month]} ({n} poos)")

    def print_streaks(self):
        title("Streaks and droughts")
        days_by_user = defaultdict(set)
        for user, day, _ in self.poos:
            days_by_user[user].add(day)
        longest_streak = {}
        longest_drought = {}
        for user, days in days_by_user.items():
            longest_streak[user], longest_drought[user] = streaks(days)
        print("Longest streak of consecutive days with a poo:")
        for i, (user, (n, end)) in enumerate(sorted(longest_streak.items(), key=lambda kv: -kv[1][0])[:5], start=1):
            start = end - timedelta(days=n - 1)
            print(f"  {i}. {user}: {n} days ({start:%d %b} - {end:%d %b})")
        print("Longest drought (days in a row without a poo, between two poos):")
        for i, (user, (n, start)) in enumerate(sorted(longest_drought.items(), key=lambda kv: -kv[1][0])[:5], start=1):
            if n:
                end = start + timedelta(days=n - 1)
                print(f"  {i}. {user}: {n} days ({start:%d %b} - {end:%d %b})")

    def print_time_of_day(self):
        title("Time of day")
        by_hour = Counter(p[2] for p in self.poos)
        top = max(by_hour.values())
        for hour in HOURS:
            print(f"  {hour:>2}:00 {by_hour[hour]:>4} {bar(by_hour[hour], top)}")
        print()
        peak = max(HOURS, key=lambda h: by_hour[h])
        print(f"Peak hour: {hour_range(peak)} ({by_hour[peak]} poos)")
        morning = sum(by_hour[h] for h in range(6, 12))
        print(f"Coffee o'clock (6:00-12:00): {morning / len(self.poos):.0%} of all poos")
        night = [p for p in self.poos if p[2] < 5]
        print(f"Night poos (0:00-5:00): {len(night)} ({Counter(p[0] for p in night).most_common()})")
        print()
        print("Chronotypes (average poo hour, midnight-4:00 counted as 24-28 to not wreck the average):")
        hours_by_user = defaultdict(list)
        for user, _, hour in self.poos:
            hours_by_user[user].append(hour + 24 if hour < 5 else hour)
        averages = {u: sum(h) / len(h) for u, h in hours_by_user.items() if len(h) >= 20}
        for i, (user, avg) in enumerate(sorted(averages.items(), key=lambda kv: kv[1]), start=1):
            tag = "🐦 early bird" if i == 1 else ("🦉 night owl" if i == len(averages) else "")
            print(f"  {i}. {user}: {int(avg) % 24}:{int(avg % 1 * 60):02d} {tag}")
        print()
        print("Creatures of habit (favourite hour and how often it's used):")
        for user in sorted(hours_by_user, key=lambda u: -len(hours_by_user[u])):
            if len(hours_by_user[user]) < 20:
                continue
            hour, n = Counter(h % 24 for h in hours_by_user[user]).most_common(1)[0]
            print(f"  {user}: {hour_range(hour)} ({n / len(hours_by_user[user]):.0%} of their poos)")

    def print_calendar(self):
        title("The calendar")
        by_month = Counter(p[1].month for p in self.poos)
        top = max(by_month.values())
        for month in range(1, 13):
            print(f"  {calendar.month_abbr[month]} {by_month[month]:>4} {bar(by_month[month], top)}")
        best = max(by_month, key=by_month.get)
        print(f"Best month: {calendar.month_name[best]} ({by_month[best]} poos)")
        print()
        by_weekday = Counter(p[1].weekday() for p in self.poos)
        days_count = Counter()  # how many times each weekday occurred in the range
        day = self.poos[0][1]
        while day <= self.poos[-1][1]:
            days_count[day.weekday()] += 1
            day += timedelta(days=1)
        top = max(by_weekday.values())
        for wd in range(7):
            print(f"  {WEEKDAYS[wd]:<9} {by_weekday[wd]:>4} ({by_weekday[wd] / days_count[wd]:.1f}/day) {bar(by_weekday[wd], top)}")
        weekend = by_weekday[5] + by_weekday[6]
        print(f"Weekend poos: {weekend / len(self.poos):.0%} (a fair share would be {(days_count[5] + days_count[6]) / sum(days_count.values()):.0%})")

    def print_records(self):
        title("Records")
        by_day = Counter(p[1] for p in self.poos)
        day, n = by_day.most_common(1)[0]
        who = Counter(p[0] for p in self.poos if p[1] == day)
        print(f"Poopiest day: {day:%A %d %B} with {n} poos ({dict(who)})")
        print(f"Poo-less days: {(self.poos[-1][1] - self.poos[0][1]).days + 1 - len(by_day)}")
        by_user_day = Counter((p[0], p[1]) for p in self.poos)
        (user, day), n = by_user_day.most_common(1)[0]
        print(f"Most poos by one person in one day: {user}, {n} on {day:%d %B}")
        by_user_hour = Counter(p for p in self.poos)
        (user, day, hour), n = by_user_hour.most_common(1)[0]
        print(f"Most poos by one person in one hour: {user}, {n} on {day:%d %B} at {hour_range(hour)}")
        by_day_hour = Counter((p[1], p[2]) for p in self.poos)
        (day, hour), n = by_day_hour.most_common(1)[0]
        who = [p[0] for p in self.poos if p[1] == day and p[2] == hour]
        print(f"Poopiest hour ever: {day:%d %B} at {hour_range(hour)} with {n} poos ({', '.join(who)})")

    def print_together(self):
        title("Together (same day, same hour)")
        by_day_hour = defaultdict(set)
        for user, day, hour in self.poos:
            by_day_hour[(day, hour)].add(user)
        summits = {k: v for k, v in by_day_hour.items() if len(v) > 1}
        print(f"Synchronised poo sessions (2+ people in the same hour): {len(summits)}")
        pairs = Counter()
        for users in summits.values():
            ordered = sorted(users)
            for i, a in enumerate(ordered):
                for b in ordered[i + 1:]:
                    pairs[(a, b)] += 1
        print("Poo soulmates:")
        ranking(pairs, "times together", top=5, fmt=lambda p: f"{p[0]} & {p[1]}")
        if summits:
            (day, hour), users = max(summits.items(), key=lambda kv: (len(kv[1]), kv[0]))
            print(f"Biggest summit: {len(users)} people ({', '.join(sorted(users))}) on {day:%d %B} at {hour_range(hour)}")

    def print_special_poos(self):
        title("Special poos")
        golden = [p for p in self.poos if p[2] == p[1].day]
        print(f"Golden poos (hour == day of the month, e.g. 16:00 on the 16th): {len(golden)}")
        ranking(Counter(p[0] for p in golden), "golden poos", top=5)
        new_year = [p for p in self.poos if p[1] == date(self.year, 1, 1)]
        print(f"New Year's Day poos: {len(new_year)} ({', '.join(sorted({p[0] for p in new_year}))})")
        last_day = date(self.year, 12, 31)
        last = [p for p in self.poos if p[1] == last_day]
        if last:
            user, _, hour = last[-1]
            print(f"Last poo of the year: {user} at {hour_range(hour)}")
        else:
            print(f"Nobody has pooed on {last_day:%d %B} yet.")
        specials = {
            "Christmas Day": date(self.year, 12, 25),
            "Christmas Eve": date(self.year, 12, 24),
            "Valentine's Day": date(self.year, 2, 14),
            "Ferragosto": date(self.year, 8, 15),
            "Halloween": date(self.year, 10, 31),
        }
        for name, day in specials.items():
            who = Counter(p[0] for p in self.poos if p[1] == day)
            if who:
                print(f"{name}: {sum(who.values())} poos {dict(who)}")
        friday_13 = [p for p in self.poos if p[1].weekday() == 4 and p[1].day == 13]
        if friday_13:
            print(f"Friday the 13th: {len(friday_13)} poos 😱")
        palindromes = [p for p in self.poos if p[1].day in (11, 22) and p[2] in (11, 22)]
        if palindromes:
            print(f"Repdigit poos (day and hour both 11 or 22): {len(palindromes)}")

    def print_chat_stats(self):
        if not self.chat_history_file:
            return
        title("The group chat")
        names_to_sigla = get_credential('TELEGRAM_NAMES_TO_SIGLA') or {}
        with open(self.chat_history_file) as f:
            messages = [m for m in json.load(f)['messages'] if m.get('type', 'message') == 'message']
        messages = [m for m in messages if datetime.fromtimestamp(int(m['date_unixtime'])).year == self.year]
        by_user = Counter()
        by_day = Counter()
        poo_emoji = 0
        for m in messages:
            text = m['text'] if isinstance(m['text'], str) else ''.join(
                t if isinstance(t, str) else t.get('text', '') for t in m['text'])
            poo_emoji += text.count(POO)
            if 'from' in m:
                by_user[m['from']] += 1
            by_day[datetime.fromtimestamp(int(m['date_unixtime'])).date()] += 1
        print(f"Messages: {len(messages)}, {POO} used {poo_emoji} times")
        print("Chattiest:")
        ranking(by_user, "messages", top=10)
        day, n = by_day.most_common(1)[0]
        print(f"Chattiest day: {day:%d %B} ({n} messages)")
        poos_by_user = Counter(p[0] for p in self.poos)
        print("Poos per message:")
        ratios = {}
        for name, count in by_user.items():
            sigla = names_to_sigla.get(name)
            if sigla in poos_by_user:
                ratios[sigla] = poos_by_user[sigla] / count
        for i, (sigla, ratio) in enumerate(sorted(ratios.items(), key=lambda kv: -kv[1]), start=1):
            print(f"  {i}. {sigla}: {ratio:.2f}")

    # ---------- structured stats (for the bot and the HTML page) ----------

    def user_stats(self, user):
        """Personal stats of a user, or None if they have no poos."""
        mine = [p for p in self.poos if p[0] == user]
        if not mine:
            return None
        by_user = Counter(p[0] for p in self.poos)
        days = {p[1] for p in mine}
        (streak, streak_end), (drought, drought_start) = streaks(days)
        hours = Counter(p[2] for p in mine)
        favourite_hour, favourite_n = hours.most_common(1)[0]
        by_month = Counter(p[1].month for p in mine)
        best_month, best_month_n = by_month.most_common(1)[0]
        by_weekday = Counter(p[1].weekday() for p in mine)
        weekday, weekday_n = by_weekday.most_common(1)[0]
        by_day = Counter(p[1] for p in mine)
        best_day, best_day_n = by_day.most_common(1)[0]
        mates = Counter()
        slots = defaultdict(set)
        for u, day, hour in self.poos:
            slots[(day, hour)].add(u)
        for users in slots.values():
            if user in users:
                for other in users - {user}:
                    mates[other] += 1
        mate, mate_n = mates.most_common(1)[0] if mates else (None, 0)
        span = (self.poos[-1][1] - min(days)).days + 1
        shifted = [h + 24 if h < 5 else h for _, _, h in mine]
        avg = sum(shifted) / len(shifted)
        return {
            'user': user,
            'total': len(mine),
            'rank': [u for u, _ in by_user.most_common()].index(user) + 1,
            'users': len(by_user),
            'share': len(mine) / len(self.poos),
            'per_day': len(mine) / span,
            'days_with_poo': len(days),
            'days_share': len(days) / span,
            'streak': streak,
            'streak_end': streak_end,
            'drought': drought,
            'drought_start': drought_start,
            'favourite_hour': favourite_hour,
            'favourite_hour_share': favourite_n / len(mine),
            'avg_hour': avg % 24,
            'night_poos': sum(1 for _, _, h in mine if h < 5),
            'morning_share': sum(1 for _, _, h in mine if 6 <= h < 12) / len(mine),
            'best_month': best_month,
            'best_month_n': best_month_n,
            'best_weekday': weekday,
            'best_weekday_n': weekday_n,
            'best_day': best_day,
            'best_day_n': best_day_n,
            'golden': sum(1 for _, d, h in mine if h == d.day),
            'mate': mate,
            'mate_n': mate_n,
            'hours': [hours[h] for h in HOURS],
            'months': [by_month[m] for m in range(1, 13)],
        }

    def global_stats(self):
        by_hour = Counter(p[2] for p in self.poos)
        by_month = Counter(p[1].month for p in self.poos)
        by_day = Counter(p[1] for p in self.poos)
        day, day_n = by_day.most_common(1)[0]
        days = (self.poos[-1][1] - self.poos[0][1]).days + 1
        slots = defaultdict(set)
        for u, d, h in self.poos:
            slots[(d, h)].add(u)
        summit = max(slots.items(), key=lambda kv: (len(kv[1]), kv[0]))
        return {
            'year': self.year,
            'total': len(self.poos),
            'users': len({p[0] for p in self.poos}),
            'per_day': len(self.poos) / days,
            'meters': len(self.poos) * 0.2,
            'peak_hour': max(HOURS, key=lambda h: by_hour[h]),
            'hours': [by_hour[h] for h in HOURS],
            'months': [by_month[m] for m in range(1, 13)],
            'best_month': max(by_month, key=by_month.get),
            'best_day': day,
            'best_day_n': day_n,
            'summit': {'day': summit[0][0], 'hour': summit[0][1], 'users': sorted(summit[1])},
            'sessions': sum(1 for v in slots.values() if len(v) > 1),
            'leaderboard': Counter(p[0] for p in self.poos).most_common(),
        }

    def user_message(self, user):
        """Personal recap for the bot (in Italian, like the rest of the bot)."""
        s = self.user_stats(user)
        if s is None:
            return f"Nessuna 💩 nel {self.year}: il tuo Wrapped è vuoto! 🐦"
        medal = {1: '🥇', 2: '🥈', 3: '🥉'}.get(s['rank'], '')
        lines = [
            f"💩 Il tuo Sciordobot Wrapped {self.year} 💩",
            "",
            f"{medal + ' ' if medal else ''}Hai fatto {s['total']} 💩: {s['rank']}º su {s['users']}, "
            f"il {s['share']:.0%} di tutte le 💩 del gruppo.",
            f"📅 {s['per_day']:.1f} 💩 al giorno, e almeno una 💩 nel {s['days_share']:.0%} dei giorni.",
            f"⏰ L'ora preferita: {hour_range(s['favourite_hour'])} ({s['favourite_hour_share']:.0%} delle tue 💩). "
            f"Ora media: {int(s['avg_hour'])}:{int(s['avg_hour'] % 1 * 60):02d}.",
            f"🔥 Striscia record: {s['streak']} giorni di fila (fino al {s['streak_end']:%d/%m}).",
        ]
        if s['drought']:
            lines.append(f"🏜️ Siccità record: {s['drought']} giorni senza (dal {s['drought_start']:%d/%m}).")
        lines += [
            f"🗓️ Mese migliore: {MONTHS_IT[s['best_month'] - 1]} ({s['best_month_n']} 💩). "
            f"Giorno migliore: {s['best_day']:%d/%m} ({s['best_day_n']} 💩).",
        ]
        if s['night_poos']:
            lines.append(f"🌙 Cacche notturne (0-5): {s['night_poos']}.")
        if s['golden']:
            lines.append(f"✨ 💩 d'oro (ora = giorno del mese): {s['golden']}.")
        if s['mate']:
            lines.append(f"🤝 Anima gemella di 💩: {s['mate']} (nella stessa ora {s['mate_n']} volte).")
        return "\n".join(lines)

    def to_json(self):
        """Everything the HTML page needs."""
        return {
            'global': self.global_stats(),
            'users': {u: self.user_stats(u) for u in sorted({p[0] for p in self.poos})},
        }

    def write_html(self, path):
        with open(os.path.join(os.path.dirname(__file__), 'wrapped_template.html')) as f:
            template = f.read()
        data = json.dumps(self.to_json(), ensure_ascii=False, default=str)
        with open(path, 'w') as f:
            f.write(template.replace('/*WRAPPED_DATA*/null', data))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--year', type=int, default=date.today().year)
    parser.add_argument('--chat', help="Telegram JSON export of the group chat")
    parser.add_argument('--html', help="write a shareable HTML page to this file instead of printing")
    parser.add_argument('--cache', help="JSON file where to store/read the raw sheet values")
    args = parser.parse_args()
    wrapped = Wrapped(args.year, args.cache, args.chat)
    if args.html:
        wrapped.load()
        wrapped.write_html(args.html)
    else:
        wrapped.print()


if __name__ == '__main__':
    main()
