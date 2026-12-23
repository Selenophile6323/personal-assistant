# Personal assistant

One app for my day and my money. I work a full-time remote job, an evening retail shift three days a
week, and take a live AI class every night, while paying down credit card debt. I had a week planner, a
phone widget and a budget spreadsheet; this app brings them together.

**Built with:** Python, Streamlit, SQLite, pandas, Altair, pytest

> 🔗 **Live demo:** https://selenophile-personal-assistant.streamlit.app
> The demo uses made-up sample data.

![Today page](screenshots/today.png)

## What it does

| Page | What you can do |
|---|---|
| **Today** | See what's on now and next, tonight's bedtime and sleep, a timeline of the day, a checklist, a water tracker with a 14-day chart, today's reminders, upcoming paydays and bills, a quick expense log, and three good things to write before bed. A new quote and affirmation each day. |
| **Schedule** | A week at a glance on 24-hour bars, wake and bed times for each day, and warnings (tight gaps between jobs, short nights, unknown shift times). Change any single day's shift. When a shift clashes with class, the app finds a free hour later in the week to watch the recording. |
| **Appointments** | Add upcoming appointments (date, time, place, notes). The Today page shows a reminder the day before and on the day, and each one can be downloaded as a calendar file that sets a phone alert the day before. |
| **Budget** | Log expenses and paycheques, compare spending with each budget line, edit the monthly budget, add bill due days, and see upcoming paydays with planned savings and card transfers. Export expenses to CSV. |
| **Debt payoff** | Enter card balances and rates, choose a monthly payment and a strategy (highest interest first or smallest balance first), and see the debt-free date, total interest, a balance chart, a "what if I pay more" table and a month-by-month schedule. |
| **Settings** | Sleep and water goals, travel times, class time, job names and hours, the usual week, reminders, a JSON backup download, and a reset. |

| | |
|---|---|
| ![Schedule](screenshots/schedule.png) | ![Budget](screenshots/budget.png) |
| ![Debt payoff](screenshots/debt-payoff.png) | ![Settings](screenshots/settings.png) |

## How it's built

```
app.py              the entry point: sets up the pages and sidebar
views/              one file per page (today, schedule, appointments, budget, debt, settings)
core/planner.py     builds each day's plan: wake, meals, work, travel, class, bedtime, free time
core/money.py       paydays, bill dates and the card payoff simulation
core/appointments.py upcoming appointments, day-before reminders, calendar (.ics) files
core/store.py       SQLite storage: everything you log or edit is saved here
core/ui.py          shared helpers: chart styles, tiles, quotes, time zone
data/sample/        the made-up starting profile used by the public demo
core/sync.py        optional: shares data with the phone app through a private Supabase login
core/sync_ui.py     the sign-in box, status line and when to sync
tests/              pytest tests for the planner, appointments and the money maths
```

- **The planning and money logic has no Streamlit code in it,** so it is tested on its own
  (`python -m pytest`). One test checks the payoff simulation against my original spreadsheet
  (7 months, about $301 interest).
- **Saving:** the first run copies a starting profile (JSON) into a SQLite database. After that, every
  change (water, expenses, paycheques, budget lines, bill due days, card balances, one-off shift changes)
  is saved to the database.
- **Privacy:** real numbers live in `data/personal/profile.json`, which is in `.gitignore`. Without it,
  the app runs on `data/sample/profile.json`, so the public version never shows real data.

- **Phone:** a [companion phone app](https://github.com/Selenophile6323/personal-assistant-phone) for iPhone and Android shares the same data. SQLite stays the main copy on the laptop; changes are
  compared with the last sync and sent or fetched, so both keep working offline. The public demo never syncs.

## Run it on your computer

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

To use your own numbers, copy `data/sample/profile.json` to `data/personal/profile.json` and edit it, or
just change things in the app.

Run the tests with `pip install pytest` and then `python -m pytest`.

## Notes

- On Streamlit Community Cloud the database is reset when the app restarts, so the demo starts fresh
  from the sample data. Use **Settings → Download a backup** to keep a copy of anything you logged.
- Card minimum payments default to a guess (3% of the balance, at least $10) until you enter the real ones.
