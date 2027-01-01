# PeerSend

Send files straight between computers and phones. No account, no cloud storage, no size limit.

- **Nearby:** devices on the same network find each other.
- **Far away:** enter the six-digit code shown on the other device.
- **Private:** everything is end-to-end encrypted. Both screens show the same four-digit number, and nothing is saved until the receiver accepts.

[Homepage](https://www.peersend.kro.kr) · [Open or download](https://send.peersend.kro.kr) · [Android](https://play.google.com/store/apps/details?id=com.rhkr8521.p2ptransfer)

| Folder | What it is |
|---|---|
| `engine/`, `run_desktop_web.py` | Program for Windows, macOS and Linux |
| `web/` | Its screen. The program serves it on `127.0.0.1`; the website only opens or downloads the program |
| `Android/`, `iOS/` | Mobile apps |
| `tunnel/` | `peersend-tunnel`, the server that connects devices on different networks |
| `homepage/` | Homepage |
| `docs/protocol.md` | How the devices talk to each other |

## Linux

Ubuntu 22.04 or newer and Debian 12 or newer, 64-bit x86 or ARM:

```bash
sudo bash -c "$(wget -qO- https://rhkr8521.github.io/PeerSend/install.sh)"
```

Later versions arrive with `sudo apt update && sudo apt install peersend`. If ufw is on, `sudo ufw allow PeerSend` lets nearby devices send to the computer.

## Your own tunnel server

PeerSend works with the public server out of the box. To run your own, you need a server with Debian 11 or Ubuntu 20.04 or newer, a domain whose DNS points to it, and TCP 443 open.

```bash
sudo bash -c "$(curl -fsSL https://rhkr8521.github.io/PeerSend/tunnel.sh)"
```

The setup asks for the domain and whether an access key is needed. The HTTPS certificate is issued and renewed automatically. The server passes encrypted bytes along and cannot read or store the files.

```bash
sudo peersend-tunnel status             # what it is doing
sudo peersend-tunnel key                # access key
sudo dpkg-reconfigure peersend-tunnel   # change the settings
```

## Development

```bash
pip install -r tests/requirements.txt
(cd tunnel && go build -o ../dist/peersend-tunnel . && go test ./...)
PEERSEND_TUNNEL_BIN=$PWD/dist/peersend-tunnel python -m pytest -n 4
```

To run the program from source, build the screen first:

```bash
(cd web && npm ci && npm run build)
python run_desktop_web.py
```

`packaging/windows`, `packaging/macos` and `packaging/linux` build the installable programs. Every pull request builds them and starts them once with `tests/smoke_program.py`.

Pushing a tag such as `tunnel-v2.0.0` (tunnel server) or `linux-v2.0.0` (PeerSend for Linux, same version as `engine/version.py`) runs every test, publishes the package to the APT repository on GitHub Pages and installs it from there once to check. It needs the repository secret `APT_GPG_PRIVATE_KEY`.

## License

Each open-source dependency keeps its own license: [list](https://www.peersend.kro.kr/open-source-licenses)
