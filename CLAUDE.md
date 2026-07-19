# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

**쏙 AI** (Alzal Blog) — a Flask web app that generates AI blog content (text + images + GIF/video) and monetizes it via a credit + subscription system. Korean-language product; most code comments, log messages, and user strings are in Korean. Production runs against AWS RDS MySQL and serves `ssokai.kr`.

## Commands

```bash
pip install -r requirements.txt      # install deps

python app.py                        # run dev server (config from FLASK_CONFIG env, default=development)
python run_aws.py                    # run against production AWS RDS (hardcodes DB env vars, config='production')

python init_db.py                    # create tables + seed sample data
python init_ai_writer.py             # seed AIWriterPrompt templates
python init_payments.py              # seed subscription plans / payment config
python aws_rds_setup.py              # verify/setup RDS connection
python fix_charset.py                # repair utf8mb4 charset issues
python fix_db_connection.py          # diagnose DB connectivity

flask deploy                         # run DB migrations (flask_migrate upgrade) — defined in app.py
flask init-charset                   # set utf8mb4 on the DB connection
flask shell                          # shell preloaded with db + all models (see app.py shell context)
```

There is no test suite or linter configured. `test_yt_rapidapi.py`, `sora_video_test.py` etc. are ad-hoc scripts, not a test runner.

## Repo conventions

- **`.cursorrules` mandates: whenever you add functions or substantially change file structure, update `README.md`.** `README.md` is the canonical file-structure/architecture map for this repo and must be kept in sync. (It documents "current structure," not a changelog.)
- The `.cursorrules` file assumes a Windows/PowerShell dev environment (`&&` chaining unavailable there). This checkout is on macOS, but keep commands portable when writing docs/scripts.
- Secrets (DB password, PortOne keys) are checked in as fallback defaults in `config.py`. Override via `.env` / environment variables; do not rely on the committed values being correct for a given environment.

## Architecture

**App factory + blueprints.** `app/__init__.py::create_app()` wires everything. Blueprints and their URL prefixes:

- `main` (`/`) — landing, pricing, search
- `auth` (`/auth`) — login, register (with email verification + admin approval), profile, password reset
- `blog` (`/blog`) — post CRUD, comments; **`blog/ai_writer.py`** registers its own AI-writer routes (no extra prefix)
- `admin` (`/admin`) — user approval, credit grants, content/payment/support dashboards
- `payments` (`/payments`) — PortOne integration
- `support` (`/support`) — help center + tickets (registered defensively; failure to register is swallowed)

Models live in a single `app/models.py` (~22 models). `config.py` selects `DevelopmentConfig` / `ProductionConfig` / `TestingConfig` via the `FLASK_CONFIG` env var.

**All LLM calls go through OpenRouter, not the Gemini SDK.** `app/utils/openrouter_client.py` is the single API client (`call_text`, `call_image`). Models are OpenRouter IDs: `google/gemini-2.5-flash` (fast text), `google/gemini-2.5-pro-preview-*` (quality text), `google/gemini-3.1-flash-image-preview` ("Nano Banana", image gen). `OPENROUTER_API_KEY` is required. `GEMINI_API_KEY` is used **only** for Veo video generation. When adding AI features, route them through `openrouter_client`, don't reintroduce direct `google-genai` text/image calls.

**AI content generation is async via raw Python threads, not a task queue.** `app/utils/ai_generator.py` (large, ~128KB) is the generation engine. `generate_content_async(content_id)` returns a `task_id` and spawns a `threading.Thread`; the frontend polls `/blog/api/status/<task_id>`. Because background threads have no request/app context, `create_app()` calls `set_app_instance(app)` so the generator can push an `app_context()`. Image and GIF generation fan out into further daemon threads. State is in-process memory — it does not survive a restart and does not work across multiple worker processes.

**Video/GIF pipeline** (`ai_generator_video_util.py`): Sora-first with Veo fallback, produces GIFs/short video from generated images.

**Credit system is bucket-based FIFO with expiry** (`app/utils/credits.py`). Credits live in `CreditBucket` rows (30-day default expiry); `users.credits` is a denormalized cache that `_sync_available_credits()` recomputes from active buckets. Always mutate credits through `add_credit_bucket()` / `deduct_credits()` — never write `user.credits` directly. `deduct_credits` consumes buckets by soonest-expiry first, and **skips deduction entirely when `user.has_unlimited_access()` is true, except for `feature == 'gif_generation'`** (records a zero-amount transaction instead). Every change writes a `CreditTransaction` audit row.

**Two background schedulers auto-start in `create_app()`** (both wrapped so failure won't block boot):
- `content_cleanup.start_ai_content_cleanup_scheduler` — deletes AI content older than 30 days, hourly.
- `subscription_scheduler.start_subscription_renewal_scheduler` — auto-renews subscriptions via PortOne billing keys, every 5 min.

**Payments: PortOne (포트원).** `app/payments/routes.py` handles two flows — one-time credit purchases (`PORTONE_CHANNEL_KEY`) and recurring subscriptions via saved billing keys (`PORTONE_BILLING_CHANNEL_KEY`, TossPayments MID). `BillingProfile` stores payment methods; `Subscription` + `SubscriptionPlan` drive recurring billing; renewals are handled by the scheduler above.

**Database.** MySQL (PyMySQL) on AWS RDS, `utf8mb4` everywhere (there is explicit charset-repair machinery because Korean text corruption has been an issue). Engine options in `config.py` are tuned for RDS (pool recycle 120s, pre-ping). Flask-Migrate is configured, but there is no committed `migrations/` folder — schema is bootstrapped via the `init_*.py` scripts and `sql.sql`.

**Auth/access model.** Users self-register but need `approval_status == 'approved'` (admin-gated, optionally via invite code / business-card upload) plus `is_email_verified`. Admins are flagged by `is_admin`. Optional `BASE_DOMAIN` + `FORCE_WWW_REDIRECT` config drives a 301 www-redirect and shared cookie domain across www/non-www.
