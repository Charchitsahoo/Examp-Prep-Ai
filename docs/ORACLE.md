# Free deployment: Oracle Cloud, Neon and Vercel

```
browser -> Vercel (web app, proxies /api) -> Caddy (HTTPS) -> FastAPI + worker -> Qdrant
                                                                  |-> Neon, Gemini
```

## Read this first: limits of the free setup

- **Oracle may reclaim an idle VM.** It counts as idle if over 7 days CPU (95th percentile),
  network and memory are all under 20%. A lightly used study app can meet that on a 12 GB
  machine. Keep backups off the server.
- A free Ampere VM can be unavailable ("out of host capacity"); retry later or in another
  availability domain.
- Stay within 2 OCPUs, 12 GB RAM and 200 GB of storage, and check that every resource you
  create is marked *Always Free eligible*.
- Neon Free: 1 GB of storage and a monthly compute allowance.
- Gemini's free tier has daily and per-minute limits; extraction, chat and marking fail until
  they reset. Check Google's terms on how free-tier data may be used.
- Vercel cuts off proxied requests after 120 seconds. Its upload size limit for proxied
  requests is not documented: test with your largest PDF.
- HTTPS needs a host name. A free one (for example DuckDNS) is one more third-party service.

## 1. Create the VM

In the Oracle console: Compute, create instance, image **Ubuntu 24.04**, shape
**VM.Standard.A1.Flex** (2 OCPUs, 12 GB), boot volume 50-100 GB, add your SSH key.
Under the subnet's security list add ingress rules for TCP **80** and **443** from `0.0.0.0/0`.

Point your host name at the VM's public IP address.

## 2. Prepare Ubuntu

```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 git
sudo usermod -aG docker $USER && newgrp docker

# Oracle's Ubuntu images also filter ports on the machine itself.
sudo iptables -I INPUT 6 -p tcp -m multiport --dports 80,443 -j ACCEPT
sudo netfilter-persistent save

sudo mkdir -p /opt/examprep/data/{uploads,qdrant,models,caddy} /opt/examprep/backups
sudo chown -R 1000:1000 /opt/examprep/data/uploads /opt/examprep/data/models

git clone https://github.com/Charchitsahoo/Examp-Prep-Ai.git ~/examprep && cd ~/examprep
cp .env.example .env && chmod 600 .env
openssl rand -hex 32        # use as SECRET_KEY
nano .env
```

Fill in `SECRET_KEY`, `DATABASE_URL`, `SITE_ADDRESS`, `ALLOWED_ORIGINS` and `GEMINI_API_KEY`.
`POSTGRES_PASSWORD` is only for the other compose file.

**Neon:** copy the *direct* connection string (host without `-pooler`), including
`?sslmode=require`. The first start runs the database migrations on it. If that database already
holds data you care about, back it up or create a fresh Neon database first.

## 3. Start

```bash
docker compose -f docker-compose.oracle.yml up -d --build
docker compose -f docker-compose.oracle.yml ps
curl https://YOUR-HOST/health
```

## 4. Vercel

Import the repository, set **Root Directory** to `frontend`, add the environment variable
`API_URL=https://YOUR-HOST`, and deploy. Put the resulting address in `ALLOWED_ORIGINS`, then
run the `up -d` command again. No secrets go into Vercel.

Register your account, then set `REGISTRATION_OPEN=false` and run `up -d` once more.

## Updating

```bash
cd ~/examprep && git pull && docker compose -f docker-compose.oracle.yml up -d --build
```

## Backup and restore

```bash
sudo ./deploy/oracle/backup.sh
scp -r ubuntu@YOUR-HOST:/opt/examprep/backups ./examprep-backups   # run on your own computer
```

The script stops the app briefly and saves uploads, the search index and a database dump.
For a nightly backup: `sudo crontab -e`, then
`0 3 * * * /home/ubuntu/examprep/deploy/oracle/backup.sh`. Delete old folders now and then.

Restore files and search index (the current ones are set aside, not deleted):

```bash
sudo ./deploy/oracle/restore.sh /opt/examprep/backups/FOLDER
```

The database is restored separately because it overwrites data. Restore into a **new, empty**
Neon database, point `DATABASE_URL` at it, and only then:

```bash
docker run --rm -i postgres:18 pg_restore --no-owner -d "NEW-CONNECTION-STRING" < database.dump
```

## Health and troubleshooting

```bash
c="docker compose -f docker-compose.oracle.yml"
$c ps                      # backend and qdrant should be "healthy"
$c logs --tail 100 backend
$c logs --tail 50 caddy    # certificate problems
docker stats --no-stream   # memory
df -h /opt/examprep        # disk
```

| Symptom | Check |
|---|---|
| Site unreachable | Both firewalls (step 1 and `iptables`), DNS points at the VM |
| No certificate | `SITE_ADDRESS` is a host name, port 80 open, Caddy logs |
| Backend restarting | `DATABASE_URL`, `SECRET_KEY` in the backend logs |
| "Origin not allowed" | `ALLOWED_ORIGINS` matches the address in the browser exactly |
| Upload fails only through Vercel | Vercel's request limit; try a smaller file to confirm |
| Document stuck or failed | Backend logs; use *Reprocess* in the Library |
| Search finds nothing after a restore | *Reprocess* the documents to rebuild the index |

## ARM64 compatibility

Every commit is built and run on an ARM64 machine by the `oracle-arm64` CI job: a scanned PDF
is read and searched, the containers are recreated, and a backup is restored.

| Component | ARM64 |
|---|---|
| `python:3.14-slim`, `caddy:2`, `qdrant/qdrant:v1.20.1` | Multi-architecture images |
| PyMuPDF, ONNX Runtime, RapidOCR/OpenCV, psycopg, FastEmbed | Install from pip; OCR needs `libgl1`, `libglib2.0-0`, `libgomp1` (already in the Dockerfile) |

No architecture-specific code changes were needed.
