# Local Models

Start Ollama, then open `Launch.cmd`. Select **Start** on the animated welcome screen and create a local account or sign in. Open `Monitor.cmd` and sign in with the same account to see its charts. The monitor updates every three seconds and shows up to 100 completed attempts. Use the **Animation** toggle to pause the ASCII characters during your session.

Both windows use `data/chat.sqlite3`. The first account inherits the existing unassigned conversations and metrics. Later accounts start with their own history and charts. Passwords are verified using per-account salts and scrypt hashes. The database and local Obsidian and project files remain accessible to programs with the same Windows file permissions. The login controls which account data is shown inside Local Models.

The `turns` table holds completed prompts and replies by account and model. The `activity` table tracks outcomes, latency, Ollama-reported token counts, API requests, tool executions, and recent context size. Successful turns and metrics commit together. Telemetry contains no message text. The SQLite file and its directory are excluded from Git.

## Send a message or save a file

Type a request and press **Enter** or click **Enter**. Use **Shift+Enter** to insert a newline.

- General chat follows the selected model tab.
- “Create an Obsidian note named Project ideas.md” saves a Markdown file in the vault and opens it in Obsidian.
- “Write a VS Code Python file named example.py that prints Hello” saves a source file in the workspace and opens it in VS Code.
- “Edit local-models/README.md to fix the typo in the heading” drafts an edit to that exact path and opens a diff. **Save file** applies the change. Closing the preview discards it.

File-like requests use a short structured routing call with no chat history. Ordinary questions bypass routing. File generation sends the instruction and existing file contents when editing, with a shared 6,500-character limit and a 1,536-token output cap. New files save automatically and require a free filename. An existing folder can be specified with a relative path. Edits need review, and a stale preview is rejected if the file changed before saving. The dashboard logs routing and generation counts and timing. File contents stay in the destination or edit preview rather than entering SQLite chat history.

## Attach local files

Choose **Attach File** and then ask a question or request a new file based on the attachments. Attachments stay selected for follow-up requests until you click **Clear**. The app extracts content locally and sends only a bounded excerpt to Ollama. The original file is read-only and isn't copied into the chat database. Replies can quote attached content and are saved with your chat.

You can select up to four files per request, up to 20 MB each. The app reads plain text, source code and CSV, PDF text from the first ten pages, Office Open XML documents and presentations, Excel sheets, OpenDocument files, EPUB text, common images and ZIP file listings. An image or a scanned PDF's first page uses the vision-capable chat model, with up to two images per request. Large documents and spreadsheets are excerpts. Unsupported binaries, audio and video are represented by metadata. ZIP contents are listed without extracting or running them.

PDF, Excel and image extraction use optional local packages. Install readers when needed with `python -m pip install PyMuPDF openpyxl Pillow`.

The monitor charts latency and token use across the latest 24 attempts, plus the mix of chat, file drafts and failures across the latest 100. Charts and the request table read the existing SQLite metrics.

## State transitions

| Area | Transitions | Behavior |
|---|---|---|
| Entry | Welcome → sign in or create account → signed in | Both windows use the same local credentials. Sign out returns to the welcome screen. |
| Desktop | Ready → generating → ready, review, or failed | One worker per window. Generation and review lock model selection, attachments and submission. A failed history read keeps the draft available for retry. |
| Model selection | Chat ↔ Coding while idle | The selected model determines the transcript, inference target, and whether the local clock is available. |
| Inference | Request → final answer, tool round, or failure | Only valid local-clock calls execute. The app allows three requests per submission and skips tool execution on the last round. |
| Persistence | Inference → SQLite commit or failure | A database write failure displays the generated reply as unsaved. |
| File requests | Route → generate → auto-save or review | New paths save automatically. An explicit filename takes priority over the model suggestion. Existing files need diff approval, and a change detected after preview blocks the save. |
| Review | Waiting → save, discard, or remain in review | Closing the review discards it. Save failure leaves the review visible and leaves the original file intact when the stale-file check blocks the write. |
| Attachments | Empty → selected → extracted → readable context or metadata | Extraction is bounded. A visible selection persists until Clear or sign-out. Image context switches to the vision-capable model. |
| Window exit | Idle → closed | A close request during generation or review leaves the window open to finish the action. |
| Dashboard | Awaiting data → reporting or read error | Refresh retries automatically. The monitor opens SQLite read-only. |
| Companion | Idle → working, review, or attention | The character follows request state and the active inference model. Animation can pause independently. |

## Context and token use

The app sends up to four recent complete turns within the combined 6,500-character input budget. Older turns stay in SQLite and remain visible. The character budget approximates model tokens. Both models use a 4,096-token context and a 768-token response cap. The model stays loaded for up to 30 seconds between requests. A tool follow-up sends context again, and the monitor sums Ollama's reported counts across those requests.

Gmail MCP remains an external integration described in the Obsidian research note. The desktop chat currently exposes the local clock.

Run the checks with `python -B -m unittest discover -s local-models` from the workspace root.

## Deployment

The launchers run a Windows Tkinter desktop app. Its Ollama endpoint, SQLite database, and file integrations are on the device. A Vercel deployment would require a separate browser frontend and a choice of a local companion or hosted backend and durable storage. The current release runs locally with the included launchers.
