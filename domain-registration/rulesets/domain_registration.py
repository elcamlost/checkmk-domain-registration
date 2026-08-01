#!/usr/bin/env python3
# Copyright (C) 2026 Ilya Rassadin <elcamlost@gmail.com> - License: GNU GPL v2

from cmk.rulesets.v1 import Help, Title
from cmk.rulesets.v1.form_specs import (
    DefaultValue,
    DictElement,
    Dictionary,
    Float,
    Integer,
    LevelDirection,
    List,
    SimpleLevels,
    String,
    migrate_to_float_simple_levels,
    validators,
)
from cmk.rulesets.v1.rule_specs import (
    CheckParameters,
    HostAndItemCondition,
    SpecialAgent,
    Topic,
)


def _formspec_agent() -> Dictionary:
    return Dictionary(
        help_text=Help(
            "Monitor the registration/expiry state of DNS domains. The special "
            "agent runs on the Checkmk server and looks up each domain via RDAP. "
            "gTLDs and bootstrapped ccTLDs are resolved automatically; .ru/.su/.рф "
            "(RIPN via cctld.ru), .io/.me (Identity Digital) and .kz (KazNIC) use "
            "built-in off-bootstrap endpoints. Add or override endpoints for other TLDs below."
        ),
        elements={
            "domains": DictElement(
                parameter_form=List(
                    title=Title("Domains to monitor"),
                    help_text=Help(
                        "One entry per domain, e.g. example.com or пример.рф. "
                        "Leave empty to use the Checkmk host name as the domain — "
                        "this lets one label-scoped rule cover many hosts."
                    ),
                    element_template=String(custom_validate=(validators.LengthInRange(min_value=1),)),
                ),
            ),
            "timeout": DictElement(
                parameter_form=Integer(
                    title=Title("Timeout per lookup"),
                    unit_symbol="seconds",
                    prefill=DefaultValue(30),
                    custom_validate=(validators.NumberInRange(min_value=1),),
                ),
            ),
            "cache_ttl": DictElement(
                parameter_form=Integer(
                    title=Title("Cache lookups for"),
                    help_text=Help(
                        "Registration data changes on a scale of days, and public RDAP "
                        "servers rate-limit sustained polling. Reuse each lookup for this "
                        "long before querying again. Set to 0 to query on every check cycle."
                    ),
                    unit_symbol="seconds",
                    prefill=DefaultValue(86400),
                    custom_validate=(validators.NumberInRange(min_value=0),),
                ),
            ),
            "max_lookups": DictElement(
                parameter_form=Integer(
                    title=Title("Maximum parallel lookups"),
                    help_text=Help(
                        "RDAP lookups are run concurrently so that a few slow registries "
                        "do not blow the datasource timeout. Raise this for hosts with many "
                        "domains; lower it to be gentler on a single registry."
                    ),
                    prefill=DefaultValue(3),
                    custom_validate=(validators.NumberInRange(min_value=1),),
                ),
            ),
            "rdap_endpoints": DictElement(
                parameter_form=List(
                    title=Title("Custom RDAP endpoints"),
                    help_text=Help(
                        "Add or override the RDAP base URL for a TLD that is not in the "
                        "IANA bootstrap (or to pin a specific registry RDAP server). The "
                        "IDNA-encoded domain is appended to the URL. Example TLD "
                        "<tt>ru</tt>, URL <tt>https://cctld.ru/tci-ripn-rdap/domain/</tt>."
                    ),
                    element_template=Dictionary(
                        elements={
                            "tld": DictElement(
                                required=True,
                                parameter_form=String(
                                    title=Title("TLD"),
                                    help_text=Help(
                                        "Without leading dot; use punycode for IDN TLDs, e.g. xn--p1ai for .рф."
                                    ),
                                    custom_validate=(validators.LengthInRange(min_value=1),),
                                ),
                            ),
                            "url": DictElement(
                                required=True,
                                parameter_form=String(
                                    title=Title("RDAP base URL"),
                                    custom_validate=(validators.LengthInRange(min_value=1),),
                                ),
                            ),
                        }
                    ),
                ),
            ),
        },
    )


rule_spec_domain_registration_agent = SpecialAgent(
    name="domain_registration",
    title=Title("Domain registration/expiry"),
    topic=Topic.NETWORKING,
    parameter_form=_formspec_agent,
)


def _formspec_check() -> Dictionary:
    return Dictionary(
        elements={
            "levels_days": DictElement(
                required=True,
                parameter_form=SimpleLevels[float](
                    title=Title("Days until expiration"),
                    help_text=Help("Warn/critical when fewer than this many days remain until expiry."),
                    level_direction=LevelDirection.LOWER,
                    form_spec_template=Float(unit_symbol="days"),
                    migrate=migrate_to_float_simple_levels,
                    prefill_fixed_levels=DefaultValue((30.0, 14.0)),
                ),
            ),
        }
    )


rule_spec_domain_registration_check = CheckParameters(
    name="domain_registration",
    topic=Topic.NETWORKING,
    parameter_form=_formspec_check,
    title=Title("Domain registration/expiry"),
    condition=HostAndItemCondition(item_title=Title("Domain")),
)
