# Development

## Running tests

```
make unit_test
```

Runs the unit test suite via `.venv/bin/pytest`. Use this to verify changes locally.

`make test` builds the MKP and installs it into a real Checkmk container (Docker).

## Layout

This is a **special agent** plugin (runs on the Checkmk server, no host agent):

- `domain-registration/libexec/agent_domain_registration` — the special agent executable.
- `domain-registration/server_side_calls/` — turns rule params into the agent command line.
- `domain-registration/agent_based/` — section parser + check plugin.
- `domain-registration/rulesets/` — WATO forms (special agent + check parameters).
- `domain-registration/graphing/`, `domain-registration/checkman/` — metrics and manpage.

`package.py` packs `domain-registration/*` into `cmk_addons_plugins/domain_registration/` inside
the MKP. Bump `PLUGIN_VERSION` there and add a `CHANGELOG.md` entry per release.
