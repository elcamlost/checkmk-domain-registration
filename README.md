# Checkmk domain registration/expiry plugin

A Checkmk **special agent** that monitors DNS domain registration health — whether
the registration is paid up (not yet due for renewal), whether the domain is
delegated, and its registry/EPP status.

It runs on the Checkmk server (no host agent needed), is configured entirely from
the WATO UI, and creates **one service per domain**.

## How it works

Every domain is looked up via **RDAP** (the structured JSON successor to WHOIS):

- **gTLDs and bootstrapped ccTLDs** (`.com`, `.net`, `.org`, `.app`, `.uk`, `.fr`,
  `.nl`, …) are resolved automatically through the IANA bootstrap redirector.
- **Off-bootstrap TLDs** that still run RDAP use built-in endpoints:
  - `.ru` / `.su` / `.рф` → the RIPN/TCI registry RDAP, reached through the
    Coordination Center proxy (`cctld.ru`). This exposes the `ripn_state`
    delegation field.
  - `.io` / `.me` → Identity Digital's RDAP.
- Any other TLD can be added, or a specific registry RDAP server pinned, via the
  **Custom RDAP endpoints** option in the rule.

Service states:

- **WARN/CRIT** when days-until-expiry drop below the configured lower levels
  (default `30`/`14`), **CRIT** once expired.
- **CRIT** on registry statuses `clientHold`, `serverHold`, `redemptionPeriod`,
  `pendingDelete`; **WARN** on `inactive`, `pendingTransfer`, etc.
- **WARN** for `.ru`/`.su`/`.рф` domains that are registered but not `delegated`.
- **UNKNOWN** when the RDAP lookup fails.

## Configuration

1. `Setup → Agents → Other integrations → Domain registration/expiry` — add the
   special agent rule with your list of domains, timeout, and any custom RDAP
   endpoints.
2. `Setup → Service monitoring rules → Domain registration/expiry` — optionally
   override the warn/crit days-until-expiry levels.

Set the check interval (e.g. hourly) via the normal *Normal check interval*
service rule so registries aren't queried too often.

## Building the MKP

```bash
python3 package.py
```

This produces `domain_registration.mkp` in the repository root.

## Development

```bash
make unit_test        # pytest unit + integration suite
make test             # install the built MKP into a real Checkmk container
```
