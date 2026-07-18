#!/usr/bin/env python3
# -*- encoding: utf-8; py-indent-offset: 4 -*-
# Copyright (C) 2026 Ilya Rassadin <elcamlost@gmail.com> - License: GNU GPL v2

# <<<domain_registration:sep(0)>>>
# {"domain": "example.ru", "source": "whois", "expires": 1767200400, ...}

import json
import time
from typing import Any, Mapping

from cmk.agent_based.v2 import (
    AgentSection,
    CheckPlugin,
    CheckResult,
    DiscoveryResult,
    Result,
    Service,
    State,
    StringTable,
    check_levels,
    render,
)

Section = Mapping[str, Mapping[str, Any]]

# Normalised (lower-case, no spaces) EPP/registry status tokens that indicate the
# domain is in trouble. WHOIS/RDAP report these with varying spacing/casing.
_CRIT_STATUS = {"pendingdelete", "redemptionperiod", "clienthold", "serverhold"}
_WARN_STATUS = {"inactive", "autorenewperiod", "pendingrenew", "pendingtransfer"}


def parse_domain_registration(string_table: StringTable) -> Section:
    data: dict[str, Mapping[str, Any]] = {}
    for line in string_table:
        if not line:
            continue
        try:
            record = json.loads(line[0])
        except (ValueError, IndexError):
            continue
        # A line can be valid JSON yet not an object (null, 123, ["x"]); skip it
        # rather than let record.get() raise and abort the whole section.
        if not isinstance(record, dict):
            continue
        domain = record.get("domain")
        if domain:
            data[domain] = record
    return data


agent_section_domain_registration = AgentSection(
    name="domain_registration",
    parse_function=parse_domain_registration,
)


def discover_domain_registration(section: Section) -> DiscoveryResult:
    for domain in section:
        yield Service(item=domain)


def _normalise(status: str) -> str:
    return status.lower().replace(" ", "").replace("_", "")


def _check_status(record: Mapping[str, Any]) -> CheckResult:
    tokens = {_normalise(s) for s in record.get("status", [])}

    crit = sorted(t for t in tokens if t in _CRIT_STATUS)
    if crit:
        yield Result(state=State.CRIT, summary="Registry status: %s" % ", ".join(crit))
    warn = sorted(t for t in tokens if t in _WARN_STATUS)
    if warn:
        yield Result(state=State.WARN, summary="Registry status: %s" % ", ".join(warn))

    # For .ru/.su the registry reports DELEGATED when the domain is actually
    # serving in DNS. Its absence means the domain is registered but not delegated.
    state = record.get("state")
    if state is not None and "DELEGATED" not in {str(s).upper() for s in state}:
        yield Result(state=State.WARN, summary="Domain is not delegated")


def check_domain_registration(
    item: str,
    params: Mapping[str, Any],
    section: Section,
) -> CheckResult:
    record = section.get(item)
    if record is None:
        return

    if record.get("not_found"):
        yield Result(state=State.CRIT, summary="Domain not registered (RDAP returned 404)")
        return

    error = record.get("error")
    if error:
        yield Result(state=State.UNKNOWN, summary="Lookup failed: %s" % error)
        return

    expires = record.get("expires")
    if expires is not None:
        days_left = (expires - time.time()) / 86400.0
        yield from check_levels(
            value=days_left,
            metric_name="domain_expiry_days",
            levels_lower=params["levels_days"],
            label="Expires in",
            render_func=lambda d: "%.0f days" % d,
        )
        yield Result(state=State.OK, notice="Expiry date: %s" % render.date(expires))
    else:
        yield Result(state=State.WARN, summary="No expiration date found")

    yield from _check_status(record)

    registrar = record.get("registrar")
    if registrar:
        yield Result(state=State.OK, notice="Registrar: %s" % registrar)


check_plugin_domain_registration = CheckPlugin(
    name="domain_registration",
    service_name="Domain %s",
    sections=["domain_registration"],
    discovery_function=discover_domain_registration,
    check_function=check_domain_registration,
    check_ruleset_name="domain_registration",
    check_default_parameters={"levels_days": ("fixed", (30.0, 14.0))},
)
