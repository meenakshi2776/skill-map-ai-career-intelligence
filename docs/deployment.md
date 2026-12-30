# Deployment

- Main: https://skill-map-ai-career-intelligence.streamlit.app/ (Streamlit Community Cloud)
- Backup: https://skillmap-ai-czu4.onrender.com (Render, free plan)

Both redeploy on each push to `main`.

## Render

`render.yaml` holds the configuration: Python web service, free plan, Singapore region, health check at `/_stcore/health`.

1. In Render choose **New > Web Service** (or **Blueprint** to use `render.yaml`) and select this repository.
2. Build command: `pip install --no-cache-dir -r requirements.txt`
3. Start command: `streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true`
4. Environment variables: `SKILLMAP_NLP_ENGINE=lookup` and `MALLOC_ARENA_MAX=2`, which keep memory below the 512 MB of the free plan.

`.python-version` selects Python 3.13. No secrets are needed. Each push to `main` redeploys the app.

The free plan stops the service after a period without visitors. The next visit then takes about a minute to load.

## Streamlit Community Cloud

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub and choose **Create app**.
2. Select this repository, branch `main` and file `app.py`. Choose Python 3.13 under advanced settings.

## After deploying

Run the **Live check** workflow under the repository's Actions tab, or run it locally:

```bash
pip install playwright pymupdf && playwright install chromium
python scripts/check_live.py https://skillmap-ai-czu4.onrender.com
```

It opens the public site in Chromium and checks the homepage, a PDF resume upload, the dashboard, skill gap, job description, roadmap, demand, comparison, salaries and a CSV upload.
Streamlit Community Cloud shows apps inside a frame, so check `https://skill-map-ai-career-intelligence.streamlit.app/~/+/`, which opens the app directly.

All ten checks passed on both sites on 30 December 2026. Wait until a deployment has finished before checking, because a new version ends open sessions.
