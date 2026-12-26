# CiteKit backend: improvement plan

Reviewed at commit `aa1d871` on 2026-12-24. Paths are relative to `backend/`.

**How findings were checked**

- **[live]**: confirmed by calling the real public API or reading the current vendor docs / library source.
- **[code]**: follows from reading the code and SQL in this repo.
- **[verify]**: likely, but needs credentials or the real database to confirm.

The app itself was not run: there is no `.env` here and the dependencies are not installed. The live Supabase database may differ from the SQL files in the repo.

## Status

Phases 1–4 and citation export (Phase 5, item 1) are implemented on branch `backend-fixes`. The findings below describe the code **before** those fixes.

Differences from the plan:

- LangGraph graphs were kept, including the single-step ones, until the course-requirements question is answered.
- `requirements.txt` now lists direct dependencies only. The old full freeze could not install on Python 3.14 or later.
- Citation export is BibTeX only, and has no button in the frontend yet.
- The hourly search limit covers `POST /chat/`. `POST /research/` requires login but is not counted.
- `authors` and `reference_authors` are no longer created, but are not dropped from existing databases.

Still to verify with real credentials: Groq responses, Supabase login, and Zotero / Mendeley sync.

## AI pipeline update (2026-12-25)

A second round, based on measurements with real API keys. It supersedes parts of Phase 3 below.

| Gap measured | Change |
|---|---|
| Groq's free tier allows 100 requests/day and 8,000 tokens/min per model. Two searches at once took 45 s and lost the AI ranking without saying so | One `ask()` function in `services/llm.py` tries DeepSeek (if its key is set), then two Groq models, within a time budget. The app says when ranking was unavailable |
| 3 LLM calls and about 6,650 tokens per search | 2 calls and about 3,000 tokens. The thread summary call is gone; the last 3 queries are the context |
| Known papers were lost before ranking | The user's own topic is always searched, 50 results per search are merged by rank fusion with a citation boost, and the model may suggest exact titles |
| "since 2024" returned older papers | Dates become an OpenAlex filter |
| Free 0-100 scores moved by up to 25 points when the order changed | Fixed 0-3 scale with an example. Unrelated papers are hidden |
| Preprint and published versions both appeared | Merged by title and first author |
| Saved metrics never expired | Refreshed after 30 days |
| No way to measure quality | `eval/run.py` with 30 topics, and one log line per search with time and result |

Known limits:

- The benchmark uses famous papers, so it cannot show whether the citation boost hurts new ones. Add recent topics to `eval/topics.json`.
- Grades still vary between models and runs on broad topics.
- `thread.summary` stays in the database and API, but is no longer filled.

## Vector search, full papers and more agents (2026-12-26)

These were first left out, then added on request. Run `migration.sql` again to create the two new tables; without it, search still works but skips saved papers, and questions about papers fail.

| Added | How | Measured |
|---|---|---|
| OpenAlex semantic search | One call per search, at least 1.5 s apart (their limit is 1 per second) | Known papers among the 20 candidates: 26 to 27 of 30 topics |
| Vector database | pgvector in Supabase. Papers from earlier searches join a new one when similarity is at least 0.75 | That cutoff kept 97% of related and 1% of unrelated papers |
| Questions about a full paper | `reader_agent.py`; quotes are checked against the text | A PDF could be read for 12 to 14 of 24 random papers |
| Literature review | `reviewer_agent.py`: a reviewer and a checker | One real run: 5 of 6 statements passed the check |
| Fine-tuning | `train/finetune.py` on about 24,000 papers | No reliable gain on queries written by people, so the app uses the original model (numbers in the script) |

Known limits:

- Checked quotes prove that the text is in the paper, not that the answer follows from it.
- The first question about a paper takes 10 to 15 s or more, since its PDF is read then.
- Questions and answers about a paper are not saved.
- The limit of 30 AI requests per hour for these features is kept in memory, per server process.

## Summary

The structure is sound: clear routers, ownership checks on project, thread and chat routes, and a sensible search → critic pipeline. The main problems are:

1. The LLM model used everywhere has been shut down, so search probably fails today.
2. All users share one Supabase login session inside the server.
3. Database policies let any logged-in user read other users' chats.
4. One search blocks the whole server for everybody.
5. Several integrations (CORE, author metrics, Zotero) fail silently.
6. For a citation tool, there is no citation export.

Work through the phases in order. Each phase can be its own PR.

---

## Phase 1: Make it work again

### 1.1 Replace the retired Groq model [live]

`llama-3.3-70b-versatile` was shut down on 2026-08-16 for free and developer tiers. Groq recommends `openai/gpt-oss-120b` or `qwen/qwen3.6-27b`.

It is hard-coded in four places: `app/agent/Librarian_agent.py:71`, `app/agent/critic_agent.py:17`, `app/agent/query_expansion_agent.py:33`, `app/services/summary.py:41`. Query expansion has a fallback, but keyword extraction does not, so `POST /chat/` returns 500.

- [x] Add `groq_model: str = "openai/gpt-oss-120b"` to `Settings` and use it in all four places. A setting is justified here: the value has already had to change once.
- [x] Check that the critic's structured output still works, and that the summary's `max_tokens=256` is enough for a reasoning model.

### 1.2 Following the README crashes startup [live docs + code]

The README's `.env` includes `OPENALES_API_KEY` (a typo). `Settings` does not define it, and pydantic-settings rejects unknown `.env` keys by default.

- [x] Set `extra="ignore"` in the settings config.
- [x] Add `openalex_api_key: str = ""` and send it as `api_key`. Without a key, OpenAlex now gives a small daily budget shared by everyone on the same IP.
- [x] Remove the required but unused `supabase_jwt_secret`. Fix the README and commit the `.env.example` it mentions, which does not exist.

### 1.3 A fresh database cannot store chats [code]

`migration.sql` creates `chat.project_id` as `NOT NULL`. `migration_add_thread.sql` adds `thread_id` but leaves that constraint, and `create_chat` never sends `project_id`, so every insert fails. The `author` column also lives only in `alter_add_author.sql`.

- [x] Merge the SQL files into one ordered `migration.sql` that matches the code (schema, policies, profile trigger).
- [x] Provide a small upgrade script for existing databases: `ALTER TABLE chat ALTER COLUMN project_id DROP NOT NULL;`

### 1.4 Broken endpoints [code]

| Endpoint | Problem | Fix |
|---|---|---|
| `DELETE /projects/{id}/references/{doi}` | DOIs contain `/`, so the route never matches | Use `{doi:path}`, as `add-reference` already does |
| `GET /projects/{id}/references` | Selects columns that do not exist and joins tables with no foreign key | Delete it; the frontend uses `GET /projects/{id}` |
| `POST /auth/reset-password`, `/auth/resend-confirmation` | Expect a query parameter, frontend sends JSON, result is 422 | Accept a body model with `EmailStr` |
| `POST /projects/{id}/references` | Saving a paper twice violates the primary key and returns 500 | Use `upsert`, and normalize the DOI |
| Project delete / get / add, remove, link reference | `except Exception` turns their own 404 into 500 | See 4.1 |

`project_reference` has no UPDATE policy, so `upsert` on an existing row also needs one, or `ignore_duplicates=True`.

---

## Phase 2: Security

### 2.1 One Supabase session is shared by all users [live source + code] — highest risk

`app/db/supabase.py` creates a single client. In supabase-py 2.27.2, `sign_in_with_password` and `refresh_session` replace that client's `Authorization` header. After user B logs in, user A's database calls run as B.

Consequences:

- `GET /users/me` can fail for A, because the `profiles` policy only allows the row's owner.
- `POST /auth/logout` takes no user and signs out whoever logged in last.
- Before anyone logs in after a restart, calls run as anonymous and are rejected by the policies.

Fix:

- [x] Auth routes create a throwaway client per call.
- [x] `get_supabase` becomes a per-request dependency that builds a client carrying the caller's JWT. Every router already uses this function, so the change is mostly in one place.
- [x] Logout requires the caller's token and signs out only that session.
- [x] `Librarian_agent.py` imports the global client directly for its cache. Pass the request's client in through the state, otherwise the cache silently stops working.

### 2.2 Row-level policies do not check ownership [code]

Policies on `chat`, `chat_results`, `thread` and `project_reference` are `USING (true)`. The anon key is public by design, so any registered user can call Supabase directly and read every chat, or delete every thread. The repo has no RLS setup for `projects` at all [verify in the dashboard].

- [x] Enable RLS on every table and replace `true` with ownership, for example on `thread`:

```sql
USING (EXISTS (SELECT 1 FROM projects p
               WHERE p.project_id = thread.project_id AND p.user_id = auth.uid()))
```

- [x] Do this together with 2.1. Correct policies with a shared session would break the app.

### 2.3 Any user can rewrite shared papers [code]

`reference` is shared by all users, and `POST /projects/{id}/references` upserts whatever title and abstract the client sends. The search cache then serves that text to others and to the critic prompt.

- [x] Insert only when the DOI is missing (`ignore_duplicates=True`) and drop the UPDATE policy for normal users. Let only a server-side key update paper data.

### 2.4 Paid and limited APIs are open to anonymous callers [code]

`/research/*` and `/research-network/*` require no login. Anyone can spend the Groq and OpenAlex quota.

- [x] Add `dependencies=[Depends(get_current_user)]` to both routers. The frontend already sends the token.
- [x] Limit input: `query` to 1–1000 characters, sync batches to 50 papers, `page` to `ge=1`.
- [x] Add a per-user limit on `POST /chat/`. Counting the user's recent rows in `chat` is enough; no Redis needed.

### 2.5 Smaller items

- [x] CORS allows `*`. Use the existing, unused-for-this `settings.frontend_url`, and change its default to Vite's port 5173.
- [x] Signing keys are cached until restart, so a Supabase key rotation locks everyone out. `PyJWKClient` from PyJWT, already installed, handles caching and refresh. It can replace `get_jwks` and `python-jose`.
- [x] A bad refresh token returns 500 and should be 401. **Fix the frontend first:** `frontend/src/api.js` retries on any 401, including the refresh call itself, and would loop forever.
- [x] `DELETE /users/me` removes only the profile. The account remains and its next login fails. Use a server-side service-role key to delete the auth user; foreign keys then cascade.
- [x] Error responses include raw exception text. Log it and return a generic message.

---

## Phase 3: Search speed and quality

### 3.1 One search freezes the server [code]

`create_chat` is `async def` but calls blocking code (LLM, HTTP, database), so no other request is served until it finishes. The other Supabase routes have the same flaw on a smaller scale.

- [x] Change these routes from `async def` to `def`; FastAPI then runs them in threads. This is the cheapest large win in this document.

### 3.2 Do less work per search [code]

Today: 1 expansion call, then up to 6 keyword calls and 6 searches **in sequence**, then enrichment of up to 25 papers, of which 5 are kept.

- [x] Ask query expansion for keyword-style queries directly and delete `extract_search_terms`. This saves up to 6 LLM calls.
- [x] Run the OpenAlex searches in parallel with the `ThreadPoolExecutor` already in use.
- [x] Run the critic first and enrich only the final 5. The critic reads only title and abstract, so nothing is lost.
- [x] Add a timeout to every `requests` call. OpenAlex and CORE calls have none.

### 3.3 Integrations that fail silently

| Integration | Problem | Fix |
|---|---|---|
| CORE | Sends a list and gets 404; the API wants an object. It returns `fullTextLink`, which the code never reads [live, without a key] | Send `{"doi": doi}`, map `fullTextLink` to `download_url` |
| Author metrics | Requests the author's web page, gets HTML, and JSON parsing fails [live] | Delete it from the search pipeline: the chat response never returns it. If wanted later, one batched `api.openalex.org/authors?filter=` call works |
| OpenAlex search | Errors are discarded, so an outage looks like "no papers found" [code] | If every search fails, return 502 |
| Zotero | Sends `abstract`, but the field is `abstractNote` [live]. Zotero reports per-item failures inside a 200 response, so failures are shown as success [verify] | Rename the field; read `successful` / `failed` from the body |
| Mendeley | Probably needs `first_name` / `last_name` and its own content type [verify] | Check against the docs with a real token |

### 3.4 Ranking and stored results [code]

- [x] If the critic fails, the "frequency fallback" returns papers in random order, because `as_completed` scrambles them, and the raw error is saved as `critic_reasoning`. Use `executor.map` to keep order and store a neutral message.
- [x] Match critic scores by paper number instead of DOI text. Any reformatting by the LLM currently gives a score of 0.
- [x] Papers are ordered by `rank_score`, which is not saved. Store it and sort by it when loading history.
- [x] `download_url` disappears on reload because it is never saved. Add it to `reference`.
- [x] If the summary call fails after results are saved, the user gets a 500 and may retry, creating duplicates. Make the summary a FastAPI `BackgroundTasks` job.
- [x] Use one DOI normalizer. There are currently five variants.

### 3.5 Database access [code]

- [x] Loading a thread makes one query per chat plus one per paper. A single nested Supabase select can return everything.
- [x] Save results with bulk inserts instead of up to three calls per paper.
- [x] Add indexes on `projects.user_id`, `thread.project_id`, `chat.thread_id`, `chat_results.chat_id`.
- [x] Update `thread.updated_at` and `projects.updated_at` when a chat is added. "Recent" lists are wrong without it.
- [x] Threads are returned 3 per page and the frontend only loads page 1, so older threads are unreachable. Raise the page size to 20.

---

## Phase 4: Delete and test

### 4.1 Remove code

- [x] The `try/except Exception → 500` blocks. One exception handler in `main.py` replaces them and fixes the 404-to-500 bugs.
- [x] Repeated ownership checks: one `get_owned_project` and one `get_owned_thread` dependency.
- [x] Two near-identical copies of chat-result building in `app/chat/router.py`.
- [x] Zotero and Mendeley single and batch routes: the single route can call the same helper as the batch.
- [x] Single-step LangGraph graphs (query expansion, Zotero, Mendeley): plain function calls. Keep LangGraph for the main pipeline only if the project needs to show it.
- [x] Unused code: async Semantic Scholar functions, `SQL_CREATE*` strings, `authors` / `reference_authors` tables, unused schemas and imports, tracked `.idea/` files.

### 4.2 Tests

The four existing tests cannot pass: they patch `app.routers.project`, which does not exist, and expect 201 where the routes return 200.

- [x] Replace them using `app.dependency_overrides`, with a fake Supabase client. Start with what would hurt most:
  1. A user cannot read, change or delete another user's project, thread or chat.
  2. `/research/*` returns 401 without a token.
  3. Ranking: normal, critic failure, no results.
  4. A DOI containing `/` can be saved and removed.
- [x] Add one GitHub Actions workflow that runs `pytest`.

---

## Phase 5: Missing features

In order of value for effort:

1. **Citation export (BibTeX / RIS).** The biggest gap for a citation tool. `https://doi.org/{doi}` with `Accept: application/x-bibtex` returns finished BibTeX for free [live], so `GET /projects/{id}/export` is a small route.
2. **Search filters**: year range, open access, minimum citations. OpenAlex supports these as `filter=` parameters.
3. **Progress during search**: stream stage updates with `StreamingResponse`, after 3.2 shows how long a search really takes.
4. **Zotero sync in the UI**: the backend route exists but nothing calls it. Fix 3.3 first.
5. **Notes and tags on saved papers**: two columns on `project_reference`.

**Not recommended yet:** Redis, Celery, Docker/Kubernetes, or more data sources. None of them fixes a problem listed above. Vector search and more agents were added later; see the 2026-12-26 update.

---

## Suggested order

| PR | Contents | Size |
|---|---|---|
| 1 | 1.1, 1.2, 3.1 | Small |
| 2 | 1.3, 1.4 | Medium |
| 3 | 2.1, 2.2, 2.3 plus ownership tests | Large |
| 4 | 2.4, 2.5 | Medium |
| 5 | 3.2, 3.3, 3.4 | Medium |
| 6 | 3.5, 4.1, 4.2 | Medium |
| 7 | Citation export | Small |

## Decisions needed

- **Database:** does this fork use the team's Supabase project or its own? Changing policies on a shared one affects teammates, so a separate project is safer.
- **Course requirements:** must every agent stay a LangGraph graph? This decides part of 4.1.
