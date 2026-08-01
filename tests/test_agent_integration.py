import calendar
import json
import os
import threading
import time
import urllib.error

import pytest

from tests.conftest import agent, rdap_doc, ripn_doc


def run(
    capsys,
    domains,
    *,
    rdap=None,
    timeout=30,
    endpoints=None,
    cache_ttl=0,
    cache_dir=None,
    cache_scope=None,
    max_lookups=None,
):
    # Caching is off by default here so each test's fetch is deterministic; the
    # dedicated cache tests opt in with a per-test cache_dir.
    argv = []
    for d in domains:
        argv += ["--domain", d]
    argv += ["--timeout", str(timeout)]
    argv += ["--cache-ttl", str(cache_ttl)]
    if cache_dir is not None:
        argv += ["--cache-dir", str(cache_dir)]
    if cache_scope is not None:
        argv += ["--cache-scope", cache_scope]
    if max_lookups is not None:
        argv += ["--max-lookups", str(max_lookups)]
    for tld, url in (endpoints or {}).items():
        argv += ["--rdap-endpoint", f"{tld}={url}"]
    agent.main(argv, rdap_fetch=rdap)
    return records(capsys.readouterr().out)


def records(out):
    lines = out.splitlines()
    assert lines[0] == "<<<domain_registration:sep(0)>>>"
    return [json.loads(line) for line in lines[1:] if line]


class TestSectionOutput:
    def test_one_record_per_domain(self, capsys):
        recs = run(capsys, ["a.com", "b.com"], rdap=lambda u, t: rdap_doc())
        assert [r["domain"] for r in recs] == ["a.com", "b.com"]

    def test_records_are_valid_json(self, capsys):
        recs = run(capsys, ["example.com"], rdap=lambda u, t: rdap_doc())
        assert isinstance(recs[0], dict)


class TestEndpointRouting:
    def _capture_url(self, target):
        seen = {}

        def fetch(url, timeout):
            seen["url"] = url
            return target

        return fetch, seen

    def test_gtld_uses_bootstrap_redirector(self, capsys):
        fetch, seen = self._capture_url(rdap_doc())
        run(capsys, ["example.com"], rdap=fetch)
        assert seen["url"] == "https://rdap.org/domain/example.com"

    def test_ru_uses_ripn_cctld_endpoint(self, capsys):
        fetch, seen = self._capture_url(ripn_doc())
        run(capsys, ["libhof.ru"], rdap=fetch)
        assert seen["url"] == "https://cctld.ru/tci-ripn-rdap/domain/libhof.ru"

    def test_io_uses_identity_digital_endpoint(self, capsys):
        fetch, seen = self._capture_url(rdap_doc())
        run(capsys, ["nic.io"], rdap=fetch)
        assert seen["url"] == "https://rdap.identitydigital.services/rdap/domain/nic.io"

    def test_kz_uses_kaznic_endpoint(self, capsys):
        fetch, seen = self._capture_url(rdap_doc())
        run(capsys, ["nic.kz"], rdap=fetch)
        assert seen["url"] == "https://rdap.nic.kz/domain/nic.kz"

    def test_rf_punycode_endpoint_and_idna(self, capsys):
        fetch, seen = self._capture_url(ripn_doc())
        run(capsys, ["пример.рф"], rdap=fetch)
        assert seen["url"] == "https://cctld.ru/tci-ripn-rdap/domain/xn--e1afmkfd.xn--p1ai"

    def test_custom_endpoint_override_wins(self, capsys):
        fetch, seen = self._capture_url(rdap_doc())
        run(capsys, ["example.de"], rdap=fetch, endpoints={"de": "https://rdap.denic.de/domain/"})
        assert seen["url"] == "https://rdap.denic.de/domain/example.de"

    def test_override_can_replace_builtin(self, capsys):
        fetch, seen = self._capture_url(ripn_doc())
        run(capsys, ["libhof.ru"], rdap=fetch, endpoints={"ru": "https://my.mirror/domain/"})
        assert seen["url"] == "https://my.mirror/domain/libhof.ru"

    def test_trailing_dot_still_routes_by_tld(self, capsys):
        # "example.ru." (fully-qualified form) must still resolve the .ru TLD and
        # use the off-bootstrap RIPN endpoint, not fall through to rdap.org.
        fetch, seen = self._capture_url(ripn_doc())
        run(capsys, ["example.ru."], rdap=fetch)
        assert seen["url"] == "https://cctld.ru/tci-ripn-rdap/domain/example.ru"

    def test_endpoint_without_trailing_slash_is_normalised(self, capsys):
        fetch, seen = self._capture_url(rdap_doc())
        run(capsys, ["example.de"], rdap=fetch, endpoints={"de": "https://rdap.denic.de/domain"})
        assert seen["url"] == "https://rdap.denic.de/domain/example.de"


class TestDateParsing:
    UTC_2027 = calendar.timegm((2027, 1, 1, 0, 0, 0, 0, 0, 0))

    def test_z_suffix_is_utc(self):
        assert agent._parse_date("2027-01-01T00:00:00Z") == self.UTC_2027

    def test_fractional_seconds(self):
        assert agent._parse_date("2027-01-01T00:00:00.000000Z") == self.UTC_2027

    def test_naive_forms_are_treated_as_utc(self):
        for text in ("2027-01-01", "2027-01-01 00:00:00", "2027-01-01T00:00:00"):
            assert agent._parse_date(text) == self.UTC_2027

    def test_explicit_offset_is_respected(self):
        # 2027-01-01T02:00:00+02:00 is the same instant as 2027-01-01T00:00:00Z.
        assert agent._parse_date("2027-01-01T02:00:00+02:00") == self.UTC_2027

    def test_naive_date_independent_of_server_timezone(self):
        text = "2027-06-15T12:00:00"
        expected = calendar.timegm((2027, 6, 15, 12, 0, 0, 0, 0, 0))
        original = os.environ.get("TZ")
        try:
            for tz in ("UTC", "America/New_York", "Asia/Kolkata"):
                os.environ["TZ"] = tz
                time.tzset()
                assert agent._parse_date(text) == expected
        finally:
            if original is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = original
            time.tzset()

    def test_empty_or_unparseable_is_none(self):
        assert agent._parse_date("") is None
        assert agent._parse_date(None) is None
        assert agent._parse_date("not-a-date") is None


class TestGtldParsing:
    def test_expiry_registrar_status(self, capsys):
        recs = run(capsys, ["example.com"], rdap=lambda u, t: rdap_doc(status=["client transfer prohibited"]))
        r = recs[0]
        assert r["source"] == "rdap"
        assert r["expires"] is not None
        assert r["registrar"] == "Example Registrar"
        assert r["status"] == ["client transfer prohibited"]
        assert r["error"] is None


class TestMalformedVcard:
    """A broken registrar vCard must not discard the rest of the record."""

    @staticmethod
    def _fetch(vcard):
        doc = {
            "events": [{"eventAction": "expiration", "eventDate": "2027-01-01T00:00:00Z"}],
            "status": ["active"],
            "entities": [{"roles": ["registrar"], "vcardArray": vcard}],
        }
        return lambda u, t: doc

    def test_null_vcard(self, capsys):
        r = run(capsys, ["x.com"], rdap=self._fetch(None))[0]
        assert r["error"] is None and r["expires"] is not None
        assert r["registrar"] is None

    def test_truncated_property(self, capsys):
        r = run(capsys, ["x.com"], rdap=self._fetch(["vcard", [["fn", {}]]]))[0]
        assert r["error"] is None and r["expires"] is not None
        assert r["registrar"] is None

    def test_non_dict_params_still_yields_name(self, capsys):
        r = run(capsys, ["x.com"], rdap=self._fetch(["vcard", [["fn", "oops", "text", "Acme Inc"]]]))[0]
        assert r["error"] is None
        assert r["registrar"] == "Acme Inc"

    def test_handle_fallback_when_no_fn(self, capsys):
        doc = {
            "events": [],
            "status": ["active"],
            "entities": [{"roles": ["registrar"], "handle": "REG-123", "vcardArray": ["vcard", []]}],
        }
        r = run(capsys, ["x.com"], rdap=lambda u, t: doc)[0]
        assert r["registrar"] == "REG-123"

    def test_non_dict_entity_is_skipped(self, capsys):
        doc = {"events": [], "status": ["active"], "entities": ["not-an-entity"]}
        r = run(capsys, ["x.com"], rdap=lambda u, t: doc)[0]
        assert r["error"] is None
        assert r["registrar"] is None


class TestFetchScheme:
    def test_default_fetch_refuses_non_http_urls(self):
        for url in ("file:///etc/passwd", "ftp://host/x", "gopher://x"):
            with pytest.raises(ValueError):
                agent.default_rdap_fetch(url, 5)


class TestRipnParsing:
    def test_ripn_state_becomes_state_and_status(self, capsys):
        recs = run(capsys, ["libhof.ru"], rdap=lambda u, t: ripn_doc())
        r = recs[0]
        assert r["source"] == "rdap"
        assert r["expires"] is not None
        assert r["state"] == ["registered", "delegated"]
        assert "delegated" in r["status"]

    def test_ripn_registrar_prefers_english_vcard(self, capsys):
        recs = run(capsys, ["libhof.ru"], rdap=lambda u, t: ripn_doc(registrar="Domain Registrar REG.RU"))
        assert recs[0]["registrar"] == "Domain Registrar REG.RU"

    def test_undelegated_ru_state_carried_through(self, capsys):
        recs = run(capsys, ["held.ru"], rdap=lambda u, t: ripn_doc(ripn_state=["registered"]))
        assert recs[0]["state"] == ["registered"]


class TestErrors:
    def test_lookup_failure_sets_error(self, capsys):
        def boom(url, timeout):
            raise RuntimeError("HTTP Error 404: Not Found")

        recs = run(capsys, ["example.com"], rdap=boom)
        r = recs[0]
        assert r["expires"] is None
        assert r["source"] is None
        assert "rdap:" in r["error"]

    def test_http_404_flags_not_found_not_error(self, capsys):
        def gone(url, timeout):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        recs = run(capsys, ["dropped.com"], rdap=gone)
        r = recs[0]
        assert r["not_found"] is True
        assert r["error"] is None
        assert r["source"] is None

    def test_non_404_http_error_still_sets_error(self, capsys):
        def boom(url, timeout):
            raise urllib.error.HTTPError(url, 500, "Server Error", {}, None)

        recs = run(capsys, ["example.com"], rdap=boom)
        r = recs[0]
        assert r["not_found"] is False
        assert "rdap:" in r["error"]

    def test_one_domain_failure_does_not_affect_others(self, capsys):
        def fetch(url, timeout):
            if "bad" in url:
                raise RuntimeError("boom")
            return rdap_doc()

        recs = run(capsys, ["bad.com", "good.com"], rdap=fetch)
        by_name = {r["domain"]: r for r in recs}
        assert by_name["bad.com"]["error"] is not None
        assert by_name["good.com"]["expires"] is not None


class TestCaching:
    @staticmethod
    def _counting_fetch(doc):
        calls = {"n": 0}
        lock = threading.Lock()

        def fetch(url, timeout):
            with lock:  # lookups may run on several threads
                calls["n"] += 1
            return doc

        return fetch, calls

    @staticmethod
    def _forbidden_fetch(url, timeout):
        raise AssertionError("fetch must not be called on a cache hit")

    def test_second_run_within_ttl_hits_cache(self, capsys, tmp_path):
        fetch, calls = self._counting_fetch(rdap_doc())
        run(capsys, ["example.com"], rdap=fetch, cache_ttl=3600, cache_dir=tmp_path)
        recs = run(capsys, ["example.com"], rdap=self._forbidden_fetch, cache_ttl=3600, cache_dir=tmp_path)
        assert calls["n"] == 1
        assert recs[0]["expires"] is not None

    def test_ttl_zero_disables_cache(self, capsys, tmp_path):
        fetch, calls = self._counting_fetch(rdap_doc())
        run(capsys, ["example.com"], rdap=fetch, cache_ttl=0, cache_dir=tmp_path)
        run(capsys, ["example.com"], rdap=fetch, cache_ttl=0, cache_dir=tmp_path)
        assert calls["n"] == 2

    def test_expired_entry_is_refetched(self, capsys, tmp_path):
        fetch, calls = self._counting_fetch(rdap_doc())
        run(capsys, ["example.com"], rdap=fetch, cache_ttl=100, cache_dir=tmp_path)
        cache_file = next(tmp_path.glob("*.json"))
        data = json.loads(cache_file.read_text())
        data["example.com"]["cached_at"] -= 1000  # age it well past the TTL
        cache_file.write_text(json.dumps(data))
        run(capsys, ["example.com"], rdap=fetch, cache_ttl=100, cache_dir=tmp_path)
        assert calls["n"] == 2

    def test_transient_error_is_not_cached(self, capsys, tmp_path):
        def boom(url, timeout):
            raise RuntimeError("boom")

        run(capsys, ["example.com"], rdap=boom, cache_ttl=3600, cache_dir=tmp_path)
        fetch, calls = self._counting_fetch(rdap_doc())
        recs = run(capsys, ["example.com"], rdap=fetch, cache_ttl=3600, cache_dir=tmp_path)
        assert calls["n"] == 1  # retried because the failure was not cached
        assert recs[0]["expires"] is not None

    def test_not_found_is_cached(self, capsys, tmp_path):
        def gone(url, timeout):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        run(capsys, ["dropped.com"], rdap=gone, cache_ttl=3600, cache_dir=tmp_path)
        recs = run(capsys, ["dropped.com"], rdap=self._forbidden_fetch, cache_ttl=3600, cache_dir=tmp_path)
        assert recs[0]["not_found"] is True

    def test_all_host_domains_share_one_file(self, capsys, tmp_path):
        fetch, calls = self._counting_fetch(rdap_doc())
        run(capsys, ["a.com", "b.com", "c.com"], rdap=fetch, cache_ttl=3600, cache_dir=tmp_path)
        assert len(list(tmp_path.glob("*.json"))) == 1  # one file per host, not per domain
        # A second run hits the cache for every domain and fetches nothing.
        run(capsys, ["a.com", "b.com", "c.com"], rdap=self._forbidden_fetch, cache_ttl=3600, cache_dir=tmp_path)
        assert calls["n"] == 3

    def test_scopes_are_isolated(self, capsys, tmp_path):
        fetch, calls = self._counting_fetch(rdap_doc())
        run(capsys, ["example.com"], rdap=fetch, cache_ttl=3600, cache_dir=tmp_path, cache_scope="host-a")
        # A different host (scope) has its own file, so it must fetch its own copy.
        run(capsys, ["example.com"], rdap=fetch, cache_ttl=3600, cache_dir=tmp_path, cache_scope="host-b")
        assert calls["n"] == 2
        assert len(list(tmp_path.glob("*.json"))) == 2

    def test_removed_domain_is_pruned(self, capsys, tmp_path):
        fetch, _ = self._counting_fetch(rdap_doc())
        run(capsys, ["a.com", "b.com"], rdap=fetch, cache_ttl=3600, cache_dir=tmp_path, cache_scope="h")
        run(capsys, ["a.com"], rdap=self._forbidden_fetch, cache_ttl=3600, cache_dir=tmp_path, cache_scope="h")
        cache_file = next(tmp_path.glob("*.json"))
        assert set(json.loads(cache_file.read_text())) == {"a.com"}  # b.com dropped


class TestParallelism:
    def test_lookups_run_concurrently(self, capsys):
        # A barrier of 3 only clears if three lookups are in flight at once; if
        # they ran sequentially the first fetch would block until the barrier
        # times out and query_domain would record an error.
        barrier = threading.Barrier(3, timeout=5)

        def fetch(url, timeout):
            barrier.wait()
            return rdap_doc()

        recs = run(capsys, ["a.com", "b.com", "c.com"], rdap=fetch, max_lookups=3)
        assert len(recs) == 3
        assert all(r["error"] is None for r in recs)

    def test_output_order_matches_input(self, capsys):
        # Even though results complete out of order, the section preserves the
        # order the domains were given in.
        def fetch(url, timeout):
            if "slow" in url:
                time.sleep(0.05)
            return rdap_doc()

        recs = run(capsys, ["slow.com", "fast.com", "also.com"], rdap=fetch, max_lookups=3)
        assert [r["domain"] for r in recs] == ["slow.com", "fast.com", "also.com"]

    def test_max_lookups_one_is_sequential(self, capsys):
        # max-lookups=1 must not deadlock a 3-way barrier: only one fetch runs at
        # a time, so the barrier never fills and each wait times out -> errors.
        barrier = threading.Barrier(3, timeout=1)

        def fetch(url, timeout):
            barrier.wait()
            return rdap_doc()

        recs = run(capsys, ["a.com", "b.com", "c.com"], rdap=fetch, max_lookups=1)
        assert all(r["error"] is not None for r in recs)
