# Deploying to Azure App Service (Linux, built-in Python, F1 Free)

The live demo was deployed with the Azure portal: Web App (Python 3.13, Linux, Free F1,
West US 3), the app settings and startup command below, and **Deployment Center → GitHub**.
Deployment Center added `.github/workflows/main_returns-review-ja.yml`, so every push to `main`
redeploys through GitHub Actions.

If the first workflow run fails at **Login to Azure** with "No subscriptions found", the new
deployment identity's permissions have not taken effect yet. Wait a few minutes and re-run the
failed job (GitHub → Actions → the run → **Re-run failed jobs**).

The CLI commands below are an alternative to the portal. Replace `<rg>`, `<app-name>` and
`<region>` with your own values.

## What runs where

- **App:** the repo's code, built by App Service (Oryx) from `requirements.txt`.
- **Database:** SQLite file at `/home/data/returns_review.sqlite`. `/home` is App Service's
  persistent storage, so the file survives restarts and redeployments. The app creates
  `/home/data` and seeds the database **only if the file does not exist**. It never resets it.
- **Demo data:** the committed `data/fixture/demo_fixture.json`. The raw `archive/` is not needed
  (and is not in git).
- **Not used:** Azure SQL, Azure Files mounts, Key Vault, or any other paid resource.

## F1 (Free) tier limits

Check the current numbers on the App Service pricing page before relying on them. At the time of
writing, F1 has:

- shared compute, about **60 CPU minutes per day**. When the quota runs out, the app stops until
  the daily reset.
- **1 GB** memory and **1 GB** storage
- **No Always On**, so the app unloads after idle time and the first request afterwards is slow
  (cold start)
- **1 instance only**: no scale-out, no deployment slots, no custom-domain TLS
- a small daily outbound-data quota

This MVP fits those limits. Use **one instance and one worker**: SQLite on `/home` (network
storage) is not safe with several writers.

## Cost

- F1 hosting is free.
- **Anthropic API usage is billed separately by Anthropic**, not by Azure. Each AI draft is one
  small Haiku request. Leave `ANTHROPIC_API_KEY` unset to run with zero API cost; replies then use
  the labeled template fallback.

## 1. Create the app (one time)

**Portal:** Create → Web App → Publish: *Code*, Runtime: *Python 3.12*, OS: *Linux*,
Pricing plan: *Free F1*.

**CLI** equivalent (creates a resource group, an F1 plan and the web app):

```bash
az login
az group create -n <rg> -l <region>
az appservice plan create -g <rg> -n <app-name>-plan --is-linux --sku F1
az webapp create -g <rg> -p <app-name>-plan -n <app-name> --runtime "PYTHON:3.12"
```

## 2. App settings (environment variables)

Set the non-secret settings:

```bash
az webapp config appsettings set -g <rg> -n <app-name> --settings \
  ANTHROPIC_MODEL=claude-haiku-5-5 \
  SQLITE_DB_PATH=/home/data/returns_review.sqlite \
  SCM_DO_BUILD_DURING_DEPLOYMENT=true \
  WEBSITES_ENABLE_APP_SERVICE_STORAGE=true
```

Set the API key without leaving it in your shell history:

```bash
read -rs ANTHROPIC_API_KEY && \
az webapp config appsettings set -g <rg> -n <app-name> \
  --settings ANTHROPIC_API_KEY="$ANTHROPIC_API_KEY" --output none; unset ANTHROPIC_API_KEY
```

Or use Portal → your app → **Settings → Environment variables → App settings**, add
`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` and `SQLITE_DB_PATH`, then **Apply**. App settings are
injected as environment variables. The key stays server-side and is never in the repo or the
browser.

## 3. Startup command (required)

```
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

```bash
az webapp config set -g <rg> -n <app-name> \
  --startup-file "python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"
```

(Portal: **Settings → Configuration → General settings → Startup Command**.)
App Service's Python image sends traffic to port 8000, and `--workers 1` keeps a single process.

## 4. Keep a single instance

F1 allows only one instance. If you later move to a paid plan, keep it at one instance while
using SQLite:

```bash
az appservice plan update -g <rg> -n <app-name>-plan --number-of-workers 1
```

## 5. Deploy the code

Pick one:

- **GitHub (Deployment Center):** Portal → your app → **Deployment Center** → Source *GitHub*,
  pick the repo and branch. Only tracked files deploy, so `archive/`, `.env` and local databases
  are excluded by `.gitignore`.
- **Zip deploy from a clean copy** (avoids uploading `archive/`, `.venv/` or `.env`):

  ```bash
  git clone <your-repo-url> /tmp/rrr_deploy && cd /tmp/rrr_deploy
  zip -r ../rrr.zip . -x ".git/*"
  az webapp deploy -g <rg> -n <app-name> --src-path ../rrr.zip --type zip
  ```

## 6. Check it

```bash
az webapp browse -g <rg> -n <app-name>          # opens https://<app-name>.azurewebsites.net
az webapp log tail -g <rg> -n <app-name>        # look for "Database created and seeded" (first start)
```

`/healthz` returns `{"ok": true}`. On later restarts the log says "Database reused", which shows
saved reviews were kept.

## Resetting demo data (optional)

Delete `/home/data/returns_review.sqlite` from the Kudu/SSH console
(`https://<app-name>.scm.azurewebsites.net`) and restart the app. It reseeds from the fixture.
This permanently removes all saved reviews.
