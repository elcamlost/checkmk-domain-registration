#!/usr/bin/env python3
# Copyright (C) 2026 Ilya Rassadin <elcamlost@gmail.com> - License: GNU GPL v2

from cmk.graphing.v1 import Title, graphs, metrics, perfometers

UNIT_DAYS = metrics.Unit(metrics.DecimalNotation("days"))

metric_domain_expiry_days = metrics.Metric(
    name="domain_expiry_days",
    title=Title("Days until domain expiration"),
    unit=UNIT_DAYS,
    color=metrics.Color.GREEN,
)

graph_domain_expiry_days = graphs.Graph(
    name="domain_expiry_days",
    title=Title("Days until domain expiration"),
    compound_lines=["domain_expiry_days"],
)

perfometer_domain_expiry_days = perfometers.Perfometer(
    name="domain_expiry_days",
    focus_range=perfometers.FocusRange(
        perfometers.Closed(0),
        perfometers.Open(365),
    ),
    segments=["domain_expiry_days"],
)
