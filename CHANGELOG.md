# Changelog

## [1.1.0]

- Built-in off-bootstrap RDAP endpoint for `.kz` (KazNIC registry, `rdap.nic.kz`).
- Domains list is now optional: an empty list falls back to the Checkmk host name,
  so one label-scoped rule can monitor many hosts as their own domains.

## [1.0.0]

- Initial release.
- Special agent monitoring DNS domain registration/expiry via RDAP.
- gTLDs and bootstrapped ccTLDs resolved through the IANA bootstrap redirector.
- Built-in off-bootstrap RDAP endpoints: `.ru`/`.su`/`.рф` (RIPN/TCI via cctld.ru,
  with `ripn_state` parsing) and `.io`/`.me` (Identity Digital); further endpoints
  configurable per rule.
- One service per domain; configurable warn/crit days-until-expiry.
- Registry/EPP status classification and `.ru`/`.su`/`.рф` delegation check;
  missing domains (RDAP 404) report CRIT.
- On-disk lookup cache, one document per host, reused for a configurable TTL
  (default one day) to avoid rate-limiting; transient errors are not cached.
- Concurrent RDAP lookups (default 3, configurable) so a few slow registries do
  not exhaust the datasource timeout.
