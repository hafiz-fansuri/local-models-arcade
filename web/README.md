# Hosted Arcade

This is the separate browser edition of Local Models. It uses Vercel Functions, a dedicated Neon Postgres database and the OpenRouter free-model router. It starts with fresh data and uses one private access code for the owner's workspace. Chat history and metrics persist in Postgres.

The app supports chat, code help, text and image attachments, and downloadable note or project files. The browser edition does not write directly to your Windows vault or project workspace. Text excerpts and image content are sent to the hosted model when you submit. The database stores prompts and replies, not raw attachments. Daily inference is capped at 40 requests per UTC date.

Set these production environment variables in Vercel:

- `ARCADE_ACCESS_CODE`: a cryptographically random secret with at least 32 characters. Keep it out of Git and project uploads.
- `DATABASE_URL` or `POSTGRES_URL`: the connection string for a new dedicated Neon database.
- `OPENROUTER_API_KEY`: optional. When unset, sign in to the app and use **Connect OpenRouter** to authorize a key. The key is stored encrypted server-side, with a key derived from the private app access code.

Requests use `openrouter/free` without paid-model fallback. Free models are rate-limited. This version's OAuth callback points at `https://local-models-arcade.vercel.app`. Update `publicOrigin` in `lib/provider.js` before using OAuth on a different production domain.

Run `npm ci` and `npm test` from this directory. Deploy this directory as the Vercel project root.
