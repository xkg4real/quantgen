"""Isolated stock factor contracts using synthetic snapshots and fixed evaluation clocks."""
from copy import deepcopy
from datetime import date, datetime, timedelta
import json
import unittest

from core.market.models import Instrument
from core.research.qscore_factors import compute_factors


DAY = date(2026, 11, 24)
NOW = datetime.fromisoformat("2026-11-24T11:00:02+09:00")
STOCK = Instrument("domestic_stock", "005930")


def weekdays(end, count):
    days = []
    while len(days) < count:
        if end.weekday() < 5:
            days.append(end.isoformat())
        end -= timedelta(days=1)
    return days[::-1]


DAYS = weekdays(DAY - timedelta(days=1), 30)
CLOSES = [100.0 + i % 5 for i in range(30)]


def score(context=None, *, prices=CLOSES, dates=DAYS, now=NOW, symbol=STOCK.symbol, **kw):
    result = compute_factors(prices, dates, adjusted=kw.pop("adjusted", True), symbol=symbol,
                             now=now, context=context, **kw)
    json.dumps(result, allow_nan=False)
    return result


def peer_rows(subject, metric, own, others, day=DAYS[-1]):
    members = [subject.symbol] + [("000001", "000002")[i] if subject.asset == "domestic_stock"
                                  else ("NAS:AAA", "NAS:BBB")[i] for i in range(len(others))]
    keys = dict(metric=metric, unit="x", period="TTM", basis="IFRS consolidated", as_of=day)
    return dict(keys, subject=subject, membership=dict(verified=True, kind="sector", id="sector-1",
                source="fixture", proof="verified fixture membership", as_of=day, members=members),
                observations=[dict(keys, member=member, value=value, source="fixture")
                              for member, value in zip(members, [own, *others])])


def quote():
    return dict(instrument=STOCK, key_figures={"per": 8, "pbr": .9, "eps": 10, "bps": 100},
                valuation_source="KIS", valuation_observed_at=NOW.isoformat())


def short_rows():
    rows = [(d, 3.0 if i < 19 else 5.0, 100) for i, d in enumerate(DAYS[-20:])]
    return dict(instrument=STOCK, short_source="KIS", short_received_at=NOW.isoformat(),
                short_selling=dict(latest=dict(date=DAYS[-1], short_ratio_pct=5.0, short_qty=100),
                                   average=dict(sessions=20, first_date=DAYS[-20], last_date=DAYS[-1],
                                                short_ratio_pct=3.1, reported_ratio=20), daily=rows))


def book():
    return dict(instrument=STOCK, orderbook_session=(DAY.isoformat(), "09:00", "15:30"),
                orderbook=dict(format="quantgen.stock-depth/1", source="KIS", market_date=DAY.isoformat(),
                               provider_time="110000", received_at=NOW.isoformat(),
                               levels=[dict(ask_price=101, bid_price=100, ask_qty=10, bid_qty=30)]))


class QscoreFactorsAcceptance(unittest.TestCase):
    def test_observed_absolute_bands_missing_and_peer_basis(self):
        absolute = score(quote())["valuation"]
        self.assertEqual((absolute["status"], absolute["mode"], absolute["score"]), ("ready", "absolute_bands", 65))
        self.assertNotIn("peer_mean", absolute["raw"])
        for change in (dict(key_figures={"per": -1, "pbr": 1}), dict(key_figures={"per": 0, "pbr": 1}),
                       dict(key_figures={"per": 8, "pbr": 1, "eps": -2}),
                       dict(valuation_source=None), dict(valuation_observed_at="2026-11-07T09:00+09:00"),
                       dict(valuation_observed_at="2026-11-24T12:00+09:00")):
            with self.subTest(change=change):
                self.assertIsNone(score(dict(quote(), **change))["valuation"]["score"])

        records = [peer_rows(STOCK, "per", 8, [10, 14]), peer_rows(STOCK, "pbr", 1, [1.5, 2.5])]
        context = dict(quote(), valuation_snapshots=records)
        verified = score(context)["valuation"]
        self.assertEqual(verified["mode"], "verified_peer")
        self.assertEqual(verified["raw"]["metrics"]["per"]["peer_mean"], 12)
        self.assertEqual(verified["raw"]["metrics"]["pbr"]["peers"], 2)
        mismatched = deepcopy(context)
        mismatched["valuation_snapshots"][0]["observations"][0]["period"] = "forecast"
        self.assertEqual(score(mismatched)["valuation"]["mode"], "absolute_bands")

    def test_us_local_snapshot_date_and_same_day_release_time(self):
        stock = Instrument("overseas_stock", "XYZ", "NAS")
        ny = datetime.fromisoformat("2026-11-24T15:01:00-05:00")  # already the 25th in Seoul
        def valuation(observation_day, known=None):
            records = [peer_rows(stock, "per", 8, [10, 14], observation_day),
                       peer_rows(stock, "pbr", 1, [1.5, 2.5], observation_day)]
            if known:
                for record in records:
                    record["observed_at"] = known
            return score(dict(instrument=stock, valuation_snapshots=records), symbol=stock.symbol, now=ny,
                         asset="overseas_stock")["valuation"]
        self.assertIsNone(valuation("2026-11-25")["score"])
        self.assertIsNone(valuation("2026-11-24")["score"])
        self.assertIsNone(valuation("2026-11-24", "2026-11-24T16:00:00-05:00")["score"])
        self.assertEqual(valuation("2026-11-24", "2026-11-24T15:00:00-05:00")["mode"], "verified_peer")

    def test_short_compares_reported_percentages_with_matching_closes(self):
        context = short_rows()
        prices = CLOSES[:-1] + [90]
        short = score(context, prices=prices)["short"]
        self.assertEqual(short["status"], "ready")
        self.assertEqual(short["raw"]["delta_pp"], 1.9)
        self.assertLess(short["score"], 50)
        self.assertEqual(score(context, prices=CLOSES[:-1] + [150])["short"]["score"], 50)
        for key, value in (("reported_ratio", True), ("reported_ratio", 3), ("short_ratio_pct", 60),
                           ("first_date", DAYS[-22]), ("last_date", DAYS[-2])):
            snapshot = deepcopy(context)
            snapshot["short_selling"]["average"][key] = value
            self.assertIsNone(score(snapshot)["short"]["score"])
        context["short_selling"]["daily"][-1] = (DAYS[-2], 5.0, 200)
        self.assertIsNone(score(context)["short"]["score"])

    def test_short_does_not_use_future_receipts_or_unclosed_session(self):
        context = short_rows()
        for instant in ("2026-11-24T11:01:00+09:00", "2026-11-23T10:00:00+09:00", "2026-11-23T15:31:00+09:00",
                        "2026-11-14T13:00:00+09:00", None):
            self.assertIsNone(score(dict(context, short_received_at=instant))["short"]["score"])
        self.assertIsNone(score(context, now=NOW + timedelta(days=9))["short"]["score"])
        self.assertIsNone(score(context, asset="overseas_stock")["short"]["score"])

    def test_book_requires_event_date_and_two_sided_executable_snapshot(self):
        result = score(book())["orderbook"]
        self.assertEqual((result["mode"], result["raw"]["spread_krw"], result["score"]), ("dated_depth", 1.0, 62.5))
        for change in (dict(market_date=""), dict(market_date="2026-11-20"), dict(provider_time="050000"),
                       dict(provider_as_of="2026-11-24T10:59:58+09:00"), dict(source=None),
                       dict(received_at="2026-11-24T10:58:00+09:00"), dict(received_at=None)):
            context = book()
            context["orderbook"].update(change)
            self.assertIsNone(score(context)["orderbook"]["score"])
        context = book()
        context["orderbook"]["market_date"] = ""
        context["orderbook"]["provider_as_of"] = "2026-11-24T11:00:00+09:00"
        self.assertEqual(score(context)["orderbook"]["mode"], "dated_depth")
        self.assertIsNone(score(dict(context, orderbook_as_of="2026-11-24T10:59:59+09:00"))["orderbook"]["score"])
        for change in (dict(ask_qty=0), dict(bid_qty=None), dict(ask_price=99)):
            context = book()
            context["orderbook"]["levels"][0].update(change)
            self.assertIsNone(score(context)["orderbook"]["score"])
        self.assertIsNone(score(book(), now=NOW + timedelta(seconds=121))["orderbook"]["score"])

    def test_book_uses_calendar_window_and_excludes_closing_auction(self):
        for stamp, session in (("2026-12-25T11:00:02+09:00", None), ("2026-11-24T15:22:00+09:00", (DAY.isoformat(), "09:00", "15:30")),
                               ("2026-11-24T09:42:00+09:00", (DAY.isoformat(), "10:00", "16:30"))):
            context = book()
            moment = datetime.fromisoformat(stamp)
            context["orderbook_session"] = session
            context["orderbook"].update(market_date=moment.date().isoformat(), provider_time=moment.strftime("%H%M%S"), received_at=stamp)
            self.assertIsNone(score(context, now=moment)["orderbook"]["score"])

    def test_rebound_needs_range_reentry_and_two_closes(self):
        prices = [100, 110] * 10
        def rebound(tail):
            return score(prices=prices + tail, dates=DAYS[-23:])["rebound"]
        recovered = rebound([100, 102, 105])
        self.assertGreater(recovered["score"], 50)
        self.assertTrue(recovered["raw"]["recovered_range"])
        self.assertLess(rebound([99, 95, 90])["score"], 50)
        self.assertLessEqual(rebound([90, 92, 95])["score"], 50)
        self.assertLessEqual(rebound([99, 102, 100])["score"], 50)
        self.assertIsNone(score(prices=CLOSES[:10], dates=DAYS[:10])["rebound"]["score"])
        self.assertIsNone(score(adjusted=False)["rebound"]["score"])
        self.assertIsNone(score(prices=[100] * len(DAYS))["rebound"]["score"])

    def test_rebound_excludes_intraday_bar_and_preserves_past_only_score(self):
        for zone_day, during, after, asset in (
                ("2026-11-24", "2026-11-24T10:00+09:00", "2026-11-24T15:30+09:00", "domestic_stock"),
                ("2026-11-24", "2026-11-24T15:30-05:00", "2026-11-24T16:00-05:00", "overseas_stock"),
                ("2026-06-24", "2026-06-24T15:30-04:00", "2026-06-24T16:00-04:00", "overseas_stock")):
            days = weekdays(date.fromisoformat(zone_day), 30)
            expected = score(prices=CLOSES[:-1], dates=days[:-1], now=during, asset=asset)["rebound"]
            actual = score(quote(), dates=days, symbol="NAS:XYZ", now=during, asset=asset)["rebound"]
            self.assertEqual(expected, actual)
            self.assertEqual(score(dates=days, now=after, asset=asset)["rebound"], expected)
            next_day = datetime.fromisoformat(after) + timedelta(days=1)
            self.assertEqual(score(dates=days, now=next_day, asset=asset)["rebound"]["raw"]["as_of"], zone_day)

    def test_unavailable_not_replaced_by_zero_and_input_is_immutable(self):
        context = book()
        original = deepcopy(context)
        result = score(context)
        self.assertEqual(context, original)
        self.assertIsNone(result["short"]["score"])
        self.assertTrue(all(row["explanation"] and row["explanation_en"] for row in result.values()))
        for today in (None, "2026-11-24", "invalid"):
            self.assertTrue(all(row["score"] is None for row in score(now=today).values()))


if __name__ == "__main__":
    unittest.main()
