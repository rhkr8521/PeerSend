# PeerSend homepage

Plain HTML, CSS and a little JavaScript with no dependencies. `build.mjs` writes each page in Korean and English to `dist/`, and nginx picks the language.

- `text.mjs`: text, download links, notices, licences
- `legal.mjs`: privacy policy and terms
- `src/`: style, script, icon, and `version.json`, which installed programs read to learn about a new version

```bash
docker build -t homepage . && docker run --rm -p 127.0.0.1:3000:3000 homepage
```

`python tests/homepage.py http://127.0.0.1:3000`, run from the repository root, checks the languages, links and headers.
