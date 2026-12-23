# Internal contract

One page, two controls: system prompts, and one button that makes and uploads a video. Nothing asks for approval.

## Crew (ids are fixed)
LangChain agents (editable system prompt): analyst, scout, writer, critic, director, publisher
Production workers (code, no prompt): voice, camera, editor, uploader

Flow: analyst (08:00) | 09:00: scout + Wikipedia -> writer x3 in parallel -> critic picks, writer and critic polish -> voice (its word times are the clock)
-> director (scenes, test pictures, improvements) -> publisher -> camera -> editor -> uploader (YouTube, private by default)

## HTTP (FastAPI on :8000, nginx in the frontend container proxies /api)
GET /api/state
{
 "now": iso, "timezone": "Asia/Kolkata", "demo": bool, "privacy": "private|unlisted|public",
 "setup": [{"key":"scripts","label":"Gemini or OpenAI","ok":bool,"required":bool,"hint":"Set GEMINI_API_KEY (free) or OPENAI_API_KEY in .env"}],
 "schedule": {"analytics":{"time":"08:00","next":iso,"last":iso|null,"last_status":"done|failed|waiting|skipped|null"},
              "production":{same shape}},
 "agents": [{"id","name","kind":"agent|worker","role","status":"idle|working|done|failed|waiting","detail":str,"started_at":iso|null,"finished_at":iso|null}],
 "run": null | {"id":int,"date":"YYYY-MM-DD","status":"running|retrying|waiting|done|failed","attempt":int,"max_attempts":int,"next_attempt_at":iso|null,
         "title":str,"question":str,"error":str,"started_at":iso,"finished_at":iso|null,
         "candidates":[{"title","premise","score":number|null,"chosen":bool}]},   // premise is the question
 "events": [{"id":int,"ts":iso,"agent":id,"level":"info|warn|error","message":str}],   // newest first, max 60
 "videos": [{"part_key","title","part_label","series_title","date","status","youtube_url","views","likes","comments","duration":sec|null,"file_url","poster_url"}] // newest first, max 12, urls and part_label may be ""
}
POST /api/runs -> 202. Starts an extra run (runs.kind = "button"), or carries on with a paused or retrying one.
     422 {"detail": str} when a run is already going or setup is missing
GET /api/prompts -> [{"agent_id","name","role","prompt","default_prompt","is_default":bool,"version":int,"updated_at":iso|null,"history":[{"version","prompt","created_at"}]}]  // history newest first
PUT /api/prompts/{agent_id} {"prompt": str} -> same item; 422 {"detail": str} when blank or >20000 chars
POST /api/prompts/{agent_id}/reset -> same item
GET /api/media/{part_key}.mp4 | .jpg

POST and PUT are refused (403) when the browser says another website sent them.
Prompt edits apply from the next run. The output format is enforced separately in code, so an edit cannot break the pipeline.

## Media (python, sync, called in worker threads)
- `media/voice.py` narrate(lines, folder, settings, emit) -> Narration(path, duration, words, speaker). emit(worker_id, status, message), status in working|warn
- `media/reel.py` timeline(lines, words, duration, handle) -> the reel: {"duration", "handle", "world", "beats": [{"start", "end"}],
  "captions": [{"start", "end", "words": [{"text", "start", "end"}]}]}. Seconds, and scenes start on whole frames
- `media/stage.py` check(reel, scenes, beats) -> stills, notes and errors of each scene; film(reel, scenes, folder, settings, progress) -> silent clips
- `media/reel.py` finish(reel, clips, sounds, voice, mood, folder, video, poster, settings) -> seconds

scenes is {number of the beat from 0: code}. The code is the body of `function (b, K, P, THREE)`, described in `stage/guide.md`.
Python serves `stage/` and the scenes to a headless Chromium on 127.0.0.1, and the page sends its pictures back. The browser has no network, and words such as
fetch or window are refused in a scene.

A run keeps its files in `<data>/reels/<run id>/`. Files that still match their inputs are used again after a crash. Write a temp file, then os.replace.
The word times come from `media/align.py`: Piper reads the same lines with known times, and dynamic time warping carries them over.
