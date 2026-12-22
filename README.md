# Shorts Swarm

A crew of AI agents makes one two-part Hindi 3D-animated story a day and uploads both parts to YouTube as private Shorts.
It replaces the n8n workflows `AI youtube scriptwriter` and `YouTube Analytics Sync`.

One page, no buttons to run anything. The only thing you can change is each agent's system prompt.

## The crew

| Time | Who | What |
|---|---|---|
| 8:00 AM | Analyst | Syncs views, likes and comments to the Sheet, then writes lessons for the team |
| 9:00 AM | Scout | Reads the anime news feed, used topics, top videos and lessons, and finds 3 story angles |
| | Writer ×3 | Drafts three stories in parallel |
| | Critic | Scores them, picks one, and sends it back for up to 2 rewrites until it scores 8 of 10 |
| | Director | Plans one shot for each line of dialogue |
| | Publisher | Writes titles, captions and hashtags |
| | Voice, Artist, Animator, Editor, Uploader | Plain code: Hindi voices, FLUX.2 pictures, free image-to-video, FFmpeg, then Drive, the Sheet and YouTube |

These six agents have an editable system prompt: Analyst, Scout, Writer, Critic, Director and Publisher. An edit applies from the
next run. Output shapes and production rules are enforced in code, so an edit can't break the pipeline.

## How the stories are made

The default prompts follow [docs/Tanmay.md](docs/Tanmay.md): start from a human insight, set an expectation, pay it off with a surprise
that makes sense, leave one emotion, and know who it will be sent to.

- Every story records its hook type, emotion, expectation, payoff and who it is for. They go in the Sheet too.
- The Critic marks six things: hook, payoff, progress, heart, Hindi and sharing. The weakest one pulls the score down.
- The Analyst compares watch percentage, shares, new followers, likes and comments across hook types and emotions, then suggests one
  experiment for the next story.

## The Hindi voices

The built-in voices are Kokoro-82M. They are free and run offline after one download of about 330 MB. For voices that act the emotion of
each line, put a free Gemini key in `GEMINI_API_KEY`. If Gemini fails or its free limit runs out, the story uses the built-in voices.

## Start it

You need Docker Desktop.

1. Copy `.env.example` to `.env`.
2. Set `DEMO=1` and run `docker compose up -d --build`.
3. Open <http://localhost:3000>. The demo makes a full story with stand-in data in about a minute. Nothing is uploaded.

## Go live

1. Fill in the "needed" values in `.env`. The Cloudflare token needs the Workers AI permission.
2. In Google Cloud, turn on the YouTube Data, YouTube Analytics, Drive and Sheets APIs. On the OAuth web client, add the redirect URI
   `http://localhost:8765/`.
3. Set `DEMO=0`, then connect Google once and open the link it prints:
   `docker compose run --rm --service-ports signin`
4. Run `docker compose up -d`. If it is past 9:00 AM and today has no run yet, one starts right away.
5. Turn off both n8n workflows, or every day gets made twice.

While the OAuth consent screen is in Testing mode, Google ends the sign-in after 7 days. The run then waits, says so on the page,
and carries on when you sign in again. Publish the consent screen to avoid that.

## What happens when something goes wrong

- **The computer was off at 9:00.** The run starts when Docker is back.
- **A step fails.** Up to 3 attempts, each carrying on from the last finished step.
- **A daily allowance or a sign-in runs out.** The run waits without using up an attempt.
- **An upload is cut off.** The retry looks for the video first, so nothing is uploaded twice.

Uploads stay private until you set `YOUTUBE_PRIVACY=public`. The page has no login, so it only opens on this computer.

## Develop

- Tests: `cd backend && pip install -r requirements-dev.txt && python -m pytest`. Needs Python 3.12 and FFmpeg.
- Page: `cd frontend && npm install && npm run dev`, with `npm run mock -- running` for sample data.
- How the parts talk to each other: [docs/contract.md](docs/contract.md).
