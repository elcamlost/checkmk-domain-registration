#!/usr/bin/env python3
# Copyright (C) 2026 Ilya Rassadin <elcamlost@gmail.com> - License: GNU GPL v2

from collections.abc import Iterable, Mapping
from typing import Any

from cmk.server_side_calls.v1 import (
    HostConfig,
    SpecialAgentCommand,
    SpecialAgentConfig,
    noop_parser,
)


def _commands(
    params: Mapping[str, Any],
    host_config: HostConfig,
) -> Iterable[SpecialAgentCommand]:
    args: list[str] = []

    # Fall back to the Checkmk host name when no domains are listed, so a single
    # label-scoped rule can monitor "this host is its own domain" for many hosts.
    domains = params.get("domains") or [host_config.name]
    for domain in domains:
        args += ["--domain", domain]
    args += ["--timeout", str(params.get("timeout", 30))]
    args += ["--cache-ttl", str(params.get("cache_ttl", 86400))]
    args += ["--max-lookups", str(params.get("max_lookups", 3))]
    # Scope the cache file to this host so concurrent hosts never share a file.
    args += ["--cache-scope", host_config.name]
    for endpoint in params.get("rdap_endpoints", []):
        args += ["--rdap-endpoint", "%s=%s" % (endpoint["tld"], endpoint["url"])]
    yield SpecialAgentCommand(command_arguments=args)


special_agent_domain_registration = SpecialAgentConfig(
    name="domain_registration",
    parameter_parser=noop_parser,
    commands_function=_commands,
)
