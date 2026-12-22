# Shorts Swarm

A crew of AI agents makes one two-part Hindi 3D-animated story a day and uploads both parts to YouTube as private Shorts.
The agents are built with LangChain. Stories, videos and numbers live in the app's own database.

One page. A story is made every day by itself, and **Make and upload a video** makes an extra one right away, from script to YouTube.
The only thing you can change is each agent's system prompt.

## The crew

| Time | Who | What |
|---|---|---|
| 8:00 AM | Analyst | Saves views, likes, comments and watch time in the database, then writes lessons for the team |
| 9:00 AM | Scout | Reads the anime news feed, used topics, top videos and lessons, and finds 3 story angles |
| | Writer ×3 | Drafts three stories in parallel |
| | Critic | Scores them, picks one, and sends it back for up to 2 rewrites until it scores 8 of 10 |
| | Director | Plans one shot for each line of dialogue |
| | Publisher | Writes titles, captions and hashtags |
| | Voice, Artist, Animator, Editor, Uploader | Plain code: Hindi voices, FLUX.2 pictures, free image-to-video, FFmpeg, then YouTube |

These six agents have an editable system prompt: Analyst, Scout, Writer, Critic, Director and Publisher. An edit applies from the
next run. Output shapes and production rules are enforced in code, so an edit can't break the pipeline.

## How the stories are made

The default prompts follow [docs/Tanmay.md](docs/Tanmay.md): start from a human insight, set an expectation, pay it off with a surprise
that makes sense, leave one emotion, and know who it will be sent to.

- Every story records its hook type, emotion, expectation, payoff and who it is for. They are saved with its numbers.
- The Critic marks six things: hook, payoff, progress, heart, Hindi and sharing. The weakest one pulls the score down.
- The Analyst compares watch percentage, shares, new followers, likes and comments across hook types and emotions, then suggests one
  experiment for the next story.

## The button

One press writes a new story, makes both parts and uploads them. It works at any time and does not replace the daily 9:00 AM story.
One story is made at a time. When a run is paused or waiting to retry, the button says **Try again now** and carries on from where it stopped.

Cloudflare's free pictures cover about two stories a day, so that is the daily one and one press. After that a run waits until the
allowance renews at 5:30 AM India time, then carries on by itself.

## The Hindi voices

The voices are [Piper](https://github.com/OHF-Voice/piper1-gpl): pratham, rohan and priyamvada. They are free and run offline after one download of about 190 MB.

Piper reads every line in the same neutral way, so the app adds the feeling itself. The writer gives each line one of 15 emotions, and each emotion
has its own speed, pitch, melody, pauses and tone of voice. An angry line is fast and hard, a sad one is slow and sinks at the end, and a whisper is only breath.
The settings are in `FEELINGS` in `backend/app/media/piper_voice.py`. A pitch change of more than about 3 semitones starts to sound artificial.

## Free keys

Every service the app needs has a free allowance:

| What | Key | Free allowance |
|---|---|---|
| Scripts | [Gemini](https://aistudio.google.com/apikey), `GEMINI_API_KEY` | Reported as 20 requests a day for each Flash model. A story takes about 6 to 10, and two more models take over at the limit |
| Pictures | [Cloudflare Workers AI](https://dash.cloudflare.com/), `CLOUDFLARE_*` | About two stories a day |
| Moving shots | [Hugging Face](https://huggingface.co/settings/tokens), `HF_TOKEN`, optional | Some clips a day. Other shots get camera moves |
| Voices | None | No limit, they run on this computer |
| YouTube | [Google Cloud](https://console.cloud.google.com/), `GOOGLE_*` | Far more than this app uses |

Google decides Gemini's free limits and shows yours in AI Studio. On the free tier it may use the text to improve its products.
OpenAI is paid. If `OPENAI_API_KEY` is set, the scripts use it instead of Gemini.

## Start it

You need Docker Desktop.

1. Copy `.env.example` to `.env`.
2. Set `DEMO=1` and run `docker compose up -d --build`.
3. Open <http://localhost:3000>. The demo makes a full story with stand-in data in about a minute. Nothing is uploaded.

## Go live

1. Fill in the "needed" values in `.env`. The Cloudflare token needs the Workers AI permission and no IP filter,
   because the address of a home connection changes.
2. In Google Cloud, turn on the YouTube Data and YouTube Analytics APIs. On the OAuth web client, add the redirect URI
   `http://localhost:8765/`.
3. Set `DEMO=0`, then connect Google once and open the link it prints:
   `docker compose run --rm --service-ports signin`
4. Run `docker compose up -d`. If it is past 9:00 AM and today has no run yet, one starts right away.

While the OAuth consent screen is in Testing mode, Google ends the sign-in after 7 days. The run then waits, says so on the page,
and carries on when you sign in again. Publish the consent screen to avoid that.

## Where things are kept

Everything is in the Docker volume `shorts-swarm_studio`: the database `studio.db` with every story, prompt version, video and its
numbers, and the finished videos. Working files are deleted when a story is done. `docker compose down -v` would delete it all.

To copy the finished videos and the database to a folder: `docker compose cp backend:/data ./backup`.

## What happens when something goes wrong

- **The computer was off at 9:00.** The run starts when Docker is back.
- **A step fails.** Up to 3 attempts, each carrying on from the last finished step.
- **A daily allowance or a sign-in runs out.** The run waits without using up an attempt.
- **An upload is cut off.** The retry looks for the video first, so nothing is uploaded twice.

Uploads stay private until you set `YOUTUBE_PRIVACY=public`. The page has no login, so it only
opens on this computer, and other websites can't press its buttons.

## Develop

- Tests: `cd backend && pip install -r requirements-dev.txt && python -m pytest`. Needs Python 3.12 and FFmpeg.
- Page: `cd frontend && npm install && npm run dev`, with `npm run mock -- running` for sample data.
- How the parts talk to each other: [docs/contract.md](docs/contract.md).
