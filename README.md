# Shorts Swarm

A crew of AI agents makes one Hindi "why" reel a day for SochaKabhi: an everyday question, answered in about 35 seconds by one narrator over
3D animation. It uploads the reel to YouTube. The agents are built with LangChain. Scripts, videos and numbers live in the app's own database.

One page, one button. A reel is made every day by itself, and the button makes an extra one right away, from the question to YouTube.

## The crew

| Time | Who | What |
|---|---|---|
| 8:00 AM | Analyst | Saves views, likes, comments and watch time in the database, then writes lessons for the team |
| 9:00 AM | Scout | Finds 3 everyday questions for the series that is running, away from the ones already used, and looks the answers up in Wikipedia. When a series is complete, it chooses the next one |
| | Writer ×3 | Writes three scripts in parallel |
| | Critic | Checks every claim against the sources, scores the scripts and picks one. It goes back for up to 2 rewrites until it scores 8 of 10. A script with a wrong fact is never made |
| | Voice | Reads the script aloud and finds the moment of every word |
| | Director | Gets real 3D models of what the script talks about, writes a 3D scene for every sentence, looks at test pictures of it and improves it |
| | Publisher | Writes the title, description and hashtags |
| | Camera, Editor, Uploader | Plain code: films the scenes, adds captions, sounds and music, then uploads to YouTube (and Instagram Reels when configured) |

These six agents have an editable system prompt: Analyst, Scout, Writer, Critic, Director and Publisher. An edit applies from the
next run. Output shapes and production rules are enforced in code, so an edit can't break the pipeline.

## The series

The reels come in series of about ten on one theme, and the number is on the video and in its title: "Train Ke Raaz #3". After ten reels the next series
begins by itself, and so it goes on for as long as the studio runs. The first four themes are set in `backend/app/series.py`: trains, the kitchen, the road,
the home. After them the Scout thinks of a new theme each time, from what viewers liked and what hasn't been there yet. `SERIES_LENGTH` in `.env` changes
the ten. All 3D things that a series has collected stay for the ones that follow.

## How a reel is made

**The script.** The default prompts follow [docs/Tanmay.md](docs/Tanmay.md): the viewer is sure of the answer and gets a better one, every line
earns its place, and it is made for one person somebody will send it to. Each reel records its question, hook type, surprise and who it is for.
The Analyst compares these with the numbers and suggests one experiment for the next reel.

**The voice.** Gemini reads the whole script in one go with the voice Charon. The app lays that reading over a second one with known word times,
so it notices skipped or repeated words, and the captions light up on the exact word. When Gemini can't read, Piper does it on this computer.

**The pictures.** The Director's scenes are small pieces of Three.js code for a stage in `backend/app/stage`. The stage takes care of light, ground, weather,
camera, captions and the progress bar, and `guide.md` tells the Director how it works. A headless Chromium without any network access draws the scenes picture
by picture on the processor, so no graphics card is needed. A reel has about 1,000 pictures and takes a few minutes to film.

**The 3D things.** What can be filmed comes from four places:

1. The starter set, about 430 things that reels need again and again, in their real size. Some are built in code, such as a railway switch that moves
   (`backend/app/stage/stock/*.js`). The others are hand-picked models of a free library (`stock/models.tsv`). The app fetches them once, about 400 MB, in the
   background after its first start.
2. The free library Objaverse. The app looks through a list of 80,000 of its models for whatever the script talks about, and shows the Director pictures of the best.
3. What the Director builds itself, when there is no good model.
4. Everything that earlier reels have used or built. It is kept, so the collection grows with every reel.

When the library can't be reached, the reel is made with what is on the disk. Only models under CC BY 4.0 and CC0 are used, and the makers of the models are named
in the description of the video. `backend/tools/build_models.py` makes the list and leaves out brands, characters from films and games, weapons and religion.

**An example.** `backend/app/stage/example` holds a complete reel about the stones under railway tracks. The Writer and the Director learn from it,
and the demo makes it.

## The page

- **The series.** Under the headline it says which reel of which series comes next, or is being made.
- **The button.** One press finds a new question, makes the reel and uploads it, at any time. The daily 9:00 AM reel still comes. The button turns into the
  progress of the reel, with the minutes that are left. When a run is paused, it says **Go on now** and carries on from where it stopped.
- **The reel in the making.** First the three questions that compete, then the scenes: each one shows its test picture and lights up as it is filmed.
- **Your reels.** Every video on the channel, also those uploaded by hand, with its views, likes and how much of it people watch. The numbers are
  read from YouTube every half hour, and when you come back to the page.
- **Who can see new reels.** The sentence under the button says it and changes it. While they are private, the button says **Create & upload**, and
  each reel has a link to make it public. When they are public right away, it says **Create & publish**.
- **System prompts**, at the top right, opens the instructions of the six agents.

One reel is made at a time. The page can be closed, the work goes on as long as the computer and Docker run.

## Keys

| What | Key | Free allowance |
|---|---|---|
| Scripts, scenes and voice | [Gemini](https://aistudio.google.com/apikey), `GEMINI_API_KEY` | Reported as 20 requests a day for each model. A reel takes about 8 to 14, and four more models take over at the limit |
| YouTube | [Google Cloud](https://console.cloud.google.com/), `GOOGLE_*` | Far more than this app uses |
| Instagram Reels (optional) | [Meta for Developers](https://developers.facebook.com/), `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_ACCOUNT_ID` | Up to 50–100 API-published posts per 24 hours |

Google decides Gemini's free limits and shows yours in AI Studio. Free requests also come last when Google is busy: the run then pauses and tries again
every 10 minutes. On the free tier Google may use the text to improve its products.
OpenAI is paid. If `OPENAI_API_KEY` is set, the agents use it instead of Gemini. The voice still needs the Gemini key, or Piper reads.

## Start it

You need Docker Desktop.

1. Copy `.env.example` to `.env`.
2. Set `DEMO=1` and run `docker compose up -d --build`.
3. Open <http://localhost:3000>. The demo films the example reel in a few minutes. Nothing is uploaded.

## Go live

1. Fill in the "needed" values in `.env`.
2. In Google Cloud, turn on the YouTube Data and YouTube Analytics APIs. On the OAuth web client, add the redirect URI
   `http://localhost:8765/`.
3. Set `DEMO=0`, then connect Google once and open the link it prints:
   `docker compose run --rm --service-ports signin`
4. Run `docker compose up -d`. If it is past 9:00 AM and today has no run yet, one starts right away.

The channel's handle is written on every reel. It comes from YouTube, and `CHANNEL_HANDLE` says which letters are capitals.

While the OAuth consent screen is in Testing mode, Google ends the sign-in after 7 days. The run then waits, says so on the page,
and carries on when you sign in again. Publish the consent screen to avoid that.

## Where things are kept

Everything is in the Docker volume `shorts-swarm_studio`: the database `studio.db` with every script, prompt version, video and its
numbers, the finished videos and the collection of 3D things. Working files are deleted when a reel is done. `docker compose down -v` would delete it all.

To copy the finished videos and the database to a folder: `docker compose cp backend:/data ./backup`.

## What happens when something goes wrong

- **The computer was off at 9:00.** The run starts when Docker is back.
- **The library of 3D models doesn't answer.** The reel is made with the things that are already there.
- **Gemini is overloaded, or an allowance or a sign-in runs out.** The run waits without using up an attempt.
- **A step fails.** Up to 3 attempts, each carrying on from the last finished step.
- **A scene can't be drawn.** The Director repairs it. If that doesn't work, the scene next to it stays longer.
- **An upload is cut off.** The retry looks for the video first, so nothing is uploaded twice.

Set `YOUTUBE_AUTO_SCHEDULE=1` to make series reels in the background and fill future YouTube slots at 9 AM, 6 PM and 9 PM in `TIMEZONE`.
The studio works one reel at a time and keeps at most six videos scheduled on YouTube. Each confirmed release frees a slot for one replacement when the studio is online. It skips times that have already passed. This mode schedules on YouTube only and requires Google video editing permission.
YouTube handles release after scheduling, including when the studio is offline.

For an eligible private video, choose **Schedule on YouTube** in **Your reels** and enter a time in the studio’s timezone.
YouTube publishes it even when the studio is offline. If you connected Google before this feature, run the sign-in command again to grant video editing permission.

Uploads start out private (`YOUTUBE_PRIVACY` in `.env`), until you change that on the page. The page has no login, so it only
opens on this computer, and other websites can't press its buttons.

## The stories

Until 23 December 2026 the crew made Hindi stories in two parts, with drawn pictures and three Piper voices. That version is the git tag `stories`:
`git checkout stories` and `docker compose up -d --build` bring it back, `git checkout main` returns to the reels. It needs the `CLOUDFLARE_*` keys
and can use `HF_TOKEN`. The reels need neither. Prompts that were edited for the stories are still in the database, under names such as `story writer`.

## Thanks

The 3D models come from [Objaverse 1.0](https://objaverse.allenai.org) (Allen Institute for AI), and the list of them uses the captions of
[Cap3D](https://huggingface.co/datasets/tiange/Cap3D) (University of Michigan) and the marks of
[Objaverse++](https://huggingface.co/datasets/cindyxl/ObjaversePlusPlus). All three are under the Open Data Commons Attribution License 1.0, and each model has the licence
that its line in the list says. The elephant of the example reel is ["Elephant"](https://sketchfab.com/3d-models/64bced0aa85b4723bc398ea579b21350) by hendrikReyneke, CC BY 4.0.
The stage is drawn with [Three.js](https://threejs.org), MIT.

## Develop

- Tests: `cd backend && pip install -r requirements-dev.txt && python -m pytest`. Needs Python 3.12, FFmpeg and Chromium.
- Page: `cd frontend && npm install && npm run dev`, with `npm run mock -- live` for sample data.
- How the parts talk to each other: [docs/contract.md](docs/contract.md).
