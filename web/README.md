# Hosted Arcade

This is the separate browser edition of Local Models. It uses Vercel Functions, a dedicated Neon Postgres database and Qwen through Vercel AI Gateway. It starts with fresh data and uses one private access code for the owner's workspace. Chat history and metrics persist in Postgres.

The app supports chat, code help, text and image attachments, and downloadable note or project files. The browser edition does not write directly to your Windows vault or project workspace. Text excerpts and image content are sent to the hosted model when you submit. The database stores prompts and replies, not raw attachments. Daily inference is capped at 40 requests per UTC date.

Set these production environment variables in Vercel:

- `ARCADE_ACCESS_CODE`: a cryptographically random secret with at least 32 characters. Keep it out of Git and project uploads.
- `DATABASE_URL` or `POSTGRES_URL`: the connection string for a new dedicated Neon database.
- `AI_GATEWAY_API_KEY`: optional on Vercel when OIDC is enabled.

Run `npm ci` and `npm test` from this directory. Deploy this directory as the Vercel project root.
