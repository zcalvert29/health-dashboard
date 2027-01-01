# Health dashboard

Garmin data, synced daily by GitHub Actions and shown in a private Streamlit app.

**Keep this repo private.** `data/` holds personal health data.

## One-time setup

### 1. Google sign-in
1. In the [Google Cloud console](https://console.cloud.google.com/), create a project.
2. Open **Google Auth Platform**, set an app name and your email, and choose **External** audience. Under **Audience**, add your Gmail address as a test user.
3. Under **Clients**, create a client of type **Web application**.
4. Add this authorized redirect URI, using the address you pick in step 2 below:
   `https://YOUR-APP.streamlit.app/oauth2callback`
5. Copy the client ID and client secret.

### 2. Deploy
1. At [share.streamlit.io](https://share.streamlit.io), create an app from this repo, branch `main`, file `app.py`.
2. Pick the app address, and under **Advanced settings** choose Python 3.12.
3. Paste this into **Secrets** and fill it in:

```toml
ALLOWED_EMAIL = "you@gmail.com"

[auth]
redirect_uri = "https://YOUR-APP.streamlit.app/oauth2callback"
cookie_secret = "a long random string"
client_id = "from Google"
client_secret = "from Google"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

4. An app from a private repo starts as private, which counts against the one private app allowed.
   If that slot is taken, change the app's sharing setting to public. Google sign-in still applies,
   and only `ALLOWED_EMAIL` can see any data.

## Food and weight (FatSecret)
1. Register at [platform.fatsecret.com](https://platform.fatsecret.com/) (Basic, free) and find your OAuth 1.0
   Consumer Key and Consumer Secret.
2. On your computer, download `fatsecret.py` and run `python fatsecret.py`.
3. Paste the block it prints at the bottom of the app's Streamlit secrets and save.

To score your days, add your targets above the `[auth]` line in the app's secrets:

```toml
CALORIE_TARGET = 2000
PROTEIN_TARGET = 160
```

Goal weight comes from your FatSecret profile. Food and weight are read live and cached for 15 minutes. They are not saved to this repo.

## Upkeep
- The Garmin key expires. Create a new one and update the `GARMIN_API_KEY` repository secret.
- The sync runs daily at 15:17 UTC. To run it now: Actions, "Daily Garmin sync", "Run workflow".
- Training and sleep targets, and the food scoring rules, are set in `metrics.py`.
