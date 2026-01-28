# Paker Web

Web interface for POS tagging with Sorani, Kurmanci, and Zazaki dictionaries.

## Run locally

```bash
pip install -r requirements.txt
py web_app.py
```

Open http://localhost:8000

## Render deployment

This repo includes `render.yaml` for one-click setup.

1. Go to https://render.com and create an account
2. New → **Blueprint**
3. Select the GitHub repo: `Wyldhan/Paker-Web`
4. Render will read `render.yaml` and deploy
5. Open the URL Render provides

Notes:
- Render installs `hunspell` during build (see `render.yaml`)
- If deployment fails, check Render logs for missing system packages

## Deployment notes

This is a Flask app, so GitHub Pages cannot run it directly. Use a hosting service like Render, Fly.io, or Railway.
You can keep the source on GitHub and connect it to a host.

## Dictionary Source

KurdishHunspell dictionaries are embedded in this project.
License: third_party/licenses/KurdishHunspell.LICENSE
Source: https://github.com/sinaahmadi/KurdishHunspell
