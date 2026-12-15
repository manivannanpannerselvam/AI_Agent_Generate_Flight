# Deploying to AWS Lightsail (one server, free DuckDNS name)

What runs on the server: Caddy (HTTPS) -> web (the site) -> db (PostgreSQL). The daily 8 AM job is started by the server's cron.

## 1. Free name (DuckDNS)
1. Sign in at https://www.duckdns.org and create a subdomain, e.g. `myflightwatch` -> `myflightwatch.duckdns.org`.
2. Leave the IP empty for now. You fill it in at step 3.

## 2. Create the server (AWS console -> Lightsail)
1. Create instance -> Linux/Unix -> **OS Only -> Ubuntu 24.04**.
2. Plan with **at least 1 GB RAM**. Check the monthly price shown before you click Create.
3. Networking tab -> **Create static IP** and attach it (so the IP never changes).
4. Networking tab -> IPv4 Firewall: keep SSH (22) and add **HTTP (80)** and **HTTPS (443)**.

## 3. Point the name at the server
In DuckDNS, put the static IP next to your subdomain and click update.

## 4. Prepare the server (SSH in from the Lightsail console, or with the key you downloaded)
```
sudo timedatectl set-timezone Asia/Singapore
sudo apt update && sudo apt install -y docker.io docker-compose-v2 rsync
sudo usermod -aG docker ubuntu && exit        # log in again so the group applies
```

## 5. Copy the code from your Mac (run on your Mac, in the project folder)
```
rsync -av --exclude .venv --exclude .git --exclude .env --exclude '__pycache__' \
  ./ ubuntu@YOUR_STATIC_IP:~/app/
```
(If you use a key file: add `-e "ssh -i /path/to/key.pem"`.)

## 6. Secrets (on the server)
```
cd ~/app && cp .env.production.example .env.production && nano .env.production
chmod 600 .env.production
```
Fill in every value. Use new random strings for `POSTGRES_PASSWORD` and `SECRET_KEY`
(`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`). Use the same password in `DATABASE_URL`.

## 7. Start
```
docker compose --env-file .env.production up -d --build
docker compose --env-file .env.production logs -f web     # Ctrl+C to leave
```
Open `https://myflightwatch.duckdns.org`. The first HTTPS certificate takes a minute.

## 8. The daily job (server cron)
```
crontab -e
```
add:
```
0 8 * * * cd /home/ubuntu/app && docker compose --env-file .env.production run --rm web python step15_daily_scheduler/run_daily.py >> /home/ubuntu/daily.log 2>&1
```
Test it once now with fake prices (uses no SerpApi search):
```
docker compose --env-file .env.production run --rm web python step15_daily_scheduler/run_daily.py --fake
```

## 9. Switch off the cron job on your Mac (or you search twice a day)
```
crontab -l | grep -v flight-price-watch | crontab -
```
The server has its own empty database. Watches on your Mac are not copied.

## Real or fake prices (`SEARCH_MODE`)
`SEARCH_MODE` in `.env.production` decides which search the site and the daily job use:
`real` uses one SerpApi search per watch, `fake` uses made-up prices and spends nothing.
After you confirm a new watch, the **first search runs immediately** and the alert email follows within
a minute. From the next day on, the 8:00 AM cron job searches once a day.
After changing `.env.production`, restart: `docker compose --env-file .env.production up -d`.

Demo for a video (check every 10 seconds, fake prices, Ctrl+C to stop):
```
docker compose --env-file .env.production run --rm web python step15_daily_scheduler/run_daily.py --fake --every 10
```

## Update after a code change
If the server got the code with `git clone`: push from your Mac, then on the server
```
cd ~/app && git pull && docker compose --env-file .env.production up -d --build
```
(If you copied the code with rsync instead, repeat step 5, then run the `up -d --build` command.)

## Keep in mind
- Never commit `.env.production`. Anyone with it can send email as you and read the database.
- Back up the database now and then: `docker compose --env-file .env.production exec db pg_dump -U flight flight_agent > backup.sql`
- Delete the instance and static IP when you stop using them, or AWS keeps billing.
