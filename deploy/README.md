# Put HereOrNot online (Railway)

The `Dockerfile` builds the site; `wsgi.py` starts it behind Railway's https address. The database and the secret key
live on a volume mounted at `/data`, so they survive updates. One service, one volume, no other setting.

| Setting | Value |
|---|---|
| `LECTURER_CODE` | Required, 10 characters or more. Lecturers type it to sign up. Never write it in this repository. |
| `STUDENT_DOMAIN` | Optional, default `msmail.ariel.ac.il` |
| `ANTHROPIC_API_KEY` | Optional: turns on AI summaries. Set a spending limit on its workspace. Never write it in this repository. |
| `SUMMARY_MODEL` | Optional, default `claude-opus-5-6` |
| Volume | Required, mounted at `/data` |

## First time

From this folder. The region is set before the volume: Amsterdam is the closest to Israel, and moving a volume later
stops the site for a while.

```
brew install railway
railway login
railway init --name hereornot
railway add --service hereornot
railway variable set LECTURER_CODE=choose-a-long-code
railway scale                       # shows the region: keep only one in Amsterdam (the trial allows a single region)
railway volume add --mount-path /data
railway up
railway domain
```

The last command prints the public address. Check it: `/ping` answers `ok`.

## Update

`railway up`. The site stops for a few seconds, so never during a class.

If it does not start, `railway logs` shows the missing setting in one sentence.
