"""Isolated test calendar. Only imported by test tools, never by opora."""

from datetime import UTC, datetime
from time import monotonic
from unittest.mock import patch


class TestCalendar:
    start = monotonic()
    month = 3

    @classmethod
    def now(cls, zone):
        from datetime import timedelta

        return datetime(2027, cls.month, 16, 9, tzinfo=UTC) + timedelta(
            seconds=monotonic() - cls.start
        )


def april():
    TestCalendar.month = 3
    return patch("opora.core.datetime", TestCalendar)


if __name__ == "__main__":
    import uvicorn

    from opora.app import app

    @app.middleware("http")
    async def advance(request, next_response):
        if request.url.path.endswith("/receipt"):
            TestCalendar.month = 4
        return await next_response(request)

    with april():
        uvicorn.run(app, port=8027, access_log=False)
