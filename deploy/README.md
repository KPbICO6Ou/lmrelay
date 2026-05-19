# Deploying freellama

## systemd

Two unit files live in `deploy/systemd/`:

- `freellama.service` — the gateway (port 11434)
- `freellama-watcher.service` — head-of-chain probe daemon

### One-time setup

```sh
# 1. Service account.
sudo useradd --system --home /var/lib/freellama --shell /usr/sbin/nologin freellama
sudo install -d -o freellama -g freellama -m 0750 /var/lib/freellama

# 2. Install freellama itself (pipx makes the binary system-wide):
sudo pipx install --global freellama
# or: sudo pip install freellama

# 3. Drop your config in place.
sudo cp freellama.toml.example /var/lib/freellama/freellama.toml
sudo $EDITOR /var/lib/freellama/freellama.toml
sudo chown freellama:freellama /var/lib/freellama/freellama.toml
sudo chmod 0640 /var/lib/freellama/freellama.toml

# 4. Optional env-file override (kept out of the toml — useful for secrets).
sudo install -d -m 0750 -o root -g freellama /etc/freellama
echo 'FREELLAMA_TOKEN=...' | sudo tee /etc/freellama/freellama.env
sudo chmod 0640 /etc/freellama/freellama.env

# 5. Install + enable units.
sudo cp deploy/systemd/freellama.service /etc/systemd/system/
sudo cp deploy/systemd/freellama-watcher.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now freellama.service freellama-watcher.service
```

### Daily commands

```sh
systemctl status freellama
journalctl -u freellama -f          # tail logs

# Edit /var/lib/freellama/freellama.toml, then:
sudo systemctl reload freellama     # -> ExecReload= -> freellama reload -> POST /admin/reload

# Full restart (only needed for host/port changes):
sudo systemctl restart freellama
```

## Docker compose

See `docker-compose.yml` at the repo root. It runs two services:

- `frl_app` on `:11434`
- `frl_watcher` (depends on frl_app)

Put your `freellama.toml` in `./.freellama/freellama.toml` (mounted at
`/root/.freellama` inside the container). After editing the file:

```sh
docker compose exec frl_app freellama reload
```
