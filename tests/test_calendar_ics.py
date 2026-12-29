"""Calendário .ics no Início: python3 -m unittest discover tests"""
import asyncio
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import calendar_ics  # noqa: E402
import feeds  # noqa: E402


def ics(*events: str, name: str = "Família") -> str:
    body = "\r\n".join(events)
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nX-WR-CALNAME:{name}\r\n{body}\r\nEND:VCALENDAR\r\n"


def event(summary: str, start: str, extra: str = "") -> str:
    return f"BEGIN:VEVENT\r\nSUMMARY:{summary}\r\nDTSTART{start}\r\n{extra}END:VEVENT"


FUTURE = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y%m%dT%H%M%SZ")
SOON = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y%m%d")
OLD = "20000101T100000Z"


class Parse(unittest.TestCase):
    def test_upcoming_only_sorted(self):
        text = ics(event("Passou", f":{OLD}"), event("Depois", f":{FUTURE}"), event("Dia", f";VALUE=DATE:{SOON}"))
        view = calendar_ics.parse(text)
        self.assertEqual(view["title"], "Família")
        self.assertEqual([e["title"] for e in view["events"]], ["Dia", "Depois"])
        self.assertTrue(view["events"][0]["all_day"])

    def test_folded_lines_and_escapes(self):
        text = ics("BEGIN:VEVENT\r\nSUMMARY:Reunião\\, sala\r\n 2\r\nDTSTART:" + FUTURE + "\r\nEND:VEVENT")
        self.assertEqual(calendar_ics.parse(text)["events"][0]["title"], "Reunião, sala2")

    def test_recurring_events_left_out(self):
        view = calendar_ics.parse(ics(event("Todo mês", f":{FUTURE}", "RRULE:FREQ=MONTHLY\r\n")))
        self.assertEqual(view["events"], [])

    def test_tzid_is_used(self):
        text = ics(event("Local", ";TZID=America/Sao_Paulo:20990101T090000"))
        at = calendar_ics.parse(text)["events"][0]["at"]
        self.assertEqual(datetime.fromtimestamp(at, timezone.utc).hour, 12)

    def test_not_a_calendar(self):
        with self.assertRaises(calendar_ics.CalendarError):
            calendar_ics.parse("<html>oi</html>")


class Read(unittest.TestCase):
    def test_fetch_error_is_reported(self):
        with mock.patch.object(calendar_ics, "_cache", {}), mock.patch.object(feeds, "fetch", mock.AsyncMock(side_effect=feeds.FeedError("fora do ar"))):
            with self.assertRaises(calendar_ics.CalendarError):
                asyncio.run(calendar_ics.read("https://ex.com/cal.ics"))


if __name__ == "__main__":
    unittest.main()
