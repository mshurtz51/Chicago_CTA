import io
import json
import unittest
from datetime import date
from unittest.mock import patch
from zipfile import ZipFile

from refresh_exploration import federal_rows, schedule_summary


def feed(frequencies=""):
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr(
            "calendar.txt",
            "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
            "regular,1,1,1,1,1,0,0,20261201,20261231\n"
            "weekend,0,0,0,0,0,1,1,20261201,20261231\n",
        )
        archive.writestr(
            "calendar_dates.txt",
            "service_id,date,exception_type\n"
            "regular,20261208,2\nspecial,20261208,1\n",
        )
        archive.writestr(
            "routes.txt",
            "route_id,route_short_name,route_long_name,route_type\n"
            "red,Red,Red Line,1\n22,22,Clark,3\n",
        )
        archive.writestr(
            "trips.txt",
            "route_id,service_id,trip_id\n"
            "red,regular,1\n22,regular,2\nred,special,3\n"
            "22,weekend,4\n22,weekend,5\n",
        )
        archive.writestr(
            "stop_times.txt",
            "trip_id,departure_time\n"
            "1,05:00:00\n2,06:00:00\n3,25:10:00\n4,07:00:00\n5,23:00:00\n",
        )
        archive.writestr("frequencies.txt", "trip_id,start_time,end_time,headway_secs\n" + frequencies)
    data.seek(0)
    return ZipFile(data)


class ExplorationTests(unittest.TestCase):
    def test_schedule_respects_calendar_exceptions_and_dates(self):
        with feed() as archive:
            result = schedule_summary(archive, date(2026, 12, 8))
        self.assertEqual(result["weekday"]["date"], "2026-12-08")
        self.assertEqual([(row["id"], row["trips"]) for row in result["weekday"]["routes"]], [("red", 1)])
        self.assertEqual(result["weekday"]["routes"][0]["first_start"], 25 * 3600 + 10 * 60)
        self.assertEqual(result["saturday"]["date"], "2026-12-12")
        self.assertEqual(result["saturday"]["routes"][0]["trips"], 2)
        self.assertEqual(result["sunday"]["routes"][0]["trips"], 2)

    def test_frequency_service_is_not_silently_miscounted(self):
        with feed("1,08:00:00,09:00:00,600\n") as archive:
            with self.assertRaisesRegex(ValueError, "frequency-based"):
                schedule_summary(archive, date(2026, 12, 8))

    def test_federal_rows_preserve_missing_values_and_reject_duplicates(self):
        row = {"month_year": "2026-10-01T00:00:00", "mode": "MB",
               "ridership": "50", "vehicle_revenue_hours": None}
        with patch("refresh_exploration.urlopen", return_value=io.BytesIO(json.dumps([row]).encode())):
            self.assertEqual(federal_rows(), [{"month": "2026-10", "mode": "MB", "rides": 50, "hours": None}])
        with patch("refresh_exploration.urlopen", return_value=io.BytesIO(json.dumps([row, row]).encode())):
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                federal_rows()


if __name__ == "__main__":
    unittest.main()
