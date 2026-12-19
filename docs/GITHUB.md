# Publishing to GitHub

**Status: nothing has been uploaded to GitHub.** I prepared the repository locally only; you run the commands below with your own account.

Repository name: `multi-agent-workflow-planner`

## Before you push - secrets check
```powershell
git status
git check-ignore -v .env
```
`.env` must be reported as ignored. Never commit API keys, `.env`, `data/chroma/`, `data/logs/` or `.venv/` (all already in `.gitignore`).

## 1. Create the empty repository on GitHub
On github.com → **New repository** → name `multi-agent-workflow-planner` → leave "Add README / .gitignore / licence" **unticked** (the project already has them) → **Create repository**. Copy the HTTPS URL it shows.

## 2. Initialise, commit, connect, push
Run in the project folder (the one containing `app.py`):
```powershell
git init
git branch -M main
git config user.name  "Syed Omar Zarir"
git config user.email "omar.zarir@gmail.com"
git add .
git status                      # review the list: no .env, no .venv, no data/chroma
git commit -m "Multi-agent workflow planner for a startup accelerator (CrewAI, ChromaDB, Streamlit)"
git remote add origin https://github.com/<YOUR-USERNAME>/multi-agent-workflow-planner.git
git push -u origin main
```
*Expected:* `Writing objects: 100% ... To https://github.com/<you>/multi-agent-workflow-planner.git  * [new branch] main -> main`. GitHub will ask you to sign in (browser or a Personal Access Token). **Verify:** refresh the repo page; the README renders with diagrams and screenshots.

Common errors: `remote origin already exists` → `git remote set-url origin <URL>`; `rejected ... fetch first` → you ticked "Add README" on GitHub: `git pull origin main --allow-unrelated-histories`, resolve, push; `Authentication failed` → use a Personal Access Token as the password or sign in with Git Credential Manager.

## Recommended repository description
> Multi-agent startup accelerator planner: CrewAI Research, Funding and Pitch Coach agents with ChromaDB memory, a quality-review feedback loop, structured tracing and a Streamlit dashboard.

## Recommended topics
`crewai` `multi-agent-systems` `llm-agents` `streamlit` `chromadb` `pydantic` `plotly` `startup` `pitch-deck` `agent-orchestration` `python` `pytest`

## After publishing
Add the repository URL to your submission. Do not claim a GitHub upload until you have verified the page loads.
