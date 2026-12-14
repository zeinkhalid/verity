"""Tests for multimodal ingestion: PPTX, DOCX, CSV, audio/video/image transcription, and YouTube/URL import."""

from __future__ import annotations

import io
from pathlib import Path

import docx
import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from app.config import Settings
from app.ingestion.multimodal import extract_web_article, extract_youtube_video_id
from app.main import create_app
from app.models import SourceType
from app.storage.vector_store import HashEmbedder
from app.verification.nli import build_nli_scorer


def _make_pptx_bytes() -> bytes:
    prs = Presentation()
    layout = prs.slide_layouts[1]
    slide1 = prs.slides.add_slide(layout)
    slide1.shapes.title.text = "Sleep Architecture"
    slide1.placeholders[1].text = "REM sleep occurs in 90-minute cycles throughout the night."
    notes_slide = slide1.notes_slide
    notes_slide.notes_text_frame.text = "Emphasize that slow-wave sleep dominates the first half of the night."

    slide2 = prs.slides.add_slide(layout)
    slide2.shapes.title.text = "Memory Consolidation"
    slide2.placeholders[1].text = "Hippocampal replay transfers declarative memories to the neocortex."

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    document = docx.Document()
    document.add_heading("Neural Plasticity Study Guide", level=1)
    document.add_paragraph(
        "Long-term potentiation strengthens synaptic connections between repeatedly co-activated neurons."
    )
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Region"
    table.cell(0, 1).text = "Role"
    table.cell(1, 0).text = "Hippocampus"
    table.cell(1, 1).text = "Episodic encoding"

    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _make_authed_client(tmp_path: Path) -> tuple[TestClient, dict[str, str], str]:
    def fake_transcriber(filename: str, content_bytes: bytes, source_type: SourceType) -> str:
        assert len(content_bytes) > 0
        if source_type == SourceType.VIDEO:
            return (
                "[00:00] Welcome to Lecture 6 on circadian rhythms.\n\n"
                "[00:45] [Slide] The suprachiasmatic nucleus regulates melatonin release in darkness."
            )
        if source_type == SourceType.AUDIO:
            return (
                "[00:00] Today we review adenosine buildup during prolonged wakefulness.\n\n"
                "[01:10] Caffeine blocks adenosine A2A receptors temporarily without clearing sleep debt."
            )
        return (
            "# Whiteboard Diagram — Synaptic Pruning\n\n"
            "Unused neural pathways are eliminated during deep slow-wave sleep."
        )

    def fake_url_extractor(url: str, title: str | None) -> tuple[SourceType, str, str]:
        if extract_youtube_video_id(url):
            return (
                SourceType.YOUTUBE,
                title or "Stanford Sleep Lecture",
                "[00:00] Sleep spindles during NREM stage 2 consolidate motor skills.",
            )
        return (
            SourceType.WEB,
            title or "Circadian Biology Article",
            "Morning sunlight anchors the circadian clock via melanopsin retinal ganglion cells.",
        )

    cfg = Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "multimodal.db",
        embedding_backend="hash",
        nli_backend="heuristic",
        google_client_id="",
    )
    app = create_app(
        config=cfg,
        embedder=HashEmbedder(),
        nli_scorer=build_nli_scorer(backend="heuristic"),
        auth_secret="test-multimodal-secret",
        media_transcriber=fake_transcriber,
        url_extractor=fake_url_extractor,
    )
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={"name": "Student", "email": "multi@uni.edu", "password": "password123"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    ws_id = client.get("/api/workspaces", headers=headers).json()[0]["workspace_id"]
    return client, headers, ws_id


def test_pptx_docx_csv_upload_preserves_exact_offsets(tmp_path: Path) -> None:
    client, headers, ws_id = _make_authed_client(tmp_path)

    # 1. PowerPoint (.pptx) with slides + speaker notes
    pptx_resp = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=headers,
        files={
            "file": (
                "Lecture_05.pptx",
                _make_pptx_bytes(),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
    )
    assert pptx_resp.status_code == 201, pptx_resp.text
    pptx_summary = pptx_resp.json()["document"]
    assert pptx_summary["source_type"] == "pptx"

    pptx_doc = client.get(f"/api/documents/{pptx_summary['doc_id']}", headers=headers).json()
    assert "Slide 1 — Sleep Architecture" in pptx_doc["canonical_text"]
    assert "Speaker Notes:" in pptx_doc["canonical_text"]
    assert "Slide 2 — Memory Consolidation" in pptx_doc["canonical_text"]

    pptx_chunks = client.get(
        f"/api/documents/{pptx_summary['doc_id']}/chunks", headers=headers
    ).json()
    assert len(pptx_chunks) >= 1
    for chk in pptx_chunks:
        assert pptx_doc["canonical_text"][chk["start_char"] : chk["end_char"]] == chk["text"]

    # 2. Word (.docx) with heading, paragraph, and table
    docx_resp = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=headers,
        files={
            "file": (
                "StudyGuide.docx",
                _make_docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_resp.status_code == 201, docx_resp.text
    docx_summary = docx_resp.json()["document"]
    assert docx_summary["source_type"] == "docx"
    docx_doc = client.get(f"/api/documents/{docx_summary['doc_id']}", headers=headers).json()
    assert "Long-term potentiation" in docx_doc["canonical_text"]
    assert "Hippocampus | Episodic encoding" in docx_doc["canonical_text"]

    # 3. CSV lab data
    csv_resp = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=headers,
        files={"file": ("lab_results.csv", b"Group,RecallScore\nRested,92%\nDeprived,54%\n", "text/csv")},
    )
    assert csv_resp.status_code == 201, csv_resp.text
    assert csv_resp.json()["document"]["source_type"] == "csv"


def test_audio_video_image_and_youtube_url_ingestion(tmp_path: Path) -> None:
    client, headers, ws_id = _make_authed_client(tmp_path)

    # Video (.mp4)
    vid = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=headers,
        files={"file": ("lecture6.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4")},
    )
    assert vid.status_code == 201, vid.text
    assert vid.json()["document"]["source_type"] == "video"
    vid_doc = client.get(
        f"/api/documents/{vid.json()['document']['doc_id']}", headers=headers
    ).json()
    assert "[00:45]" in vid_doc["canonical_text"]
    assert "suprachiasmatic nucleus" in vid_doc["canonical_text"]

    # Audio (.mp3)
    aud = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=headers,
        files={"file": ("recording.mp3", b"ID3\x03\x00\x00", "audio/mpeg")},
    )
    assert aud.status_code == 201, aud.text
    assert aud.json()["document"]["source_type"] == "audio"

    # Whiteboard Photo (.png)
    img = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        headers=headers,
        files={"file": ("whiteboard.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert img.status_code == 201, img.text
    assert img.json()["document"]["source_type"] == "image"

    # YouTube lecture link
    yt = client.post(
        f"/api/workspaces/{ws_id}/documents/url",
        headers=headers,
        json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
    )
    assert yt.status_code == 201, yt.text
    assert yt.json()["document"]["source_type"] == "youtube"
    assert yt.json()["document"]["title"] == "Stanford Sleep Lecture"

    # Web article link
    web = client.post(
        f"/api/workspaces/{ws_id}/documents/url",
        headers=headers,
        json={"url": "https://example.edu/circadian-notes"},
    )
    assert web.status_code == 201, web.text
    assert web.json()["document"]["source_type"] == "web"


def test_youtube_id_parsing_and_ssrf_guard() -> None:
    assert extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ?t=42") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://en.wikipedia.org/wiki/Sleep") is None

    with pytest.raises(ValueError, match="not allowed"):
        extract_web_article("http://localhost:8000/health")
    with pytest.raises(ValueError, match="not allowed"):
        extract_web_article("http://127.0.0.1:8000/health")
