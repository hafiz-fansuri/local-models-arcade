# Local Models Arcade

**A Windows desktop workspace for your local Ollama models.** Chat with Qwen, work with attachments, and create files for Obsidian or VS Code. A separate monitor shows latency, token use, and request outcomes. The ASCII companions animate while the models work.

![Local Models Arcade desktop chat with an ASCII companion, separate model tabs, and the Attach File button](docs/readme/chat.jpg)

## Get started

You need **Windows**, **Python 3.10+ with Tkinter**, and **Ollama** running locally. Install the exact model tags used by the app if they do not already appear in `ollama list`.

```powershell
ollama pull qwen3.5:2b-q4_K_M
ollama pull qwen2.5-coder:3b-instruct-q4_K_M
```

1. Open [Launch.cmd](Launch.cmd) and select **Start**. Create a local account or sign in.
2. Choose **Chat + tools** or **Coding**, type a message, and press **Enter**. Use **Shift+Enter** for a new line.
3. Open [Monitor.cmd](Monitor.cmd) and sign in with the same account to view request metrics.

| Tab | Ollama tag | Typical uses |
| --- | --- | --- |
| Chat + tools | `qwen3.5:2b-q4_K_M` | Summaries, note drafting, screenshots, and the local clock |
| Coding | `qwen2.5-coder:3b-instruct-q4_K_M` | Code explanations, examples, and project file drafts |

## Work with files

| Example request | Result |
| --- | --- |
| “Write a Python function to read a CSV.” | Returns code in chat. |
| “Create an Obsidian note named Project ideas.md.” | Saves a new Markdown note and opens it in Obsidian. |
| “Create a VS Code file named example.py that prints Hello.” | Saves a new file in the workspace and opens it in VS Code. |
| “Edit README.md to fix the typo in the heading.” | Shows a diff. Save applies the edit, while closing the review discards it. |

For a new file in a specific existing folder, include a relative path. Existing files need review. If the file changes after the preview was generated, the app asks you to review the new version before writing.

Use **Attach File** to add up to four files, each up to 20 MB. The app extracts bounded excerpts from text, code, CSV, PDF, Office and OpenDocument formats, and EPUB. It can attach up to two images to a request, including a scanned PDF's first page. ZIP archives provide a file listing. Unsupported binaries, audio, and video provide metadata. Use **Clear** to remove attachments before your next message.

Optional readers enable PDF, Excel, and image extraction.

```powershell
python -m pip install PyMuPDF openpyxl Pillow
```

## Request workflow

```mermaid
flowchart TD
    Start["Enter message in Local Models"] --> Intent{"Explicit file request?"}
    Intent -->|General chat| Chat["Selected Ollama model"]
    Intent -->|Write or edit a file| Route["Local model selects destination and file action"]
    Route --> Draft["Local model generates file contents"]
    Draft --> Exists{"File already exists?"}
    Exists -->|New path| Save["Save and open in Obsidian or VS Code"]
    Exists -->|Existing path| Review["Show diff and wait for confirmation"]
    Review -->|Save| Save
    Review -->|Discard| Ready["Return to chat"]
    Chat --> Store["Save reply and metrics to local SQLite"]
    Draft --> Metrics["Record inference metrics"]
    Store --> Monitor["Separate read-only monitor"]
    Metrics --> Monitor
```

## Request monitor

![Local Models Monitor showing response latency, input and output token charts, request outcomes, and a request table](docs/readme/monitor.jpg)

The monitor refreshes every three seconds. The charts show the latest 24 attempts for latency and tokens, and the latest 100 for outcomes. The request table includes model, outcome, elapsed time, tokens, API calls, tool calls, and history turns.

![Measured latency and token counts for four synthetic prompts run through the local Ollama models](docs/readme/sample-run.png)

Both screenshots use a temporary demo account. The sample charts report one run on the development laptop. Cold model loads and different prompts can change your results.

## Local storage and context

- **Accounts and chat:** SQLite stores conversations and metrics by local account in `data/chat.sqlite3`. The first account inherits unassigned history. Passwords use salted scrypt hashes. Windows file permissions still govern access to the database and saved files.
- **Attachments:** The app reads the chosen files and sends bounded content to local Ollama. Original attachments are kept outside chat history. Saved replies may include excerpts.
- **Context:** The app uses a 4,096-token model context and sends up to four recent complete turns within a 6,500-character input budget. Chat uses a 768-token response cap. File drafts use up to 1,536 output tokens.
- **Tools:** The chat model can call the device clock. Gmail MCP is a separate integration and requires further setup.

## Developer checks

Run from this README’s directory.

```powershell
python -B -m unittest discover
```

| State | Handling |
| --- | --- |
| Welcome → sign in → ready | The app and monitor use the same local credentials. Signing out returns to welcome. |
| Ready → generating → ready or failed | One worker per window. Model switching and duplicate sends stay disabled until it finishes. A failed history read leaves your draft available for retry. |
| Generating → file review | Existing-file edits enter a review state. Discard preserves the original file. Failed saves keep the preview available. |
| Inference → tool follow-up → final reply | Only valid clock calls execute. A request is limited to three model rounds. |
| Reply → SQLite commit or unsaved reply | Chat and metrics commit together. The app displays a generated reply if saving fails. |
| Monitor → update or read error | The monitor reads SQLite without changing request data and retries on the next refresh. |

The [Windows launcher](Launch.cmd) runs the Tkinter app on the same device as Ollama, the SQLite database, and your files.
