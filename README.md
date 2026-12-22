# Mektron

Home Assistant add-on for IMDb-driven movie, show, anime and audiobook requests,
backed by The Pirate Bay, downloaded through a VPN or Tor, with automatic holds
on unreleased titles, Plex and Audiobookshelf sync, genre filters and per-type
discovery sliders.

## Install

1. Settings → Add-ons → Add-on Store → ⋮ → Repositories
2. Add `https://github.com/Mack437/mektron`
3. Install **Mektron**, fill the Configuration tab, start

Requires qBittorrent reachable from the add-on. For VPN routing run qBittorrent
and this add-on in the same gluetun network namespace; for Tor set
`vpn_mode: tor`.

## Endpoints

`/api/search` `/api/meta/{id}` `/api/releases/{id}` `/api/request` `/api/requests`
`/api/discover` `/api/log` `/api/stats` `/api/webhooks/plex`

## Test

```bash
python3 -m venv .venv && .venv/bin/pip install -r mektron/app/requirements.txt pytest
.venv/bin/pytest -q tests
```

MIT.
