"""
Shared test configuration and fixtures.

Two things are stubbed so the plugin can be tested without a Checkmk install:

* the special agent module (a file with no ``.py`` extension) is loaded directly;
* ``cmk.agent_based.v2`` is replaced with a small but *behaving* fake so the check
  plugin's states and metrics can actually be asserted.
"""

import importlib.util
import sys
from dataclasses import dataclass, field
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType, SimpleNamespace

REPO_ROOT = Path(__file__).parent.parent
SRC = REPO_ROOT / "domain-registration"

# ---------------------------------------------------------------------------
# Load the special agent (no .py extension)
# ---------------------------------------------------------------------------

_agent_path = str(SRC / "libexec" / "agent_domain_registration")
_loader = SourceFileLoader("agent_domain_registration", _agent_path)
_spec = importlib.util.spec_from_loader("agent_domain_registration", _loader)
agent = importlib.util.module_from_spec(_spec)
_loader.exec_module(agent)
sys.modules["agent_domain_registration"] = agent


# ---------------------------------------------------------------------------
# Behaving fake of cmk.agent_based.v2 (enough to assert states + metrics)
# ---------------------------------------------------------------------------


class _State:
    OK = 0
    WARN = 1
    CRIT = 2
    UNKNOWN = 3


@dataclass
class _Result:
    state: int = _State.OK
    summary: str | None = None
    notice: str | None = None
    details: str | None = None


@dataclass
class _Metric:
    name: str
    value: float
    levels: tuple = field(default=(None, None))
    boundaries: tuple = field(default=(None, None))


@dataclass
class _Service:
    item: str | None = None


def _check_levels(
    value,
    *,
    metric_name=None,
    levels_lower=None,
    levels_upper=None,
    label=None,
    render_func=None,
    boundaries=None,
    notice_only=False,
):
    render_func = render_func or (lambda v: str(v))
    state = _State.OK
    warn = crit = None
    if levels_lower and levels_lower[0] == "fixed":
        warn, crit = levels_lower[1]
        if value < crit:
            state = _State.CRIT
        elif value < warn:
            state = _State.WARN
    if levels_upper and levels_upper[0] == "fixed":
        warn, crit = levels_upper[1]
        if value >= crit:
            state = _State.CRIT
        elif value >= warn:
            state = _State.WARN
    summary = f"{label}: {render_func(value)}" if label else render_func(value)
    yield _Result(state=state, summary=summary)
    if metric_name:
        yield _Metric(name=metric_name, value=value, levels=(warn, crit))


_mock_v2 = ModuleType("cmk.agent_based.v2")
_mock_v2.AgentSection = lambda **kw: SimpleNamespace(**kw)
_mock_v2.CheckPlugin = lambda **kw: SimpleNamespace(**kw)
_mock_v2.Result = _Result
_mock_v2.Metric = _Metric
_mock_v2.Service = _Service
_mock_v2.State = _State
_mock_v2.check_levels = _check_levels
_mock_v2.render = SimpleNamespace(
    date=lambda epoch: "date(%d)" % int(epoch),
    timespan=lambda s: "%ds" % int(s),
)
_mock_v2.StringTable = list
_mock_v2.CheckResult = object
_mock_v2.DiscoveryResult = object

sys.modules.setdefault("cmk", ModuleType("cmk"))
sys.modules.setdefault("cmk.agent_based", ModuleType("cmk.agent_based"))
sys.modules["cmk.agent_based.v2"] = _mock_v2

# ---------------------------------------------------------------------------
# Import the check plugin against the fake
# ---------------------------------------------------------------------------

sys.path.insert(0, str(SRC / "agent_based"))
import domain_registration as check  # noqa: E402,F401  (import after stubbing cmk; re-exported)

# Re-export for tests
State = _State
Result = _Result
Metric = _Metric


# ---------------------------------------------------------------------------
# Fake registry responses
# ---------------------------------------------------------------------------


def rdap_doc(
    expires="2027-01-01T00:00:00Z", created="2010-01-01T00:00:00Z", status=None, registrar="Example Registrar"
):
    doc = {"events": [], "status": status if status is not None else ["active"]}
    if expires:
        doc["events"].append({"eventAction": "expiration", "eventDate": expires})
    if created:
        doc["events"].append({"eventAction": "registration", "eventDate": created})
    if registrar:
        doc["entities"] = [
            {
                "roles": ["registrar"],
                "vcardArray": ["vcard", [["version", {}, "text", "4.0"], ["fn", {}, "text", registrar]]],
            }
        ]
    return doc


def ripn_doc(
    expires="2027-01-01T13:03:56Z", created="2019-07-17T13:03:56Z", ripn_state=None, registrar="Domain Registrar REG.RU"
):
    """A RIPN/TCI RDAP response as served for .ru/.su/.рф via cctld.ru."""
    doc = {
        "objectClassName": "domain",
        "rdapConformance": ["rdap_level_0", "ripn_level_0"],
        "ripn_state": ripn_state if ripn_state is not None else ["registered", "delegated"],
        "events": [],
        "entities": [
            {
                "handle": "REGRU-RU",
                "roles": ["registrar"],
                "vcardArray": [
                    "vcard",
                    [
                        ["version", {}, "text", "4.0"],
                        ["fn", {"language": "ru"}, "text", "ООО «Регистратор доменных имен РЕГ.РУ»"],
                        ["fn", {"language": "en"}, "text", registrar],
                    ],
                ],
            }
        ],
    }
    if expires:
        doc["events"].append({"eventAction": "expiration", "eventDate": expires})
    if created:
        doc["events"].append({"eventAction": "registration", "eventDate": created})
    return doc
