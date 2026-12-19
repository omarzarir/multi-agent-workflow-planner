# Screenshots and captions

**Provenance.** Files marked *Browser* are real screenshots of the running Streamlit app (Chrome, 1440×900) taken after real workflow runs on sample data. Files marked *Terminal image* are real command output (copied from the actual run) rendered to a PNG, because no GUI terminal was available - they are **not** Windows captures. Nothing here is a mock-up. To recapture on Windows see the end of `INSTALL_WINDOWS.md`.

| # | File | Type | What it demonstrates |
|---|---|---|---|
| 1 | `01_project_folder_structure.png` | Terminal image | repository layout |
| 2 | `02_python_environment.png` | Terminal image | Python version, venv interpreter, installed key packages |
| 3 | `03_dependency_installation.png` | Terminal image | `pip install -r requirements.txt` (all satisfied) and `pip check` |
| 4 | `04_application_startup.png` | Terminal image | `streamlit run app.py` startup log |
| 5 | `05_streamlit_dashboard.png` | Browser | dashboard on first load |
| 6 | `06_startup_profile_form_sample_loaded.png` | Browser | startup profile form with the sample (KrishiLink) loaded |
| 7 | `07_workflow_run_agent_progress_and_result.png` | Browser | agent-by-agent progress and the success result after running from the UI |
| 8 | `08_research_agent_output.png` | Browser | Research Agent output incl. honest data status and limitations |
| 9 | `09_funding_advisor_output.png` | Browser | Funding Advisor table with `catalog_unverified` / `illustrative` status |
| 10 | `10_pitch_coach_final_deck.png` | Browser | final 15-slide deck with the score cards |
| 11 | `11_quality_review_scores_and_issues.png` | Browser | per-criterion scores and issues for original and refined deck |
| 12 | `12_feedback_original_vs_refined.png` | Browser | feedback loop: score 74.5 → 100.0, per-slide change table |
| 13 | `13_agent_activity_monitor_handoffs_logs.png` | Browser | structured event log, execution timeline, handoff sankey |
| 14 | `14_chromadb_memory_management.png` | Browser | ChromaDB stats and per-startup semantic search |
| 15 | `15_workflow_visualisation_trace.png` | Browser | workflow flow, score progression, timeline, narrated trace |
| 16 | `16_dashboard_after_runs.png` | Browser | KPIs, agent performance metrics, latest workflow activity |
| 17 | `17_reports_and_downloads_page.png` | Browser | PDF/DOCX download buttons for five reports |
| 18 | `18_about_project.png` | Browser | About page with honesty notes |
| 19 | `19_responsive_mobile_view.png` | Browser | 420px-wide viewport (responsive check) |
| 20 | `20_cli_demo_run.png` | Terminal image | `python run_demo.py` result and handoffs |
| 21 | `21_pytest_results.png` | Terminal image | `pytest -v` output (54 passed) |
| 22 | `22_pdf_export_pitch_deck_page1.png` | Rendered page | first page of the generated PDF pitch-deck report |
| 23 | `23_docx_export_pitch_deck_page1.png` | Rendered page | first page of the generated DOCX (converted with LibreOffice for viewing) |

Where each goes in the final report: items 1-4 → "Installation"; 5-7 → "Application walkthrough"; 8-12 → "Agent outputs and feedback loop"; 13-16 → "Traceability and memory"; 17, 22, 23 → "Reports"; 20-21 → "Testing".
