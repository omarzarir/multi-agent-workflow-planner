"""Integration tests: sequential collaboration, shared context, feedback loop, errors, reports."""
import io
import json

import pytest
from docx import Document

from agents import offline_content as oc
from agents.llm import OfflineDemoLLM
from memory.vector_store import VectorMemory
from models.schemas import REQUIRED_SLIDE_TITLES
from monitoring.logger import list_workflows, load_events
from orchestration.workflow import WorkflowOrchestrator, load_results
from reports.builder import REPORT_TYPES
from reports.docx_generator import generate_docx
from reports.pdf_generator import generate_pdf
from utils.config import get_settings


@pytest.fixture
def result(sample_profile):
    return WorkflowOrchestrator(memory=VectorMemory()).run(sample_profile)


def test_full_workflow_completes_with_feedback_loop(result):
    assert result.status == "completed"
    assert 1 <= result.refinement_count <= 2
    assert result.versions[0].review.passed is False            # original draft was rejected
    assert result.final_review.passed and result.final_review.overall > result.original.review.overall
    assert [s.agent for s in result.stages][:4] == ["Research Agent", "Funding Advisor", "Pitch Coach", "Quality Review Agent"]
    assert all(s.status == "success" for s in result.stages)
    assert [s.title for s in result.final_deck.slides] == REQUIRED_SLIDE_TITLES
    assert result.final_deck.version == result.refinement_count + 1


def test_agents_exchange_real_outputs(result):
    """The Pitch Coach's draft must contain content that came from the Research and Funding outputs."""
    draft = result.original.deck
    comp_slide = " ".join(draft.slides[6].key_points)
    assert any(c.category in comp_slide for c in result.research.competitors[:2])
    assert any(o.name in " ".join(draft.slides[14].key_points) for o in result.funding.opportunities)
    refined_text = json.dumps(result.final_deck.model_dump())
    assert result.funding.opportunities[0].name in refined_text or "unverified" in refined_text


def test_logging_captures_handoffs_feedback_memory(result):
    ev = load_events(result.workflow_id, logs_dir=get_settings().logs_dir)
    kinds = {e["event_type"] for e in ev}
    assert {"workflow_started", "task_started", "task_completed", "handoff", "feedback",
            "memory_store", "memory_retrieval", "workflow_completed"} <= kinds
    hand = [(e["from_agent"], e["to_agent"]) for e in ev if e["event_type"] == "handoff"]
    assert ("Research Agent", "Funding Advisor") in hand and ("Funding Advisor", "Pitch Coach") in hand
    assert ("Quality Review Agent", "Pitch Coach") in hand
    done = [e for e in ev if e["event_type"] == "task_completed"]
    assert all({"agent", "task", "started_at", "ended_at", "input_summary", "output_summary"} <= set(e) for e in done)
    assert list_workflows(get_settings().logs_dir)[0]["workflow_id"] == result.workflow_id


def test_results_persist_to_disk(result):
    assert result.workflow_id in [r.workflow_id for r in load_results()]


def test_memory_written_for_all_artifacts_and_isolated(sample_profile, other_profile):
    mem = VectorMemory()
    orch = WorkflowOrchestrator(memory=mem)
    a = orch.run(sample_profile)
    b = orch.run(other_profile)
    types = {r["metadata"]["doc_type"] for r in mem.get_all(sample_profile.startup_id)}
    assert {"profile", "research", "funding", "pitch", "review"} <= types
    for row in mem.get_all(other_profile.startup_id):
        assert "KrishiLink" not in row["text"] and "Assam" not in row["text"]
    assert a.startup.startup_id != b.startup.startup_id


def test_second_run_retrieves_prior_memory(sample_profile):
    mem = VectorMemory()
    orch = WorkflowOrchestrator(memory=mem)
    orch.run(sample_profile)
    second = orch.run(sample_profile)
    ev = load_events(second.workflow_id, logs_dir=get_settings().logs_dir)
    first_retrieval = [e for e in ev if e["event_type"] == "memory_retrieval"][0]
    assert first_retrieval["returned"] >= 1
    assert any("memory" in l.lower() for l in second.research.limitations)


def test_refinement_loop_is_capped_at_two(sample_profile, monkeypatch):
    def lazy_refine(deck, review, p, r, f, attempt):            # a Pitch Coach that never improves
        d = deck.model_copy(deep=True)
        d.version += 1
        return d
    monkeypatch.setattr(oc, "refine_deck", lazy_refine)
    res = WorkflowOrchestrator(memory=VectorMemory()).run(sample_profile)
    assert res.refinement_count == 2 and len(res.versions) == 3
    assert res.status == "completed_below_threshold" and not res.final_review.passed


def test_research_failure_degrades_gracefully(sample_profile, monkeypatch):
    real = oc.make_research
    calls = {"n": 0}

    class FlakyLLM(OfflineDemoLLM):
        def call(self, messages, *a, **k):
            text = messages if isinstance(messages, str) else "\n".join(str(m.get("content")) for m in messages)
            if "TASK_ID: research" in text:
                raise RuntimeError("simulated provider outage")
            return super().call(messages, *a, **k)
    res = WorkflowOrchestrator(memory=VectorMemory(), llm=FlakyLLM()).run(sample_profile)
    assert res.stages[0].status == "fallback" and "FALLBACK" in res.research.data_status
    assert res.status in ("completed", "completed_below_threshold") and res.final_deck is not None
    ev = load_events(res.workflow_id, logs_dir=get_settings().logs_dir)
    assert any(e["event_type"] == "task_failed" for e in ev) and any(e["event_type"] == "error" for e in ev)


def test_pitch_failure_marks_workflow_failed_without_crashing(sample_profile):
    class BrokenPitch(OfflineDemoLLM):
        def call(self, messages, *a, **k):
            text = messages if isinstance(messages, str) else "\n".join(str(m.get("content")) for m in messages)
            if "TASK_ID: pitch_draft" in text:
                return "this is not json"
            return super().call(messages, *a, **k)
    res = WorkflowOrchestrator(memory=VectorMemory(), llm=BrokenPitch()).run(sample_profile)
    assert res.status == "failed" and res.errors and res.research is not None and res.final_deck is None


@pytest.mark.parametrize("kind", list(REPORT_TYPES))
def test_reports_generate_pdf_and_docx(result, kind):
    ev = load_events(result.workflow_id, logs_dir=get_settings().logs_dir)
    pdf = generate_pdf(kind, result, ev)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 2000
    doc = Document(io.BytesIO(generate_docx(kind, result, ev)))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert result.startup.name in " ".join(c.text for t in doc.tables for r in t.rows for c in r.cells) + text
    assert "Generated:" in text and "References" in text


def test_unknown_report_type_rejected(result):
    with pytest.raises(ValueError):
        generate_pdf("nonsense", result)


def test_startup_id_is_stable_for_same_startup_and_distinct_otherwise(sample_profile, other_profile):
    from models.schemas import StartupProfile
    again = StartupProfile(**json.loads(sample_profile.model_dump_json(exclude={"startup_id", "created_at"})))
    assert again.startup_id == sample_profile.startup_id            # memory continuity across runs
    assert other_profile.startup_id != sample_profile.startup_id    # isolation between startups


def test_funding_failure_degrades_to_catalog_match(sample_profile):
    class NoFunding(OfflineDemoLLM):
        def call(self, messages, *a, **k):
            text = messages if isinstance(messages, str) else "\n".join(str(m.get("content")) for m in messages)
            if "TASK_ID: funding" in text:
                raise RuntimeError("simulated outage")
            return super().call(messages, *a, **k)
    res = WorkflowOrchestrator(memory=VectorMemory(), llm=NoFunding()).run(sample_profile)
    assert res.stages[1].status == "fallback" and res.final_deck is not None
    assert any("FALLBACK" in n for n in res.funding.notes)
