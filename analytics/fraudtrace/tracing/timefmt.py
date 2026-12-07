"""Convert ts_min (minutes since the dataset start) to the ISO strings used in results."""
import datetime as dt

from fraudtrace import config

_START = dt.datetime.fromisoformat(config.DATASET_START)


def iso_from_minutes(ts_min: float) -> str:
    """e.g. 2895 -> '2022-09-03T00:15' (UTC by convention; the data has no time zone)."""
    return (_START + dt.timedelta(minutes=ts_min)).strftime("%Y-%m-%dT%H:%M")
