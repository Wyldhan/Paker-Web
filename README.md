# Paker Web

Web interface for POS tagging with Sorani, Kurmanci, and Zazaki dictionaries.

## Run locally

`ash
pip install -r requirements.txt
py web_app.py
`

Open http://localhost:8000

## Deployment notes

This is a Flask app, so GitHub Pages cannot run it directly. Use a hosting service like Render, Fly.io, or Railway.
You can still keep the source on GitHub and connect it to a host.

## Dictionary Source

KurdishHunspell dictionaries are embedded in this project.
License: third_party/licenses/KurdishHunspell.LICENSE
Source: https://github.com/sinaahmadi/KurdishHunspell
