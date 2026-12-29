# Easy Life — copy of the online store for Netlify

`site/` is published by Netlify (easylife.tj). It is a mirror of the claude.ai artifact
https://claude.ai/artifact/HGRQK4JJaCaisdNmRZ25Yi and is refreshed by a scheduled task.

Refresh steps (`tools/sync.py`):
1. Put the artifact's live `index.html`, `products.json`, `cfg.json`, `reviews.json` in a folder SRC.
2. `python3 tools/sync.py need SRC` lists asset ids (`/_blob/<id>`) that are not yet in `site/img/`.
3. Save each listed asset as `BLOBS/<id>` (raw bytes, or the base64 text read_asset returns).
4. `python3 tools/sync.py apply SRC BLOBS` rewrites `/_blob/<id>` → `img/u_<id>.jpg` and updates `site/`.
5. Commit and push; Netlify deploys automatically.
