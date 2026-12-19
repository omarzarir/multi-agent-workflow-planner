"""ChromaDB memory: storage, retrieval, persistence, isolation, chunking."""
import pytest

from memory.retrieval import ContextRetriever
from memory.vector_store import VectorMemory, chunk_text
from monitoring.logger import WorkflowLogger, load_events
from utils.config import get_settings


def test_store_and_retrieve_relevant_chunk():
    m = VectorMemory()
    m.add_document("s1", "research", "Farmers need transparent crop price information from nearby buyers.", "w1")
    m.add_document("s1", "funding", "Accelerator programmes and grants for early-stage startups.", "w1")
    hits = m.query("s1", "crop price transparency for farmers", n_results=1)
    assert hits and hits[0]["metadata"]["doc_type"] == "research"


def test_persistence_across_instances():
    VectorMemory().add_document("s1", "pitch", "Pitch deck outline for KrishiLink.", "w1")
    again = VectorMemory()                       # a brand-new client on the same directory
    assert again.stats()["total_chunks"] == 1
    assert again.query("s1", "KrishiLink pitch")[0]["metadata"]["doc_type"] == "pitch"


def test_startup_isolation_no_leakage():
    m = VectorMemory()
    m.add_document("agri", "research", "Farmers in Assam need crop prices and buyers.", "w1")
    m.add_document("fin", "research", "Street vendors in Brazil need micro loans and wallets.", "w2")
    for h in m.query("fin", "farmers crop prices Assam", n_results=5):
        assert h["metadata"]["startup_id"] == "fin"
        assert "Assam" not in h["text"]
    assert m.query("unknown", "anything") == []
    assert {r["metadata"]["startup_id"] for r in m.get_all("agri")} == {"agri"}


def test_startup_id_required():
    m = VectorMemory()
    with pytest.raises(ValueError):
        m.add_document("", "research", "text")
    with pytest.raises(ValueError):
        m.query("  ", "q")


def test_invalid_doc_type_rejected():
    with pytest.raises(ValueError):
        VectorMemory().add_document("s", "gossip", "text")


def test_delete_only_affects_one_startup():
    m = VectorMemory()
    m.add_document("a", "research", "alpha text about farming", "w")
    m.add_document("b", "research", "beta text about loans", "w")
    assert m.delete_startup("a") >= 1
    assert m.get_all("a") == [] and len(m.get_all("b")) >= 1


def test_chunking_overlap_and_size():
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 60 for i in range(6))
    chunks = chunk_text(text, size=600, overlap=100)
    assert len(chunks) > 1 and all(len(c) <= 720 for c in chunks)
    assert chunk_text("   ") == []


def test_retrieval_event_is_logged():
    m = VectorMemory()
    m.add_document("s1", "research", "Crop price information for farmers", "w1")
    log = WorkflowLogger("wf_x", "s1", "S1", get_settings().logs_dir)
    block = ContextRetriever(m, log).context_block("s1", "farmers crop price")
    assert block.startswith("RETRIEVED MEMORY")
    ev = [e for e in load_events("wf_x", logs_dir=get_settings().logs_dir) if e["event_type"] == "memory_retrieval"]
    assert ev and ev[0]["returned"] >= 1


def test_query_deduplicates_identical_chunks_from_reruns():
    m = VectorMemory()
    for wf in ("w1", "w2", "w3"):
        m.add_document("s1", "pitch", "Raising funds for the farmer marketplace.", wf, title="Pitch deck")
    hits = m.query("s1", "farmer marketplace funds", n_results=5)
    assert len(hits) == 1
