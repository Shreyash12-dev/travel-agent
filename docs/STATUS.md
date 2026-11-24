# Backend status audit

Audit of the code against **Backend_Guide_AI_Multimodal_Travel_Decision_Agent.md** (the guide) and
**Document_2_AI_Agents_Input_Output_Contracts_and_Project_Folder_Structure.md** (Document 2).

- Date: 2026-11-16 (re-audit). Code: commit `a7c0d58` on `main` **plus an uncommitted working tree of 94 files** (58 modified, 36 new: all of the week 4–5 work below, including migrations 0004 and 0005). Weeks 1–5 of the guide's plan (section 16) are built; week 6+ is next.
- Method: the code itself was read (not its comments); routes were listed from the running app's OpenAPI, tables from the SQLAlchemy metadata, keys by comparing `config.py`, `.env.example` and `.env` (names only), tests by collecting them. No code was changed for this audit.
- Tests: 859 collected (unit 574, contract 125, integration 159, e2e 1). 854 pass with Postgres, Redis and OTP up; the 5 live Gemini tests in `tests/integration/test_llm_live.py` pass when Gemini is reachable (they failed on 2026-11-16 during Gemini 503 overload and a DNS outage, never on code). ruff and mypy clean; `scripts/export_schemas.py --check` current.
- History: first audit 2026-11-15 at `60bd57d` (543 tests); B1–B3, R1–R4, R6, C5 fixed the same day; R5, R8 fixed 2026-11-16 (marked **Fixed** below).

**Legend**

| Status | Meaning |
|---|---|
| **Done** | Built and working as the guide says (deviations noted) |
| **Partial** | Some of it exists; the note says what is missing |
| **Missing** | Should exist by now (weeks 1–5, or not tied to a week) and does not |
| **Later (wk N)** | Not started yet, planned for week N in section 16 |

---

## Section 3 – Folder structure

| Path | Status | Note |
|---|---|---|
| README.md, requirements.txt, .env.example, .gitignore, docker-compose.yml, Makefile | Done | pyproject.toml holds tool config only; tasks.ps1 mirrors the Makefile for Windows (plus `worker`, `jobs`) |
| contracts/models/ (7 models × input/output) | Done | 14 files, all 7 models including rank |
| contracts/agents/ parsed_request, journey, scored_journey, final_response | Done | Plus 13 support-endpoint schemas (O7); exported by `scripts/export_schemas.py`; version 1.4.0 (config.privacy) is **uncommitted** |
| app/main.py | Done | Also builds the language clients, the push client and the hourly voice sweep |
| app/worker.py (not in the guide) | Done | arq worker: `python -m app.worker`, `--once`; docker-compose `worker` |
| app/api/routes_chat.py | Done | POST /v1/plan |
| app/api/routes_feedback.py, routes_auth.py, routes_user.py, routes_places.py, routes_voice.py, routes_admin.py, deps.py | Done | routes_user adds PUT /v1/me/device-token and DELETE /v1/me; routes_admin adds /internal/live-events |
| app/api/routes_booking.py | Done | |
| app/api/routes_alerts.py | Done | |
| app/core/config.py, logging.py, errors.py | Done | |
| app/core/timing.py | Partial | Lives in `app/agents/orchestrator/timing.py` instead |
| app/schemas/ request, journey, scoring, response, common | Done | Plus user.py |
| app/agents/orchestrator/ graph.py, state.py | Done | Plus timing.py, nodes.py, deps.py, form.py, display.py, response.py, _compat.py |
| app/agents/conversation/ agent, parser, asr, translate, tts, geocode, prompts/ | Done | Plus evidence.py, weights.py, partial.py; prompts parse_request, translate, transcribe (each .md + .schema.json) |
| app/agents/route_planner/ agent.py, dedupe.py | Done | Plus convert.py, select.py |
| app/agents/route_planner/otp_client.py | Partial | Is `app/clients/routing_client.py` (follows the "outside calls in clients/" rule) |
| app/agents/last_mile/ agent, walking, accessibility | Done | |
| app/agents/scoring/ agent, aggregate | Done | Plus inputs.py, context.py |
| app/agents/next_bus_whatif/ agent, next_bus_rule, whatif, peak_hours | Done | Plus departures.py |
| app/agents/decision/ agent, filter, pareto, ranker, explain, prompts/ | Done | prompts/explain.md + explain.schema.json; plus candidate.py |
| app/agents/booking/ agent, ticket | Done | |
| app/agents/monitoring/ agent.py, alerts.py, feedback_store.py | Done | Nightly export built 2026-11-24: `app/data/feedback_export.py`, worker job `export_feedback` |
| app/clients/ model_client, routing_client, weather_client | Done | weather_client is a stub that always returns None |
| app/clients/ traffic_client, llm_client | Partial | llm_client Done (Gemini, `LLMClient` interface, `generate_json_from` for audio); **traffic_client missing** |
| app/clients/ asr_client, translate_client, tts_client, push_client, service_errors, geocoder_client (not in the guide) | Done | Swappable by URL (ASR_URL, TRANSLATE_URL, TTS_URL); FCM behind FCM_ENABLED |
| app/stubs/ crowd, delay, eta, safety, lastmile, fare, rank | Done | All 7 |
| app/data/ cache, db, gazetteer, headways | Done | Plus models.py, gtfs.py, plans.py, voice_store.py, retention.py, user_data.py, migrations/ 0001–0005 |
| app/data/holidays.py | Partial | holidays_events is read in scoring/context.py; no loader |
| app/utils/ geo, i18n, sunset | Done | Plus privacy.py (DPDP notice) |
| app/utils/time.py | Missing | Time helpers are spread out (stubs/_base, schemas/common) |
| routing/, models_cache/, frontend/ | Done | Data files git-ignored |
| tests/ unit, contract, integration, e2e, fixtures | Done | See section 15 |
| scripts/ load_gtfs.py, build_headways.py | Done | Plus load_gazetteer, make_demo_gtfs, export_schemas, try_* |
| scripts/ seed_db.py, run_demo.py | Done | |
| scripts/ load_fares.py | Missing | |
| scripts/ export_feedback.py | Done (2026-11-24) | Plus compare_models.py, check_features.py, sync_models.ps1 for the ML hand-over (docs/ML_HANDOVER.md) |
| docs/ | Done | |
| deploy/ (Dockerfiles, CI) | Done (2026-11-24) | `deploy/Dockerfile`, `deploy/start-api.sh`, `deploy/ml_placeholder.py`; CI lives in `.github/workflows/ci.yml` (GitHub's required location) |

## Section 4 – Configuration

| Key (guide section 4) | .env.example | config.py | Status |
|---|---|---|---|
| MODEL_BASE_URL | yes | yes | Done |
| USE_STUB_CROWD / DELAY / ETA / SAFETY / LASTMILE / FARE / RANK | yes (FARE=false, rest true) | yes | Done |
| MODEL_TIMEOUT_MS (300) | yes | yes | Done (hard limit on the whole call, B1) |
| OTP_URL, REDIS_URL, DATABASE_URL | yes | yes | Done (`postgresql+asyncpg://`) |
| LLM_API_KEY, TRAFFIC_API_KEY, WEATHER_API_KEY | yes (LLM key empty in the working copy, **set in committed HEAD**: R12) | yes | Partial: LLM_API_KEY is read (parse, explanation, ASR, translation); TRAFFIC_ and WEATHER_API_KEY are still read by nothing |
| ASR_URL, TTS_URL, TRANSLATE_URL | yes (empty) | yes (empty) | Done: empty = Gemini ASR / LLM translation / gTTS; a URL switches to that service. **The local `.env` still sets all three to localhost:9100/9200/9300** (B5) |
| JWT_SECRET, DEMO_MODE, DEMO_OTP | yes | yes | Done (start-up guard, R6) |
| DEFAULT_SLACK_MIN (15), CALIBRATED_P_ON_TIME (false) | yes | yes | Done |
| CROWD_WEIGHT_THRESHOLD (0.15), MAX_EXTRA_WAIT_MIN (10), WALK_SPEED_M_PER_MIN (80) | yes | yes | Done |

`config.py` has 74 settings; `.env.example` lists 72 of them (all except APP_NAME and APP_VERSION), so the 26 guide keys plus 46 extras (CORS, token lifetimes, voice, geocoder, MIN_P_ON_TIME, orchestrator budgets, LLM and language-service timeouts, TOTAL_DEADLINE_MS, retention, INTERNAL_SERVICE_TOKEN, alert thresholds, FCM). `.env` sets 35 keys, every one of them known to `.env.example`; the other 37 run on their defaults. INTERNAL_SERVICE_TOKEN is absent from `.env`, so `/internal/live-events` answers 503 locally (by design).

## Section 5 – Database, Redis, retention

### Tables (migrations 0001–0005, extensions postgis and pg_trgm; the dev database is at 0005, but 0004 and 0005 are uncommitted: R17)

| Table | Columns vs guide | Data loaded | Status |
|---|---|---|---|
| users | id, phone_hash, language, created_at | via login | Done |
| user_preferences | all guide columns, night_mode check (auto/on/off), + updated_at | via PUT | Done |
| plan_requests | all | via /v1/plan | Done (purged after 90 days) |
| plan_results | all | via /v1/plan | Done (purged after expires_at) |
| bookings | all + `journey` jsonb (migration 0004) | via /v1/book | Done |
| route_choices | all (+ id) | via /v1/book | Done |
| crowd_feedback | all; **no user id**; crowd check constraint | via /v1/feedback | Done |
| trip_ratings | all (+ id); stars 1–5 | via /v1/feedback | Done |
| alerts | all | via /internal/live-events | Done |
| model_call_log | all | via /v1/plan | Done (trimmed to 30 days) |
| device_tokens (not in the guide) | user_id (FK, cascade), token, updated_at; migration 0005 | via PUT /v1/me/device-token | Done |
| stops | all; stop_type from name keywords | demo GTFS | Done (synthetic demo feed, not the real PMPML feed) |
| routes | all | demo GTFS | Done |
| headways | all | build_headways.py | Done |
| gazetteer | all + trigram indexes | seed CSV | Done |
| auto_stands | all | **none** | Partial (no loader; lastmile input always null) |
| fare_rules | all (+ id, included_km, max_fare since migration 0002) | **none** | Partial (no loader; the fare stub uses hard-coded tariffs) |
| holidays_events | all (+ id) | **none** | Partial (no loader; is_holiday is always false) |
| osm_walkways (used by last_mile/accessibility.py) | not in the guide; migration 0003 | none | Partial (table exists and is queried; no OSM loader, so every walk is "unknown") |

### Redis keys

| Key | Status | Note |
|---|---|---|
| crowd:{route}:{stop}:{hour}:{daytype} (1 h) | Done (2026-11-24) | `data/model_cache.py`; {hour} = IST hour of day, {daytype} weekday/saturday/sunday/holiday. Only real model answers are cached (never stubs or fallbacks); entries carry source and model_version. Items with weather, a live delay or an event bypass the cache. Agent 6's per-trip crowd items bypass it too. Warmed by the worker job `warm_model_cache` |
| safety:{entity}:{hour} (6 h) | Done (2026-11-24) | entity = stop ID, or `seg:` + hash of a walk/road segment |
| weather:{city}:{hour} (1 h) | Done (cache only) | {hour} = IST calendar hour; `weather_client` caches around `_fetch()`; still a stub, which skips Redis |
| partial:{request_id} (10 min) | Done | Clarify draft (texts, places, parse); removed by Delete my data |
| journeys:{request_id} (2 h) | Partial | Replaced by plan_results in Postgres (24 h) |
| geocode:{normalised_query} (24 h) | Done | Key is `geocode:{city}:{lang}:{query}`, TTL from GEOCODE_CACHE_TTL_S |
| rate:{user_id}:{minute} | Done | 60 s expiry; fails open if Redis is down; plus `feedback:{user}:{hour}` |
| (extra) otp:, otp_attempts:, otp_req:, refresh: | Done | Auth keys; refresh:{jti} is revoked by Delete my data (SCAN over refresh:*) |
| (extra) voice_owner:{user_id} (24 h) | Done | File names of the user's voice uploads and spoken replies, only for Delete my data |
| (extra) arq:* | Done | The worker's queue and cron bookkeeping |

### Retention and privacy (section 5)

| Rule | Status | Note |
|---|---|---|
| plan_results kept 24 h | Done | Worker job purge_plan_results, hourly at :10 IST |
| plan_requests kept 90 days | Done | Worker job purge_plan_requests, daily 03:15 IST; model_call_log trimmed to 30 days, daily 03:30 (no period in the guide) |
| Voice audio deleted after 24 h | Done | Signed URL expires (410); uploads and spoken replies deleted hourly by the worker and, as a safety net, by the API itself (`voice_store.cleanup_forever`) |
| crowd_feedback and route_choices without user id | Done | Neither table has a user column; route_choices.request_id points to the user through plan_requests for 90 days (until purge or Delete my data) |
| "Delete my data" removes all user rows | Done | DELETE /v1/me (`data/user_data.py`) |

## Section 6 – API

| Endpoint | Status | Auth | Note |
|---|---|---|---|
| GET /health, GET /v1/models/status | Done | none | |
| GET /v1/config | Done | none | Plus `privacy` (DPDP notice in en/hi/mr, version, delete endpoint) |
| POST /v1/auth/otp/request, /otp/verify, /refresh | Done | none | Demo OTP; 5 OTP requests per hour per phone |
| GET, PUT /v1/me/preferences | Done | Bearer | |
| PUT /v1/me/device-token (not in the guide) | Done | Bearer | FCM token, one device per user; no contract or fixture (C9) |
| DELETE /v1/me (Delete my data, section 13) | Done | Bearer | Returns counts per kind; old tokens 401 at once; no contract or fixture (C9) |
| GET /v1/places/suggest | Done | Bearer | Gazetteer trigram search; geocoder off by default |
| POST /v1/voice/upload (+ GET /v1/voice/files/{f}, signed) | Done | Bearer / signature | The files route also serves spoken replies (MP3) |
| **POST /v1/plan** | Done | Bearer + rate limit | Steps 1–5 all present; see the next table |
| POST /v1/book | Done | Bearer | Own plan only (others 404); 404 plan_expired; journey must be a recommendation; retried tap returns the same booking; 410 journey_departed; 503 booking_unavailable without DEMO_MODE |
| GET /v1/bookings, GET /v1/bookings/{id} | Done | Bearer | Own bookings only (others 404); history keeps the journey after the plan expires; "completed" after the ticket window |
| **POST /v1/feedback** | Done | Bearer + 20 calls/hour/user | Rows carry no user id |
| GET /v1/alerts | Partial | Bearer | Unread alerts of the user's own booking (others 404). **Nothing marks an alert read**, so "unread" never shrinks |
| POST /internal/live-events | Done | X-Service-Token only (INTERNAL_SERVICE_TOKEN; empty = 503) | Hidden from the OpenAPI schema |

| POST /v1/plan step | Status | Note |
|---|---|---|
| 1. Pydantic validation, user from token, `now` within 5 min | Done | 400 `clock_skew`; body user_id ignored (tested) |
| 2. Safe retry with the same request_id | Done | Only `status: ok` is replayed; error/clarify run again; 409 if the request_id belongs to another user |
| 3. Run the orchestrator | Done | |
| 4. Store plan_requests, plan_results, model_call_log | Done | One transaction; a DB failure is logged, the response is still returned |
| 5. Return FinalResponse with latency_ms | Done | audio_url filled (absolute, signed) when voice replies are on |
| Input types: form (O1) with slider weights | Done | e2e and route tests |
| Input types: text and voice | Done | listen node: voice → ASR; Devanagari → English for the parser; not understood → clarify + asr_failed |
| Display enrichment (O3) | Done | stop_name/lat/lon/route_short_name from tables; polyline from OTP leg geometry (legGeometry), straight line only for a leg without one (C6 fixed 2026-11-24) |

| Cross-cutting | Status | Note |
|---|---|---|
| Error format `{error: {code, message}, request_id}` | Done | Handlers for AppError, validation (422), HTTP, unexpected errors |
| Bearer auth (JWT access 15 min, refresh 30 d, refresh whitelist) | Done | A deleted user's tokens fail at once (401) |
| Rate limit: 30 plan calls/min/user | Done | Plus 20 feedback calls/hour/user |

## Section 7 – Shared objects and validators

| Item | Status | Note |
|---|---|---|
| ParsedRequest, Journey, ScoredJourney, FinalResponse as Pydantic models | Done | `extra="forbid"` everywhere |
| JSON schemas exported to contracts/agents (`make schemas`) | Done | A test fails if an export is stale (current at 1.4.0) |
| Weights: exactly six keys, sum to 1, normalise within 1e-6, else reject | Done | `schemas/common.py Weights` |
| All times +05:30 | Done | Naive times rejected; other offsets are **converted** to +05:30 rather than rejected |
| City from ID prefix (PUN:/MUM:/NSK:) | Done | Journey derives and cross-checks city; mixed cities rejected |
| Optional additions only (O3 display, O4 safety_factors, miles/variants, clarification_question) | Done | Plus next_departures, accessibility.is_known, error, latest_safe_departure; config.privacy (1.4.0) |

## Section 8 – Orchestrator

| Item | Status | Note |
|---|---|---|
| State keys request … deadline | Done | Plus transit_scores, latest_safe_departure, next_bus_rule, error, listened, audio_url, started |
| 1. Start: form built in code; text/voice to Conversation | Done | Text and voice go through the listen node (ASR, translation) first |
| 2. Clarify: return status clarify | Done | |
| 2. Clarify: save partial parse in Redis, merge the answer | Done | |
| 3. Route planner | Done | One retry after a cold-OTP timeout (R3) |
| 4. Parallel fork: Last-mile ‖ transit scoring (crowd + delay) | Done | Answers reused by finish_scoring (tested: one crowd call per request) |
| 5. Finish scoring (fare, eta, safety, aggregate) | Done | |
| 6. Next-bus and What-If | Done | |
| 7. Decision and explanation | Done | decision node (rules + template, 300 ms) then the explain node (LLM wording with the number check) in parallel with display |
| 8. Display fields, response, persist | Done | Then the speak node (spoken reply when voice replies are on). Persisting is synchronous in the route (C8) |
| Node wrapper: own timeout, catch, fallback, warning, timings | Done | `orchestrator/timing.py guarded()` |
| Timeouts from the section 12 budget | Partial | Configurable in .env; the conversation LLM gets LLM_TIMEOUT_MS (1500) + 300 ms, not 600 ms (C11) |
| Global 1.8 s deadline skips optional work | Done | Skips next_bus_what_if and display; the explain node keeps the template with < LLM_EXPLAIN_MIN_MS left; the deadline restarts after ASR/translation, capped by TOTAL_DEADLINE_MS (5.5 s), which also cuts the spoken reply |
| Status error only when there is no candidate | Done | routing_unavailable / no_route / outside_service_area |
| timing.py budgets, logging with request_id (section 9, Agent 1) | Done | request_id bound for the whole run |

## Section 9 – Agents, step by step

**Agent 1 Orchestrator:** Done (see section 8).

**Agent 2 Conversation and constraint: Done** – voice, Hindi and Marathi through the orchestrator's listen node; spoken replies through its speak node.

| Step | Status | Note |
|---|---|---|
| 1. ASR for voice | Done | `asr.py`: Gemini by default (transcript + English in one call, ~2.2 s), ASR_URL for Whisper / AI4Bharat; reads only this server's signed uploads; confidence < ASR_MIN_CONFIDENCE asks to type |
| 2. Translate keeping place names | Done | `translate.py`: Devanagari → English with digits (so evidence.py keeps "शंभर रुपये" as Rs 100) and place names in their script; LLM by default, TRANSLATE_URL for IndicTrans2 (must keep names itself); failure → original text + translate_failed |
| 3. LLM with JSON schema, Pydantic validation | Done | Gemini 3.5 Flash-Lite, response_json_schema; median ~1.4 s from Pune, so the 600 ms budget is not met (C11) |
| 4. Resolve places (gazetteer trigram, geocoder, landmarks) | Done | Exact / fuzzy / ambiguous → question; landmark words dropped; personal places asked |
| 5. Soft wishes → weights; saved defaults; night profile | Done | weights.py: high ×3, low ×0.2, renormalised; sliders win. Saved `night_mode` preference not read (see 10.3) |
| 6. Hard limits never invented; min_p_on_time only with arrive_by | Done | evidence.py checks every number/time with its unit in the user's (or translated) words |
| 7. Missing origin/destination → one question | Done | |
| 8. Confidence | Done | LLM confidence × weakest place match × 0.9 if a limit was dropped |
| (extra) Spoken reply (Document 1 TTS) | Done | `tts.py`: gTTS by default (en/hi/mr, ~0.6–0.75 s per 100 characters), TTS_URL to swap; stored like uploads; failure → text only + tts_failed (R15) |

**Agent 3 Route planner: Done**

| Step | Status | Note |
|---|---|---|
| 1. OTP on GTFS + OSM | Done | Synthetic demo GTFS for Pune; real feed not loaded |
| 2. Mode sets walk, bus, metro, train, mixed, CAR → cab and auto | Done | |
| 3. depart_after and arrive_by | Done | Extra backwards search from arrive_by |
| 4. Next 3 departures for the best transit options | Done | `next_departures`, with a page top-up |
| 5. Dedupe identical ordered legs | Done | |
| 6. Journey with prefixed IDs | Done | |
| 7. Cap at 30; no LLM | Done | |
| Document 2 output `{candidates, engine, engine_version}` | Partial | `run()` returns only the list (see C3) |

**Agent 4 Last-mile: Partial**

| Step | Status | Note |
|---|---|---|
| 1. First/last walk from OSM walking routes | Done | OTP WALK, with a straight-line × detour fallback |
| 2. Accessibility from PostGIS | Partial | Code and table (migration 0003) done; no OSM data loaded, so always "unknown" (step_free false) |
| 3. Auto variant over max_walk_m, kept separately | Done | |
| 4. One lastmile batch, one fare batch | Done | Inputs nearest_auto_stand_m, weather and is_holiday are always null/false |
| 5. first_mile, last_mile, variants as in Document 2 | Done | |

**Agent 5 Scoring: Done** – one batch per model; stub on failure or timeout; never drops a journey; 10.2 inputs (weather always null, holidays empty); split into transit and finish phases for the parallel fork.

**Agent 6 Next-bus and What-If: Done** – all 7 steps. The plan's next 3–4 trips, the what-if times (+20, peak, after peak) and the latest-safe steps are scored together, one batch per model. Rule in next_bus_rule.py with a reason code per failed condition; without live positions reason_code is estimate_from_schedule and live_bus_missing is added. Peak windows per city in peak_hours.py (Mumbai and Nashik are assumptions to confirm with the ML person). Approximation: what-if and latest-safe move the journey in time without asking OTP again.

**Agent 7 Decision and explanation: Done**

| Step | Status | Note |
|---|---|---|
| 1. Filter (over_budget, too_late on p50 arrival, over_walk_limit, low_on_time_prob) | Done | Unknown fares handled (R1) |
| 2. Pareto on six criteria; logged, not in removed | Done | |
| 3. Min-max normalise (all equal → 0) | Done | |
| 4. Score formula | Done | Exactly the guide's formula |
| 5. Rank, then /predict/rank (stub keeps order) | Done | |
| 6. Reason codes | Done | step_free never appears while accessibility is unknown |
| 7. Facts in code → LLM → number check → template fallback | Done | `explain.word()` in the explain node. Number check covers ASCII and Devanagari (any Unicode) digits; also script and length checks. Template + `llm_explain_failed` on timeout, LLM error or failed check; template without a warning when there is no LLM or under LLM_EXPLAIN_MIN_MS (1 s) left. With the 1.8 s deadline the LLM wording rarely fits (R13) |
| 8. Nothing passes: closest options + named limit | Done | Ranked closest-first, so scores are not in descending order |

**Agent 8 Booking: Done** – demo only, no payment code. The plan must be the user's own and still stored (else 404 plan_expired); the journey must be one of its recommendations. Ticket valid 10 min before departure to 60 min after arrival; QR `TKT|booking_id|journey_id`; transit fares × passengers, auto/cab per vehicle (3 / 4 seats). bookings keeps a copy of the journey; route_choices gets request_id, journey, rank, weights, no user id. DEMO_MODE off → 503 booking_unavailable (no real operator). Ended journey → 410.

**Agent 9 Monitoring and feedback: Partial**

| Step | Status | Note |
|---|---|---|
| 1. Feedback rows without user id, city from route_id prefix | Done | |
| 2. Live events → alerts for active bookings | Done | Active = confirmed, inside the ticket window, a not-yet-arrived leg on the route (JSONB match on bookings.journey). < 3 min: none; 3–9: info; ≥ 10: rebook. Same unread message not repeated. In the user's language. No poller: events come only through the endpoint |
| 3. FCM push, GET /v1/alerts | Partial | FCM HTTP v1 client behind FCM_ENABLED (off: needs the frontend person's Firebase project); device tokens stored; push sent after the answer. Alerts are never marked read |
| 4. Nightly export for the ML person | Later (wk 6+) | |

## Section 10 – ML integration

### 10.1 Model client

| Item | Status | Note |
|---|---|---|
| One class, USE_STUB_<MODEL> flag per model | Done | |
| POST /predict/{model} {items}, validate against contracts/models output schema | Done | Also checks that the item count matches (M1) |
| Any failure → stub, logged | Done | |
| Timeout 300 ms per batch | Done | Hard limit on the whole call plus a 30 s hold after a connection failure (B1 fixed) |
| model_call_log rows with model_version | Done | Written by /v1/plan from the per-request client; empty batches skipped |
| Warning codes crowd/delay/safety/fare_is_estimate; eta → traffic_unavailable; lastmile → is_estimate | Done | |
| model_version into ScoredJourney.model_versions | Done | |

### 10.2 Model inputs

| Model | Status | Note |
|---|---|---|
| crowd (Agent 5) | Done | Headway gaps, bus_type, holidays from DB; live_delay 0; weather null |
| crowd (Agent 6, next trips) | Done | One batch with the what-if items |
| delay | Done | |
| eta | Partial | api_eta_min always null (no traffic client), so traffic_unavailable is always set |
| safety | Done | Stops plus 2-point polylines for walk/road legs (no real geometry) |
| lastmile | Partial | nearest_auto_stand_m, weather, is_holiday always null/false |
| fare | Done | |
| rank | Done | Called once by Decision with user_id |
| feature_list.json per model (M2) | Later (wk 6+) | Not in the repo |

### 10.3 Aggregation rules (`app/agents/scoring/aggregate.py`)

| Rule | Status | Note |
|---|---|---|
| time_min_p50: walk at 80 m/min + waits + transit + delay_p50 + road eta_p50 | Done | Also adds timetable gaps between legs (transfer waits) |
| time_min_p90: same with p90 | Partial | Auto/cab mile waits use wait_p50 (MileLeg has no wait_p90) |
| slack_min: arrive_by − scheduled arrival, else DEFAULT_SLACK_MIN | Done | |
| p_on_time: minimum over transit legs; road-only curve through (p50, 0.5), (p90, 0.9), clipped 0.02–0.98 | Done | |
| total_cost_inr: every paid leg incl. last mile; estimate if any is | Done | A leg with no price makes the cost unknown (R1 fixed) |
| crowd: worst transit leg; cab-only Low, 0, seat 1 | Done | No answer at all → Medium 0.5 (extension) |
| safety_score: lowest of stops and segments | Done | Factors kept as safety_factors (O4) |
| walk_m sum; step_free only if all; worst footpath | Done | |
| Night mode: sunset or override; safety gets real time; night profile without user weights | Partial | Works from sunset and `ui_overrides.night_mode`, for form and text input; the saved `user_preferences.night_mode` (on/off) is still never read |
| Metro/rail rule table, marked estimate (O6) | Done | |

### 10.4 / 10.5

| Item | Status | Note |
|---|---|---|
| Switch procedure (registry.json, comparison, staging) | Later (wk 6+) | /v1/models/status reads registry.json |
| export_feedback.py nightly to Drive | Done (2026-11-24) | Worker 00:30 IST into EXPORT_DIR; the copy to Drive is `.	asks.ps1 push-feedback` (rclone on the host) |

## Section 12 – Latency and fallbacks

| Budget row | Target | Configured timeout | Status |
|---|---|---|---|
| Conversation | 600 ms | LLM_TIMEOUT_MS 1500 + 300 ms place lookups (BUDGET_CONVERSATION_MS 600 applies to the form path only) | Partial: no Gemini model answers under ~1.1 s (C11) |
| Route planner | 400 ms | 400 ms + one retry up to 1000 ms | Done |
| Last-mile + scoring | 500 ms | 500 ms shared by fork and finish | Done |
| Next-bus and What-if | 200 ms | 200 ms | Done (~8 ms on stubs) |
| Decision and explanation | 300 ms | 300 ms for the decision; the LLM wording waits up to LLM_TIMEOUT_MS, never past the deadline | Done |
| Total under 2 s | 2 s | deadline 1.8 s; ASR/translation on top, total cap 5.5 s | Partial: form requests meet it (e2e asserts < 2 s; real OTP 0.75–0.93 s); text requests spend ~1.4 s in the parse alone; voice ~2.2 s ASR + planning, up to 5.5 s (R13) |
| (extra) ASR, translation, spoken reply | – | ASR_TIMEOUT_MS 3000, TRANSLATE_TIMEOUT_MS 1500, TTS_TIMEOUT_MS 2500, all inside TOTAL_DEADLINE_MS | Done |

| Speed tip | Status |
|---|---|
| Batch calls | Done |
| Run last-mile and transit scoring in parallel | Done (also explain ‖ display) |
| Cache crowd/safety per segment and hour in Redis | Done (2026-11-24): real model answers only; worker job `warm_model_cache` at :50 before each peak hour (not nightly: crowd entries live 1 h) |
| Return ranked list first, stream explanation | Later |
| Keep OTP warm | Done: one transit query at start-up; the route planner retries once after a 400 ms timeout (R3) |

| Fallback row | Status | Note |
|---|---|---|
| ML endpoint down/slow → stub + warning | Done | Hard 300 ms limit; 30 s hold after a connection failure (B1) |
| Traffic API down → scheduled time + traffic_unavailable | Done | No traffic client, so always this path |
| LLM parse fails → clarify or sliders, llm_parse_failed | Done | No-LLM reading of "from X to Y", else one simple question; sliders still apply |
| LLM explanation fails / numbers mismatch → template | Done | Warning `llm_explain_failed` |
| No routes pass → closest options + failed limit | Done | |
| Live bus missing → headways, live_bus_missing | Done | Timetable departures; reason_code estimate_from_schedule |
| OTP down → status error with retry message | Done | Verified with OTP stopped |
| (extra) ASR fails → ask to type, asr_failed | Done | Also when voice is off or no ASR is configured |
| (extra) Translation fails → original text, translate_failed | Done | The parser LLM reads Hindi/Marathi directly |
| (extra) TTS fails → text only, tts_failed | Done | |

## Section 13 – Security and privacy

| Item | Status | Note |
|---|---|---|
| JWT access 15 min + refresh tokens | Done | Refresh jti whitelisted in Redis |
| Rate limit in deps.py | Done | |
| CORS limited to the app origin | Partial | Configurable list; defaults are localhost dev origins |
| Secrets only in .env | **Not met** | The real Gemini key is in `.env.example` in commits `bc89b29` and HEAD `a7c0d58` on `origin/main`, and `.env` still holds the same key (not rotated). The working copy is blanked but uncommitted (R12). The JWT guard (R6) still holds; the Dockerfile never copies `.env` |
| HTTPS in production | Later | No deployment yet |
| Store only phone_hash | Done | users has no phone column; logs show an 8-character hash prefix |
| Locations out of logs (rounded to 3 decimals) | Done | `RoundCoordinatesFilter` (R2) |
| crowd_feedback and route_choices carry no user id | Done | |
| Voice files expire in 24 h | Done | Worker job and the API's own hourly sweep; signed URLs expire (R5 fixed) |
| Delete my data | Done | DELETE /v1/me: users, preferences, device token, plan_requests + plan_results, bookings + alerts + ratings, voice files, refresh tokens, drafts, rate counters; crowd_feedback, route_choices and model_call_log stay (no user id) |
| DPDP: consent, purpose, deletion | Partial | /v1/config `privacy` (notice in en/hi/mr, version, delete endpoint) and DELETE /v1/me exist; consent is not recorded server-side (which notice version a user accepted); Hindi and Marathi texts need a native review |
| Label safety, crowd, seat chance, cab/auto fares as estimates | Done | `*_is_estimate` warnings and flags in every response |
| (extra) Internal routes | Done | /internal/live-events needs X-Service-Token (constant-time compare); empty token = switched off (503) |

## Section 15 – Test levels

| Level | Status | What exists |
|---|---|---|
| Unit | Done | 574 tests: filter, Pareto, normalisation, score, aggregate rules, sunset, schemas, stubs, route planner, last-mile, orchestrator wrapper, next-bus rule and what-if, conversation (parser, evidence, weights, places), explanation number check, ASR/translate/TTS clients, ticket rules, worker schedule, FCM client |
| Contract | Done | 125 tests: stubs vs contracts/models, agent schemas current, fixtures vs schemas, plan fixtures equal the API shape |
| Integration | Done | 159 tests: agent chains with stubs, orchestrator graph (voice, translation, spoken reply, deadline restart), /v1/plan, auth, places, feedback, booking, alerts, retention jobs, Delete my data, migrations, real OTP; 5 optional live Gemini tests (skipped without LLM_API_KEY) |
| Language (ML evaluation set) | Partial | One Marathi and one Hindi request through the real translator and parser, and a Marathi voice round trip (live tests); the ML person's evaluation set has not been received |
| End-to-end | Done | Section 15 story: Metro + auto at Rs 120 removed, Bus 125 + walk rank 1, under 2 s |
| Explanation (every number in text is in the facts) | Done | `tests/unit/test_explain_llm.py` with a fake LLM; optional live test |
| API: auth, rate limit, retry with the same request_id | Done | |
| API: booking after plan expiry | Done | `tests/integration/test_booking.py` |
| CI pipeline (deploy/) | Done (2026-11-24) | `.github/workflows/ci.yml`: ruff, mypy, contracts, pytest with Postgres/PostGIS and Redis service containers and coverage, image build |

## Section 16 – Week plan

| Week | Status | Detail |
|---|---|---|
| 1 | Done | Repo, schemas and export, model contracts, 7 stubs and model client, FastAPI + health + compose (Postgres, Redis), tables and feedback endpoint, auth and /v1/config, frontend fixtures. ML sign-off not recorded (see C1) |
| 2 | Done | OTP, routing_client, route planner and dedupe, load_gtfs and headways, last-mile with walking and fare stub, gazetteer and /v1/places/suggest, voice upload |
| 3 | Done | Scoring and aggregate rules, filter, Pareto, ranking, form-mode /v1/plan end to end on stubs, unit tests, orchestrator graph |
| 4 | Done | Conversation agent (English, also Hindi/Marathi), constraint parsing with the evidence check, clarification with Redis partial, Next-bus and What-If with the rule and peak_hours (committed in `bc89b29`, `a7c0d58`) |
| 5 | Done (uncommitted) | Explanation in en/hi/mr with the number check, ASR, translation and TTS, booking demo, alerts, preferences. Also done early: retention worker, Delete my data, DPDP notice, Dockerfile |
| 6+ | Partial | Monitoring agent: alerts and push client done, nightly export not; worker exists. Redis caching of crowd/safety/weather and the cache warm-up job done (2026-11-24). Not started: real models, latency tuning, Mumbai and Nashik (city boxes and peak windows only), ranker |

## Section 18 checklist

| Item | Status | Note |
|---|---|---|
| Repo, folders and .env.example created | Done | Missing files listed in section 3 (time.py, load_fares.py, traffic_client, holidays loader, CI) |
| Contracts signed off by both people | Partial | Files exist; no record of the ML person's approval (C1); 1.4.0 changes uncommitted |
| All stubs return the correct format and pass contract tests | Done | |
| Model client with fallback and model_call_log | Done | |
| Database migrations, seed and GTFS load working | Partial | Migrations 0001–0005 run on the dev database, but 0004 and 0005 are not committed (R17); seed and loaders work |
| Orchestrator runs end to end on stubs | Done | |
| Filter, Pareto and ranking covered by unit tests | Done | |
| Next-bus rule and What-If outputs working | Done | |
| Explanation numbers verified against facts in en, hi, mr | Done | LLM text checked (Devanagari digits too); template otherwise |
| Feedback endpoint live; nightly export tested | Done | Export tested on Postgres, including "no user id" (2026-11-24) |
| Auth, rate limit and demo booking with the Demo label | Done | is_demo always true |
| Latency under 2 seconds on the demo request | Done | Form request; text and voice requests do not meet 2 s (R13) |
| Open items O1–O7, M1, M2 closed | Partial | See below |

## Open items (section 17)

| Item | Status | Note |
|---|---|---|
| O1 Form input, same request_id for answers, partial kept 10 min | Done | |
| O2 /v1/book carries request_id | Done | |
| O3 Display fields | Done | Polyline from OTP leg geometry since 2026-11-24 (same encoded format) |
| O4 metrics.safety_factors | Done | In code and contract; PR approval not recorded |
| O5 Warning code list | Partial | 12 codes in `KNOWN_WARNING_CODES` (the 7 agreed + fare_unknown, llm_explain_failed, asr_failed, translate_failed, tts_failed) and 6 orchestrator `*_fallback` codes. All are emitted now (live_bus_missing included). The 5 new ones are written into the frontend guide section 8 and the fixtures README by the backend; the frontend person's agreement is not recorded |
| O6 Rail crowd rule | Done | |
| O7 Support endpoints | Done | auth, user, places, voice, admin, booking, alerts; plus device-token and DELETE /v1/me without contracts (C9) |
| M1 Items list in input order | Done (backend side) | Client checks schema and length; ML confirmation not recorded |
| M2 feature_list.json per model | Later (wk 6+) | |

---

## Bugs, risks, golden-rule issues and contract differences

### Bugs

| # | Where | Problem | Effect |
|---|---|---|---|
| B1 | `app/clients/model_client.py` | **Fixed 2026-11-15.** Was: `httpx.Timeout(0.3)` limited each connection phase, not the whole call (a refused `localhost` connection took 621 ms). Now the whole call runs under a hard MODEL_TIMEOUT_MS; MODEL_BASE_URL defaults to 127.0.0.1; after a connection failure the server is held for 30 s | With USE_STUB_FARE=false and no ML server the first call per 30 s still pays 300 ms; set USE_STUB_FARE=true locally until the ML server runs |
| B2 | `Makefile`, `tasks.ps1` | **Fixed 2026-11-15.** `scripts/seed_db.py` and `scripts/run_demo.py` exist | |
| B3 | `app/agents/last_mile/accessibility.py` | **Fixed 2026-11-15** (table): migration 0003 creates `osm_walkways` | Still no OSM data loaded, so accessibility stays unknown |
| B4 | `app/agents/orchestrator/timing.py` (by design, documented) | A timed-out agent keeps running in its worker thread and can use clients after they were closed (`WinError 10038` seen); the same holds for a timed-out gTTS thread | Log noise and wasted work after timeouts |
| B5 | local `.env` (not in Git) | ASR_URL, TTS_URL and TRANSLATE_URL are still `http://localhost:9100/9200/9300`, where nothing runs. A set URL selects the HTTP client, so every typed Hindi/Marathi request tries localhost:9300 (on this PC a closed loopback port waits for the whole 1.5 s timeout) and gets translate_failed; with VOICE_ENABLED=true every voice request and spoken reply would fail too | Up to 1.5 s lost and weaker parses for Devanagari text locally. Fix: empty the three keys in `.env` (as in `.env.example`) |

### Risks

| # | Risk | Where |
|---|---|---|
| R1 | **Fixed 2026-11-15.** A paid leg with no price makes the journey's cost unknown (fare_unknown); never shown as Rs 0, never "cheapest" | `scoring/aggregate.py Cost`, decision filter/Pareto/ranker/explain |
| R2 | **Fixed 2026-11-15** for locations: every lat/lon in every log line is cut to 3 decimals. The search text `q=` is still logged | uvicorn.access via `core/logging.py`; GET /v1/places/suggest |
| R3 | **Fixed 2026-11-15.** OTP warm-up at start-up; one route-planner retry up to 1 s after a 400 ms timeout, inside the deadline | `orchestrator/nodes.py _route_planner` |
| R4 | **Fixed 2026-11-15.** POST /v1/feedback needs the Bearer token and allows 20 calls per hour per user; rows carry no user id | `api/routes_feedback.py`, `api/deps.py` |
| R5 | **Fixed 2026-11-16.** Voice files are deleted after 24 h by the worker and by the API's own hourly sweep | `data/voice_store.py`, `app/worker.py`, `main.py` |
| R6 | **Fixed 2026-11-15.** `create_app` refuses a default or short JWT_SECRET unless DEMO_MODE=true and APP_ENV=dev | `core/config.py`, `app/main.py` |
| R7 | With DEMO_MODE=false the real OTP is written to the log in plain text (TODO until an SMS client exists) | `api/routes_auth.py:113` |
| R8 | **Fixed 2026-11-16.** arq worker purges plan_results, plan_requests (90 days), model_call_log (30 days) and voice files; verified locally on Windows and in Docker | `app/worker.py`, `app/data/retention.py` |
| R9 | **Fixed 2026-11-24.** `deploy/Dockerfile` (one non-root image for api, worker, tests, ML placeholder); docker-compose `api` (migrates on start), `worker`, health checks, `ml` profile with `ml-serving` on 9000; dev source mounts with reload; `tasks.ps1` Docker tasks; CI in `.github/workflows/ci.yml`. 943 tests pass in the api container; CI-like run on a fresh DB without OTP: 941 pass, 2 OTP tests skip, 88 % coverage | section 14 |
| R10 | LangGraph imports a compiled library (`ormsgpack`) that Smart App Control blocks. A placeholder makes import work; any future checkpointer would fail on this PC | `orchestrator/_compat.py` |
| R11 | Weather is always null and holidays/auto stands/fare rules are empty, so models see fewer features than the contracts allow | weather_client, missing loaders |
| R12 | **Leaked API key, not rotated.** The Gemini LLM_API_KEY was committed in `.env.example` (`bc89b29`, still in HEAD `a7c0d58`) and pushed to `origin/main`; `.env` uses the same key. Anyone with repo access can use it | `.env.example` history; rotate in Google AI Studio, commit the blanked file, optionally rewrite history |
| R13 | Latency beyond the guide's budget: the LLM parse takes ~1.4 s (600 ms budget), so text requests run past 2 s; voice adds ~2.2 s ASR (cap 5.5 s); with the 1.8 s deadline the LLM explanation rarely runs (template instead) and a spoken reply after voice input often misses the 5.5 s cap | `orchestrator/timing.py`, section 12 |
| R14 | Gemini availability: on 2026-11-16 Gemini answered 503 "high demand" or took over 10 s for long stretches. Requests fall back correctly (no crash), but parse, explanation, translation and ASR quality drop with it, and the live tests flake | `clients/llm_client.py`, `asr_client.py` |
| R15 | gTTS (default TTS) uses Google Translate's unofficial read-aloud endpoint (no SLA, may change or be rate-limited) and pins click < 8.2 (click was downgraded to 8.1.8) | `clients/tts_client.py`, requirements.txt |
| R16 | Alerts are never marked read and nothing deletes old ones apart from the booking itself: GET /v1/alerts keeps returning the same cards | `agents/monitoring/alerts.py` |
| R17 | All week 4–5 work since `a7c0d58` is uncommitted (94 files), including migrations 0004 and 0005 that the dev database already runs: a lost working tree would leave the database ahead of the code | working tree |

### Golden rules

| Rule | Status | Note |
|---|---|---|
| 1. Never depend on a trained model | Kept | Every model has a stub; all 7 tested. Language services have fallbacks too (ask to type, original text, text only) |
| 2. Deterministic routing/filter/scoring/ranking; LLM only parses and words | Kept | The LLM parses, words the explanation, translates and transcribes. Its parse is validated and every hard limit checked against the user's words; its explanation is used only if every number is in the facts; nothing it says decides a route |
| 3. contracts/ change only by a PR both approve | **Not evidenced** | contracts/agents changed in direct commits to `main` (e.g. `53c7d3a`, `c106ea7`), and the 1.4.0 bump (all 17 files) is uncommitted; no PR or approval record |
| 4. A failed model/API/LLM never kills a request | Kept | Model, OTP retry, LLM parse, explanation, ASR, translation, TTS and push all fall back with a warning code (tested); only "OTP down" ends in status error |
| 5. Conventions (+05:30, _m/_min/_inr, prefixes, en/hi/mr, model_version) | Kept | Times are normalised to +05:30 rather than rejected |

### Code differs from the contracts or the documents

| # | Difference | Kind |
|---|---|---|
| C1 | No sign-off record for contracts/models and contracts/agents | Process |
| C2 | Additions after Document 2: next_departures, accessibility.is_known, polyline and display fields, safety_factors, error, clarification_question, latest_safe_departure, config.privacy | Additive, optional (allowed) but not approved on record |
| C3 | Route planner returns `list[Journey]`, not `{candidates, engine, engine_version}` | Internal interface |
| C4 | 11 warning codes beyond the O5 list: 6 `*_fallback` plus fare_unknown, llm_explain_failed, asr_failed, translate_failed, tts_failed | Additive; documented in the frontend guide by the backend only |
| C5 | **Fixed 2026-11-15:** migration 0002 adds `included_km` and `max_fare` to fare_rules; load_fares.py is still to come | Schema |
| C6 | **Fixed 2026-11-24.** Journey polyline built from OTP legGeometry (route planner and last-mile record leg shapes in a per-request `LegShapes` book; display joins them). Same field and encoding (one Google polyline, 1e-5); straight lines only for legs without geometry | Display |
| C7 | /v1/plan responses send every field (nulls included); the frontend fixtures match | Shape in sync |
| C8 | Persisting the plan is synchronous in the route, not "asynchronously" (section 8 step 8) | Behaviour; about 10–20 ms |
| C9 | PUT /v1/me/device-token and DELETE /v1/me (and the internal LiveEvent body) have no schema in contracts/agents and no frontend fixture | Missing contract for the app |
| C10 | Tables not in the guide's section 5: `device_tokens`, and `bookings.journey`; booking fixtures' `valid_to` changed from 10:00 to 09:50 to match the 60-minute rule (uncommitted) | Additive schema / fixture values |
| C11 | Budgets differ from section 12: the conversation parse waits up to 1.5 s (not 600 ms); ASR, translation and TTS are outside the 2 s total, capped at 5.5 s | Latency design |
| C12 | Booking `total_cost_inr` for several passengers multiplies transit fares and counts autos/cabs per vehicle; Document 2 shows only the one-person case | Rule not in the documents |

---

## Summary

- **Weeks 1–5 are built.** Form, text and voice requests run end to end through LangGraph; Hindi and Marathi are translated with place names kept; the explanation is LLM-worded with a number check and a template fallback; demo booking, trip history, delay alerts, the retention worker, Delete my data and the DPDP notice exist. 859 tests (854 offline + 5 live), ruff and mypy clean.
- **Act first:** rotate the leaked Gemini key and commit the blanked `.env.example` (R12); commit the week 4–5 work, including migrations 0004–0005 (R17); empty ASR_URL/TTS_URL/TRANSLATE_URL in `.env` (B5).
- **Fixed since the first audit:** B1, B2, B3, R1, R2, R3, R4, R5, R6, R8, C5. Partly fixed: R9 (Dockerfile and worker service, no api service or CI).
- **New since the first audit:** B5, R12–R17, C9–C12. The budget in section 12 holds for form requests only; text and voice requests run longer by design (R13), and Gemini availability (R14) and the gTTS dependency (R15) are outside our control.
- **Still open regardless of week:** R7 (plaintext OTP outside demo mode), alerts never marked read (R16), contracts for device-token and DELETE /v1/me (C9), server-side consent record, saved night_mode preference, the OSM loader for osm_walkways, load_fares.py, traffic_client, the holidays/auto-stand loaders, CI, and a contract sign-off record (golden rule 3). Locally, with no ML server running, set USE_STUB_FARE=true.
- **Next by plan (week 6+):** real models one at a time (section 10.4), the nightly export for the ML person, Redis caching, latency work on the text and voice paths, Mumbai and Nashik, the ranker.
