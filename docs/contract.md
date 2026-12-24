# Internal contract

One page: one button that makes and uploads a reel, the reels on the channel, and the system prompts on a sheet. Nothing asks for approval.

## Crew (ids are fixed)
LangChain agents (editable system prompt): analyst, scout, writer, critic, director, publisher
Production workers (code, no prompt): voice, camera, editor, uploader

Flow: analyst (08:00) | 09:00: series (the scout names a new one when the last is complete and the first four are used) -> scout + Wikipedia -> writer x3 in parallel
-> critic picks, writer and critic polish -> voice (its word times are the clock) -> 3D models for the things in the script -> director (scenes, test pictures, improvements)
-> publisher -> camera -> editor -> uploader (YouTube, private by default. Instagram Reels when configured)

## HTTP (FastAPI on :8000, nginx in the frontend container proxies /api)
GET /api/state, everything the page shows
{
 "now": iso, "timezone": "Asia/Kolkata", "demo": bool, "instagram_enabled": bool, "channel": {"name", "handle"},
 "visibility": "private|unlisted|public",                    // who can see new reels on YouTube
 "series": null | {"name": str, "reel": int, "of": int},     // of the reel that is being made, or of the next one. null: the scout will think of a new series
 "missing": [{"label": "YouTube sign-in", "hint": str}],     // what has to be set up first
 "next_reel": iso, "usual_minutes": int,
 "run": null | {"id": int, "status": "running|retrying|waiting|done|failed", "started_at": iso, "finished_at": iso|null, "goes_on_at": iso|null,
         "saved_locally": bool, "problem": str, "ideas": [question], "question": str, "doing": str, "percent": int, "minutes_left": int,
         "scenes": [{"text": str, "picture": url|"", "filmed": 0..1}]},     // the one that runs, or the last one
 "reels": [{"id", "title", "made_at": iso, "youtube_id", "instagram_id", "instagram_url", "visibility": "private|unlisted|public|", "youtube_publish_at": iso|"", "views": int, "likes": int, "watched": percent|null,
            "video": url|"", "poster": url|""}],              // newest first, max 60. Uploaded by hand: no video, and the poster is on YouTube
 "totals": {"reels": int, "views": int}
}
POST /api/runs -> 202. Starts an extra run (runs.kind = "button"), or carries on with a paused or retrying one.
     422 {"detail": str} when a run is already going or something is missing
PUT /api/visibility {"visibility": "private|unlisted|public"} -> the same. Counts for every upload from now on
PUT /api/videos/{part_key}/youtube-schedule {"publish_at": local datetime in TIMEZONE} -> {"publish_at": confirmed ISO timestamp from YouTube}
     422 when the video is ineligible or the time is too close. Requires YouTube metadata permission.
POST /api/numbers -> 202. The page is being looked at: read the views and the visibility from YouTube again, at most once a minute
GET /api/runs/{id}/scenes/{beat}.jpg, the latest test picture of a scene, while the reel is made
GET /api/prompts -> [{"agent_id","name","role","prompt","default_prompt","is_default":bool,"version":int,"updated_at":iso|null,"history":[{"version","prompt","created_at"}]}]  // history newest first
PUT /api/prompts/{agent_id} {"prompt": str} -> same item; 422 {"detail": str} when blank or >20000 chars
POST /api/prompts/{agent_id}/reset -> same item
GET /api/media/{part_key}.mp4 | .jpg

POST and PUT are refused (403) when the browser says another website sent them.
Prompt edits apply from the next run. The output format is enforced separately in code, so an edit cannot break the pipeline.

## Media (python, sync, called in worker threads)
- `media/voice.py` narrate(lines, folder, settings, emit) -> Narration(path, duration, words, speaker). emit(worker_id, status, message), status in working|warn
- `media/reel.py` timeline(lines, words, duration, handle) -> the reel: {"duration", "handle", "series": "Train Ke Raaz #3", "world", "beats": [{"start", "end"}],
  "captions": [{"start", "end", "words": [{"text", "start", "end"}]}]}. Seconds, and scenes start on whole frames
- `media/stage.py` check(reel, scenes, beats, things) -> stills, notes and errors of each scene; film(reel, scenes, things, folder, settings, progress) -> silent clips;
  portraits(things) -> a picture of each thing with its size, clips and parts. progress gets the number of filmed pictures of each scene, every two seconds
- `media/models.py` Index.find(words, count) -> models of the free library; fetch(...) downloads one and makes it small enough
- `media/reel.py` finish(reel, clips, sounds, voice, mood, folder, video, poster, settings) -> seconds

scenes is {number of the beat from 0: code}. The code is the body of `function (b, K, P, THREE)`, described in `stage/guide.md`.
things are what a scene gets with `P.model('name')`: a .glb file, or code, the body of `function (K, P, THREE)` that returns the thing. A scene has to have the name as a plain text
in its code, because that is how the page knows what to load.
Python serves `stage/`, the things and the scenes to a headless Chromium on 127.0.0.1, and the page sends its pictures back. The browser has no network, and words such as
fetch or window are refused in a scene.

`collection.py` looks for things in this order: the starter set (`stock.py`), what earlier reels used (table `things`), the library. The files are in `<data>/things`. What a reel
only looked at is deleted when it is done, what it used is kept, and the starter set always stays. No answer from the library never stops a reel.

`series.py`: the list of series is in the table `kv` under `series`, the last one is running. The reels of a series are counted from `videos.spec.series`.

`pace.py` times the six steps of a run in `runs.state.clock`. The last unbroken run says how long each step takes on this computer, and from that come
the percent and the minutes on the page.

A run keeps its files in `<data>/reels/<run id>/`. Files that still match their inputs are used again after a crash. Write a temp file, then os.replace.
The word times come from `media/align.py`: Piper reads the same lines with known times, and dynamic time warping carries them over.
