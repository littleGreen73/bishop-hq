# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary user: the project owner, using the local dashboard to organize personal work, tasks, calendar, email, knowledge and focus. This is inferred from the repository documentation because the user could not answer the product interview in this turn.

## Product Purpose

Madre CG is a local-first personal command centre. Success means the user can see current work and personal priorities together, decide what to do next, and record focus and notes without presenting demo data as real.

## Positioning

The dashboard combines Markdown knowledge vaults with a local server and private state in one personal workspace; external services are optional rather than required for the core interface.

## Operating Context

The app is served locally by the Python package `mother_hq`; its primary interface is `index.html`. The user can also open the HTML without a server, in which case data is illustrative and labeled.

## Capabilities and Constraints

- The interface is Spanish-language and dark-only.
- It has a dock, five original accent colors, and a focus hub with Pomodoro, Notes and a notes mind map.
- The app supports a demo mode and an optional Telegram bot.
- Custom accent selection is a browser-local preference, not project data synchronized by the server.
- These product facts are inferred from the implementation and project documentation because the user could not answer the product interview in this turn.

## Brand Commitments

The visible product name is Madre CG. The interface remains dark-only; current work should preserve the existing Graphite Data visual system and Spanish copy.

## Evidence on Hand

The runnable implementation is in `index.html` and `mother_hq/`. The project includes `README.md`, `GUIA-PILOTO.md`, `TRASPASO.md` and the test suite under `tests/`. No external testimonials or benchmark claims are established.

## Product Principles

- Keep personal data local-first.
- Make demo and disconnected states explicit.
- Preserve the user's control over actions and configuration.
- Keep core organization usable without external services.
