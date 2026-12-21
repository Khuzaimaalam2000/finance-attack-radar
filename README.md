# Finance Attack Radar

A live attack dashboard built on [Cloudflare Radar](https://radar.cloudflare.com)'s free API, focused on one question a bank's security team cares about: **how much of the internet's web-attack traffic is aimed at the financial sector, and is that changing?**

**Live dashboard:** [khuzaimaalam2000.github.io/finance-attack-radar](https://khuzaimaalam2000.github.io/finance-attack-radar/) · **Stack:** Python (standard library), SQLite, D3.js, GitHub Actions, GitHub Pages

## What it shows

- **Attack map:** countries shaded by their share of attacks in the last 24 hours, switchable between web-application attacks (layer 7) and network DDoS (layer 3/4), and between where attacks land and where they appear to come from.
- **Attack activity:** hourly web and DDoS activity over 7 days, with **spikes detected automatically** and marked.
- **Financial sector spotlight:** the share of mitigated web attacks aimed at banking, financial services and insurance, its rank among industries, and its daily trend.
- **Attack mix:** how web attacks were stopped (WAF, DDoS protection, bot management…) and which DDoS vectors were used.
- **Biggest movers:** countries whose share of targeted attacks changed most over the past week.
- **Spike log:** every spike ever detected, kept after it drops out of Radar's 7-day window.

## Why it's more than a copy of Radar

Radar shows rolling windows. This project **stores its own history** (SQLite, committed by GitHub Actions on every run), so it can show things Radar doesn't: a financial-sector trend that keeps growing past 7 days, a permanent spike log, and week-over-week country movers.

## How it works

```mermaid
flowchart LR
    R[Cloudflare Radar API] -->|11 endpoints, every 6 hours| C[collect.py<br/>parse + validate]
    C --> A[analysis.py<br/>spike detection, 24h change,<br/>finance share]
    A --> S[(SQLite history)]
    S --> B[build.py<br/>docs/data.json]
    B --> D[Static dashboard<br/>D3 map + charts]
    G[GitHub Actions schedule] -.-> R
```

- **Security by design:** the API token lives only in a GitHub Actions secret. The data is fetched server-side and published as a static `data.json`, so the token never reaches the browser.
- **Resilient:** each endpoint is fetched separately. If one fails, the rest of the snapshot is still saved and the dashboard shows a warning.
- **Honest numbers:** Radar publishes relative data, not raw attack counts. Activity is normalized within each window and breakdowns are percentage shares, so the dashboard labels them that way and only compares like with like.

### Spike detection

For each hourly series, the baseline is the median of the earlier part of the 7-day window and the spread is the median absolute deviation (MAD), which a few extreme hours can't distort. A recent hour counts as a spike if it is at least **2× the baseline** and more than **6 MADs** above it. A normal daily rhythm never triggers it; a sudden burst does.

## Run it

1. Create a free Cloudflare account and an API token: **My Profile → API Tokens → Create Custom Token**, permission **Account → Radar → Read**.
2. Set up:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # paste your token after CLOUDFLARE_API_TOKEN=
python -m pytest -q tests     # offline tests, no token needed

python -m radar probe         # check every endpoint once and save raw samples
python -m radar collect       # take a snapshot, store history, build docs/data.json
python3 -m http.server -d docs 8000   # then open http://localhost:8000
```

(The dashboard loads `data.json` with `fetch`, so open it through a local server rather than double-clicking the file.)

### Run it every 6 hours for free

The workflow in `.github/workflows/refresh.yml` collects a snapshot every 6 hours and commits the history and dashboard data. Add your token as the repository secret `CLOUDFLARE_API_TOKEN`, enable GitHub Pages from the `/docs` folder, and run the workflow once from the Actions tab.

## Data and license

Data from Cloudflare Radar, licensed CC BY-NC 4.0. Shares are of attacks Cloudflare observed and mitigated across its network, which is large but not the whole internet. Attack "origin" reflects where traffic appears to come from (often botnets or cloud hosting), not the attacker's location.
