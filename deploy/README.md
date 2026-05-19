# Deploying lmrelay

## systemd

Two unit files live in `deploy/systemd/`:

- `lmrelay.service` — the gateway (port 11434)
- `lmrelay-watcher.service` — head-of-chain probe daemon

### One-time setup

```sh
# 1. Service account.
sudo useradd --system --home /var/lib/lmrelay --shell /usr/sbin/nologin lmrelay
sudo install -d -o lmrelay -g lmrelay -m 0750 /var/lib/lmrelay

# 2. Install lmrelay itself (pipx makes the binary system-wide):
sudo pipx install --global lmrelay
# or: sudo pip install lmrelay

# 3. Drop your config in place.
sudo cp lmrelay.toml.example /var/lib/lmrelay/lmrelay.toml
sudo $EDITOR /var/lib/lmrelay/lmrelay.toml
sudo chown lmrelay:lmrelay /var/lib/lmrelay/lmrelay.toml
sudo chmod 0640 /var/lib/lmrelay/lmrelay.toml

# 4. Optional env-file override (kept out of the toml — useful for secrets).
sudo install -d -m 0750 -o root -g lmrelay /etc/lmrelay
echo 'LMRELAY_TOKEN=...' | sudo tee /etc/lmrelay/lmrelay.env
sudo chmod 0640 /etc/lmrelay/lmrelay.env

# 5. Install + enable units.
sudo cp deploy/systemd/lmrelay.service /etc/systemd/system/
sudo cp deploy/systemd/lmrelay-watcher.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lmrelay.service lmrelay-watcher.service
```

### Daily commands

```sh
systemctl status lmrelay
journalctl -u lmrelay -f          # tail logs

# Edit /var/lib/lmrelay/lmrelay.toml, then:
sudo systemctl reload lmrelay     # -> ExecReload= -> lmrelay reload -> POST /admin/reload

# Full restart (only needed for host/port changes):
sudo systemctl restart lmrelay
```

## Docker compose

See `docker-compose.yml` at the repo root. It runs two services:

- `frl_app` on `:11434`
- `frl_watcher` (depends on frl_app)

Put your `lmrelay.toml` in `./.lmrelay/lmrelay.toml` (mounted at
`/root/.lmrelay` inside the container). After editing the file:

```sh
docker compose exec frl_app lmrelay reload
```
