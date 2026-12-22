# Internal contract

One page, two controls: system prompts, and one button that makes and uploads a video. Nothing asks for approval.

## Crew (ids are fixed)
LLM agents (editable system prompt): analyst, scout, writer, critic, director, publisher
Production workers (code, no prompt): voice, artist, animator, editor, uploader

Flow: analyst (08:00) | 09:00: scout -> writer x3 in parallel -> critic picks/revises -> director (one per part, parallel)
-> publisher -> [per part] voice -> artist -> animator -> editor -> uploader (Drive, YouTube private, Sheet)

## HTTP (FastAPI on :8000, nginx in the frontend container proxies /api)
GET /api/state
{
 "now": iso, "timezone": "Asia/Kolkata", "demo": bool, "privacy": "private|unlisted|public",
 "setup": [{"key":"scripts","label":"Gemini or OpenAI","ok":bool,"required":bool,"hint":"Set GEMINI_API_KEY (free) or OPENAI_API_KEY in .env"}],
 "schedule": {"analytics":{"time":"08:00","next":iso,"last":iso|null,"last_status":"done|failed|waiting|skipped|null"},
              "production":{same shape}},
 "agents": [{"id","name","kind":"agent|worker","role","status":"idle|working|done|failed|waiting","detail":str,"started_at":iso|null,"finished_at":iso|null}],
 "run": null | {"id":int,"date":"YYYY-MM-DD","status":"running|retrying|waiting|done|failed","attempt":int,"max_attempts":int,"next_attempt_at":iso|null,
         "series_title":str,"core_message":str,"error":str,"started_at":iso,"finished_at":iso|null,
         "candidates":[{"title","premise","score":number|null,"chosen":bool}]},
 "events": [{"id":int,"ts":iso,"agent":id,"level":"info|warn|error","message":str}],   // newest first, max 60
 "videos": [{"part_key","title","part_label","series_title","date","status","youtube_url","drive_url","views","likes","comments","duration":sec|null,"file_url","poster_url"}] // newest first, max 12, urls may be ""
}
POST /api/runs -> 202. Starts an extra run (runs.kind = "button"), or carries on with a paused or retrying one.
     422 {"detail": str} when a run is already going or setup is missing
GET /api/prompts -> [{"agent_id","name","role","prompt","default_prompt","is_default":bool,"version":int,"updated_at":iso|null,"history":[{"version","prompt","created_at"}]}]  // history newest first
PUT /api/prompts/{agent_id} {"prompt": str} -> same item; 422 {"detail": str} when blank or >20000 chars
POST /api/prompts/{agent_id}/reset -> same item
GET /api/media/{part_key}.mp4 | .jpg

POST and PUT are refused (403) when the browser says another website sent them.
Prompt edits apply from the next run. The output format is enforced separately in code, so an edit cannot break the pipeline.

## Media (python, sync, called in a worker thread)
app/media/render.py
  render_part(part: PartSpec, series_dir: Path, settings, emit) -> RenderResult
  emit(worker_id, status, message): worker_id in voice|artist|animator|editor, status in working|done|warn
PartSpec / RenderResult are in app/schemas.py. settings is app.config.Settings.
Finished intermediates in series_dir are reused when render_part is called again (retry after a crash). Write temp file then os.replace.
