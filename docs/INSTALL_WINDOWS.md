# Windows 11 installation and verification guide

> **Honesty note.** I built and tested this project on Linux (Python 3.13). I could not run Windows 11 here, so the commands below are the standard Windows equivalents and the "expected output" blocks show what you should *typically* see. Your version numbers and paths will differ. After every command there is a **Verify** line: do not continue until it passes.

Use **PowerShell** for every command (Start menu → type `PowerShell` → open *Windows PowerShell*). `PS C:\...>` below is the prompt, not part of the command.

---

## Step 1 - Install Python

1. Open <https://www.python.org/downloads/windows/> and download **Python 3.12.x (64-bit installer)**. Any version from 3.11 to 3.13 works (CrewAI needs `<3.14`); 3.12 is the safest choice.
2. Run the installer. **Tick "Add python.exe to PATH"** on the first screen, then *Install Now*.

## Step 2 - Verify Python

Run anywhere:
```powershell
python --version
```
*What it does:* asks Python for its version. *Expected:* `Python 3.12.x`.
**If you see** `'python' is not recognized` → the PATH box was not ticked. Re-run the installer, choose *Modify*, tick *Add Python to environment variables*, then open a **new** PowerShell window. If the Microsoft Store opens instead, turn off *Settings → Apps → Advanced app settings → App execution aliases → python.exe*.

```powershell
pip --version
```
*Expected:* `pip 2x.x from C:\Users\<you>\AppData\Local\Programs\Python\Python312\Lib\site-packages\pip (python 3.12)`.

## Step 3 - Install VS Code

Download from <https://code.visualstudio.com/>, install with defaults. **Verify:** `code --version` prints a version (open a new PowerShell first). Then install the *Python* extension from the Extensions tab (Ctrl+Shift+X).

## Step 4 - Create the project directory

Download/clone this repository, or create the folder yourself:
```powershell
cd $HOME\Documents
mkdir startup-accelerator-ai
cd startup-accelerator-ai
```
*What it does:* goes to Documents, creates the project folder, enters it. **Verify:** `pwd` shows `...\Documents\startup-accelerator-ai`.
If you downloaded the project as a ZIP, extract it so that `app.py` sits directly inside this folder, then run `dir` and confirm you see `app.py`, `requirements.txt` and the `agents` folder.

Open it in VS Code: `code .`

## Step 5 - Create the virtual environment

Run **inside the project folder**:
```powershell
python -m venv .venv
```
*What it does:* creates a private Python environment in `.venv` so this project's packages do not affect other projects. *Expected:* no output (takes ~10 seconds). **Verify:** `dir .venv` shows `Scripts`, `Lib`, `pyvenv.cfg`.

## Step 6 - Activate it

```powershell
.\.venv\Scripts\Activate.ps1
```
*Expected:* the prompt starts with `(.venv)`.
**If you see** `running scripts is disabled on this system`, run once:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```
answer `Y`, then activate again. (Alternative without changing policy: use `cmd` and run `.venv\Scripts\activate.bat`.)
**Verify:** `where.exe python` — the first line must end with `.venv\Scripts\python.exe`.

## Step 7 - Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```
*What it does:* installs CrewAI, ChromaDB, Streamlit, Plotly, Pydantic, ReportLab, python-docx, pytest and their dependencies (several hundred MB, 3-10 minutes).
*Expected ending:* `Successfully installed ... crewai-1.15.54 chromadb-1.5.9 streamlit-1.68.0 ...`.
**Verify:**
```powershell
pip check
python -c "import crewai, chromadb, streamlit, plotly, pydantic; print('imports OK')"
```
*Expected:* `No broken requirements found.` and `imports OK`.
**Common errors**
- `Microsoft Visual C++ 14.0 or greater is required` → install *Build Tools for Visual Studio* ("Desktop development with C++"), then re-run the install.
- Timeouts / SSL errors → retry; on a corporate network set `pip install --proxy http://user:pass@host:port ...`.
- Wrong Python picked up → re-check Step 6 (`(.venv)` prefix).

## Step 8 - Configure credentials

```powershell
copy .env.example .env
code .env
```
- **Free, no key (default):** leave `LLM_PROVIDER=offline`. The deterministic demo LLM runs the whole workflow; there is no live market research in this mode.
- **Real LLM (optional, may cost money):** set `LLM_PROVIDER` to `openai`, `gemini`, `anthropic`, `groq` or `ollama` and fill in the matching key. Provider free tiers and model names change often - check the provider's current documentation and set `LLM_MODEL` if the default is retired. `ollama` is free and local but needs Ollama installed.
- **Never commit `.env`** (it is already in `.gitignore`).

## Step 9 - Check the source files

```powershell
dir
dir agents, tasks, orchestration, memory, monitoring, reports, models, utils, tests
```
*Verify:* each folder lists the `.py` files shown in the README structure. (They are already included in this repository; if you retype files by hand, filenames must match exactly.)

## Step 10 - Configure ChromaDB

No separate installation is needed. ChromaDB runs inside Python and creates `data\chroma` automatically on the first run. **Verify:**
```powershell
python -c "from memory.vector_store import VectorMemory; m=VectorMemory(); print(m.stats())"
```
*Expected:* `{'total_chunks': 0, 'by_type': {}, 'startups': 0, 'embedding_backend': 'hash', 'persist_dir': '...\\data\\chroma'}` and the folder `data\chroma` now exists.

## Step 11 - Run the Streamlit application

```powershell
streamlit run app.py
```
*What it does:* starts a local web server and opens <http://localhost:8501>. If Streamlit asks for an email on first run, press Enter to skip.
*Expected:* `You can now view your Streamlit app in your browser.  Local URL: http://localhost:8501`.
**Verify:** the page titled *Startup Accelerator AI - Multi-Agent Workflow Planner* appears with 10 pages in the sidebar.
**If you see** `streamlit is not recognized` → the venv is not active (Step 6). **If port 8501 is busy** → `streamlit run app.py --server.port 8502`.
Stop the server with Ctrl+C.

## Step 12 - Test all three agents (+ reviewer)

Open a **second** PowerShell, activate the venv again (Step 6), and run:
```powershell
python -m pytest tests/test_agents.py -v
```
*Expected:* all tests `PASSED` (`... passed in X s`). They cover the Research Agent (no invented statistics), Funding Advisor (catalog-only URLs), Pitch Coach (15 slides in order) and the reviewer rubric.

## Step 13 - Test agent collaboration

```powershell
python run_demo.py
```
*Expected output (abridged):*
```
LLM provider: offline | threshold 80 | max refinements 2
  >> Research Agent: market_research (attempt 1)
  >> Funding Advisor: funding_recommendations (attempt 1)
  >> Pitch Coach: pitch_deck_draft (attempt 1)
  >> Quality Review Agent: quality_review (attempt 1)
  >> Pitch Coach: pitch_deck_refinement_1 (attempt 1)
  >> Quality Review Agent: quality_review_after_refinement_1 (attempt 1)
Status   : completed
  original draft   deck v1  score  74.5  passed=False
  refinement 1     deck v2  score 100.0  passed=True
Handoffs:
  Research Agent -> Funding Advisor: ResearchReport
  Funding Advisor -> Pitch Coach: FundingReport
  ...
```
(Timestamps and workflow IDs differ.) **Verify:** `Status: completed` and the handoff list. You can also type your own domain: `python run_demo.py --industry fintech`.

## Step 14 - Test the feedback loop

In the app: *Create Startup Profile* → **Load sample startup** → **Validate and run** → *Pitch Deck Generator* → tab **Original vs refined**. **Verify:** original score 74.5 (below 80), refined score above 80, "Refinements used 1 / 2".
Automated: `python -m pytest tests/test_workflow.py -k "feedback or capped" -v` (includes a test where the Pitch Coach never improves and the loop stops at exactly 2 refinements).

## Step 15 - Test memory persistence

```powershell
python -m pytest tests/test_memory.py -v
```
Manual check: run a workflow, **stop** Streamlit (Ctrl+C), start it again, open *Memory Management*. **Verify:** the chunk count is unchanged (data survived the restart) and searching returns results for the startup you ran.

## Step 16 - Test report generation

*Reports and Downloads* page → download **PDF** and **DOCX** for each report type and open them. Automated:
```powershell
python -m pytest tests/test_workflow.py -k reports -v
```

## Step 17 - Verify everything

```powershell
python -m pytest -q
```
*Expected:* `54 passed in ~10s` (the number may change if you add tests). Do not trust "it ran without errors" alone: open each page of the app and check the table in the README's *Verification checklist*.

---

## Capturing your own screenshots on Windows

The screenshots in `docs/screenshots/` were captured on Linux from the real running app. For your submission you may want Windows captures. Use **Win + Shift + S**, save as the filename listed in `docs/SCREENSHOTS.md`, into `docs\screenshots\`. Capture each terminal step (folder structure in VS Code Explorer, `python --version`, `pip install` ending, `streamlit run` output) and each app page.

## Troubleshooting quick table

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'crewai'` | venv not active, or install incomplete: activate, `pip install -r requirements.txt` |
| `RuntimeError: OPENAI_API_KEY is not set` | you chose a real provider without a key: add the key or set `LLM_PROVIDER=offline` |
| Streamlit page blank / stuck "Running" | check the PowerShell window for a traceback; fix; refresh the browser |
| `sqlite3`/Chroma errors after crashing | close all Python processes; delete `data\chroma` (memory resets) |
| Antivirus quarantines files in `.venv` | add the project folder to exclusions and reinstall |
| Very slow first run with `EMBEDDING_BACKEND=default` | one-time ~80 MB model download; use `hash` for offline |

## Findings from a real Windows 11 install (Python 3.12.10)

- Use `py -3.12 -m venv .venv` from inside the project folder (CrewAI needs Python below 3.14). Check `pwd` first: a venv created in `C:\Windows\system32` is the wrong place.
- If activation is blocked: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.
- Live Gemini needs `crewai[google-genai]` (already in `requirements.txt`) and a model your key can use. `gemini-2.5-flash-lite` returned a 404 for a new key; `LLM_MODEL=gemini/gemini-3.5-flash-lite` worked and is now the repo default.
- Put the key only in `.env` (never in the terminal command line, a screenshot or chat). `.env` is git-ignored.
- Silence CrewAI's first-run trace prompt (about 25 s): `$env:CREWAI_TRACING_ENABLED = "false"`.
- Keyless web search is flaky: on the test machine only the `yahoo` backend returned usable links. The workflow continues and reports when no sources were obtained.
