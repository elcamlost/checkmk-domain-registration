import time

from tests.conftest import Metric, Result, State, check

DAY = 86400
DEFAULT_PARAMS = {"levels_days": ("fixed", (30.0, 14.0))}


def make_section(**overrides):
    record = {
        "domain": "example.com",
        "source": "rdap",
        "expires": int(time.time()) + 100 * DAY,
        "created": None,
        "status": [],
        "registrar": None,
        "state": None,
        "not_found": False,
        "error": None,
    }
    record.update(overrides)
    return {record["domain"]: record}


def run_check(section, item="example.com", params=DEFAULT_PARAMS):
    return list(check.check_domain_registration(item, params, section))


def states(results):
    return [r.state for r in results if isinstance(r, Result)]


def metrics(results):
    return {m.name: m for m in results if isinstance(m, Metric)}


class TestParse:
    def test_parses_json_line(self):
        section = check.parse_domain_registration([['{"domain": "a.ru", "expires": 1}']])
        assert section["a.ru"]["expires"] == 1

    def test_skips_malformed_lines(self):
        section = check.parse_domain_registration([["not json"], ['{"domain": "a.ru"}']])
        assert list(section) == ["a.ru"]

    def test_skips_records_without_domain(self):
        section = check.parse_domain_registration([['{"expires": 1}']])
        assert section == {}

    def test_skips_valid_json_that_is_not_an_object(self):
        section = check.parse_domain_registration([["null"], ["123"], ['["x"]'], ['{"domain": "a.ru"}']])
        assert list(section) == ["a.ru"]


class TestDiscovery:
    def test_one_service_per_domain(self):
        section = {"a.ru": {}, "b.com": {}}
        items = {s.item for s in check.discover_domain_registration(section)}
        assert items == {"a.ru", "b.com"}


class TestExpiryLevels:
    def test_far_future_is_ok(self):
        results = run_check(make_section(expires=int(time.time()) + 100 * DAY))
        assert State.OK in states(results)
        assert State.WARN not in states(results)
        assert State.CRIT not in states(results)

    def test_within_warn_window(self):
        results = run_check(make_section(expires=int(time.time()) + 20 * DAY))
        assert State.WARN in states(results)

    def test_within_crit_window(self):
        results = run_check(make_section(expires=int(time.time()) + 5 * DAY))
        assert State.CRIT in states(results)

    def test_expired_is_crit(self):
        results = run_check(make_section(expires=int(time.time()) - 5 * DAY))
        assert State.CRIT in states(results)

    def test_emits_days_metric(self):
        results = run_check(make_section(expires=int(time.time()) + 50 * DAY))
        m = metrics(results)["domain_expiry_days"]
        assert 49 <= m.value <= 50

    def test_no_expiry_is_warn(self):
        results = run_check(make_section(expires=None))
        assert State.WARN in states(results)
        assert "domain_expiry_days" not in metrics(results)


class TestStatusClassification:
    def test_client_hold_is_crit(self):
        results = run_check(make_section(status=["clientHold"]))
        assert State.CRIT in states(results)

    def test_redemption_period_is_crit(self):
        results = run_check(make_section(status=["redemption period"]))
        assert State.CRIT in states(results)

    def test_inactive_is_warn(self):
        results = run_check(make_section(status=["inactive"]))
        assert State.WARN in states(results)

    def test_active_status_is_clean(self):
        results = run_check(make_section(status=["active"]))
        assert set(states(results)) == {State.OK}


class TestDelegation:
    def test_not_delegated_ru_is_warn(self):
        results = run_check(make_section(state=["REGISTERED", "VERIFIED"], status=["REGISTERED", "VERIFIED"]))
        assert State.WARN in states(results)

    def test_delegated_ru_is_ok(self):
        results = run_check(make_section(state=["REGISTERED", "DELEGATED"], status=["REGISTERED", "DELEGATED"]))
        assert State.WARN not in states(results)


class TestErrorHandling:
    def test_error_record_is_unknown(self):
        results = run_check(make_section(error="rdap: timeout; whois: refused"))
        assert states(results) == [State.UNKNOWN]

    def test_not_found_is_crit(self):
        results = run_check(make_section(not_found=True, expires=None))
        assert states(results) == [State.CRIT]
        assert "not registered" in results[0].summary

    def test_missing_item_yields_nothing(self):
        assert run_check(make_section(), item="other.com") == []
