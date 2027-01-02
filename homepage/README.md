# PeerSend homepage

Plain HTML, CSS and a little JavaScript with no dependencies. `build.mjs` writes each page in Korean and English to `dist/`, and nginx picks the language.

- `text.mjs`: text, download links, notices, licences
- `legal.mjs`: privacy policy and terms
- `status/`: checks the public tunnel every minute for `/status`
- `src/`: style, script, icon, and `version.json`, which installed programs read to learn about a new version

```bash
docker build -t homepage . && docker run --rm -p 127.0.0.1:3000:3000 homepage
```

## Server status

`status/check.mjs` runs next to nginx in the same container. Every minute it opens `/healthz` and sends 1 KiB through the tunnel and back, as two devices would. A failure counts only when a second try fails too and other sites can be reached. The history of 90 days is kept in the `/data` volume, and the page reads `/status.json`.

Set `TUNNEL` to check another server. `PEERSEND_TUNNEL_BIN=… python tests/status.py` tests outages and recovery.

`python tests/homepage.py http://127.0.0.1:3000`, run from the repository root, checks the languages, links and headers.
