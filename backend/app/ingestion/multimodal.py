"""Multimodal document, media transcription, and URL/YouTube extraction for VERITY."""

from __future__ import annotations

import base64
import csv
import html
import io
import ipaddress
import os
import re
import socket
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse

import httpx

from app.models import SourceType

MEDIA_MIME_TYPES: dict[str, str] = {
    # Audio
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    # Video
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".mpeg": "video/mpeg",
    # Images (lecture slides, whiteboards, textbook photos)
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

MediaTranscriber = Callable[[str, bytes, SourceType], str]

_INLINE_AUDIO_LIMIT_BYTES = 15 * 1024 * 1024  # 15 MB
_GEMINI_MULTIMODAL_MODELS: tuple[str, ...] = ("gemini-4-hydrogen", "gemini-3.5-flash-lite")

_AUDIO_PROMPT = (
    "Transcribe this lecture or audio recording accurately for a student study workspace.\n"
    "Rules:\n"
    "- Include [MM:SS] timestamps at natural paragraph or topic transitions.\n"
    "- Keep technical terms, definitions, formulas, and numbers exact.\n"
    "- Remove filler stutter ('um', 'uh') while preserving the speaker's actual wording and meaning.\n"
    "- Output clean plain text / Markdown transcript only (no preamble or commentary)."
)

_VIDEO_PROMPT = (
    "Transcribe this lecture or video recording accurately for a student study workspace.\n"
    "Rules:\n"
    "- Provide a chronological transcript with [MM:SS] timestamps.\n"
    "- Include both spoken explanation and key text, definitions, or formulas shown on slides or whiteboards "
    "(mark visual slide text clearly as '[Slide]' when relevant).\n"
    "- Keep technical terms and numbers exact.\n"
    "- Output clean plain text / Markdown transcript only (no preamble or commentary)."
)

_YOUTUBE_STUDY_NOTES_PROMPT = (
    "Create comprehensive, well-structured chronological study notes from this YouTube video for a student's exam workspace.\n"
    "Rules:\n"
    "- Summarize and explain the ideas in original, clear study prose — do NOT produce a verbatim word-for-word transcript.\n"
    "- Organize chronologically with [MM:SS] section timestamps and clean section titles (use plain text headings without Markdown symbols like ##, **, *, or ---).\n"
    "- Preserve every key concept, definition, mechanism, formula, number, threshold, and comparison accurately.\n"
    "- Include important definitions or diagrams shown on slides/whiteboards.\n"
    "- Write clean plain text only — NEVER use **, __, #, or --- formatting characters (no preamble or commentary)."
)

_YOUTUBE_OUTLINE_FALLBACK_PROMPT = (
    "Summarize the main educational concepts, key takeaways, definitions, and factual points covered in this video "
    "in your own original study notes (no verbatim quotes or lyric/script reproduction). "
    "Write clean plain text with concise section titles and full sentences — NEVER use Markdown symbols like #, **, or ---."
)

_IMAGE_PROMPT = (
    "Extract all study content from this lecture slide, whiteboard photo, or textbook page.\n"
    "Rules:\n"
    "- Transcribe all visible headings, bullet points, formulas, tables, and labels accurately.\n"
    "- If there is a diagram or chart, briefly describe the labeled relationships in clear study notes.\n"
    "- Output clean plain text / Markdown only (no preamble)."
)


def extract_pptx_slides(content_bytes: bytes) -> list[tuple[int, str]]:
    """Extract per-slide text (titles, body bullets, tables, speaker notes) from a .pptx deck."""
    from pptx import Presentation

    prs = Presentation(io.BytesIO(content_bytes))
    slides_out: list[tuple[int, str]] = []

    for idx, slide in enumerate(prs.slides, start=1):
        lines: list[str] = []
        title_text = ""
        if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
            title_text = (slide.shapes.title.text or "").strip()

        heading = f"## Slide {idx}" + (f" — {title_text}" if title_text else "")
        lines.append(heading)

        for shape in slide.shapes:
            if shape == slide.shapes.title:
                continue
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = (para.text or "").strip()
                    if text:
                        lines.append(text)
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                    if any(cells):
                        lines.append(" | ".join(cells))

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = (slide.notes_slide.notes_text_frame.text or "").strip()
            if notes:
                lines.append(f"Speaker Notes: {notes}")

        # Keep slide if it has anything beyond the bare slide number heading
        if len(lines) > 1 or title_text:
            slides_out.append((idx, "\n".join(lines)))

    return slides_out


def extract_docx_text(content_bytes: bytes) -> str:
    """Extract headings, paragraphs, and tables from a .docx Word document."""
    import docx

    document = docx.Document(io.BytesIO(content_bytes))
    parts: list[str] = []

    for para in document.paragraphs:
        text = (para.text or "").strip()
        if not text:
            continue
        style_name = (para.style.name if para.style else "") or ""
        lower_style = style_name.lower()
        if lower_style.startswith("heading 1") or lower_style == "title":
            parts.append(f"# {text}")
        elif lower_style.startswith("heading 2"):
            parts.append(f"## {text}")
        elif lower_style.startswith("heading 3"):
            parts.append(f"### {text}")
        else:
            parts.append(text)

    for table in document.tables:
        table_lines: list[str] = []
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                table_lines.append(" | ".join(cells))
        if table_lines:
            parts.append("\n".join(table_lines))

    return "\n\n".join(parts)


def extract_csv_text(content_bytes: bytes) -> str:
    """Extract a CSV file into clean, searchable Markdown-friendly rows."""
    try:
        decoded = content_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = content_bytes.decode("utf-8", errors="replace")

    reader = list(csv.reader(io.StringIO(decoded)))
    rows = [[cell.strip() for cell in row] for row in reader if any(c.strip() for c in row)]
    if not rows:
        return ""

    header = rows[0]
    lines: list[str] = [" | ".join(header)]
    for row in rows[1:]:
        pairs = []
        for i, val in enumerate(row):
            if not val:
                continue
            col = header[i] if i < len(header) and header[i] else f"Col {i + 1}"
            pairs.append(f"{col}: {val}")
        if pairs:
            lines.append("; ".join(pairs))
    return "\n".join(lines)


def _require_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "Audio, video, and image transcription requires GEMINI_API_KEY in your .env file."
        )
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )


def _strip_markdown_noise(raw: str) -> str:
    """Remove noisy Markdown syntax (**, __, ###, ---) while keeping clean readable structure."""
    lines: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if re.fullmatch(r"[-*_]{3,}", stripped):
            continue
        cleaned = re.sub(r"^\s*#{1,6}\s+", "", line)
        cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)
        cleaned = re.sub(r"__(.+?)__", r"\1", cleaned)
        cleaned = re.sub(r"^\s*[*]\s+", "• ", cleaned)
        lines.append(cleaned)
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _create_multimodal_interaction(client: object, input_items: list[dict[str, str]]) -> str:
    """Run Gemini multimodal Interactions API across fallback models for resilience."""
    last_exc: Optional[Exception] = None
    for model_name in _GEMINI_MULTIMODAL_MODELS:
        try:
            interaction = client.interactions.create(  # type: ignore[attr-defined]
                model=model_name,
                input=input_items,
                store=False,
            )
            text = (getattr(interaction, "output_text", None) or "").strip()
            if text:
                return _strip_markdown_noise(text)
        except Exception as exc:
            last_exc = exc
            continue
    if last_exc is not None:
        raise last_exc
    return ""


def transcribe_media_with_gemini(
    filename: str,
    content_bytes: bytes,
    source_type: SourceType,
) -> str:
    """Transcribe audio/video or extract study notes from slide/whiteboard images via Gemini."""
    suffix = Path(filename).suffix.lower()
    mime_type = MEDIA_MIME_TYPES.get(suffix)
    if not mime_type:
        raise ValueError(f"Unsupported media file extension '{suffix}'.")

    client = _require_gemini_client()

    # Images: always inline base64
    if source_type == SourceType.IMAGE:
        b64 = base64.b64encode(content_bytes).decode("ascii")
        return _create_multimodal_interaction(
            client,
            [
                {"type": "text", "text": _IMAGE_PROMPT},
                {"type": "image", "data": b64, "mime_type": mime_type},
            ],
        )

    # Small audio clips: fast inline base64
    if source_type == SourceType.AUDIO and len(content_bytes) <= _INLINE_AUDIO_LIMIT_BYTES:
        b64 = base64.b64encode(content_bytes).decode("ascii")
        return _create_multimodal_interaction(
            client,
            [
                {"type": "text", "text": _AUDIO_PROMPT},
                {"type": "audio", "data": b64, "mime_type": mime_type},
            ],
        )

    # Large audio & all videos: upload via Gemini Files API, poll until ACTIVE, then clean up
    tmp_path: Optional[str] = None
    uploaded = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content_bytes)
            tmp_path = tmp.name

        uploaded = client.files.upload(file=tmp_path)

        # Videos require server-side processing until state == ACTIVE
        deadline = time.monotonic() + 180.0
        while True:
            state_obj = getattr(uploaded, "state", None)
            state_name = (
                state_obj.name if hasattr(state_obj, "name") else str(state_obj or "")
            ).upper()
            if not state_name or state_name == "ACTIVE":
                break
            if state_name == "FAILED":
                raise RuntimeError("Gemini failed to process the uploaded media file.")
            if time.monotonic() > deadline:
                raise TimeoutError("Timed out waiting for media processing to finish.")
            time.sleep(3.0)
            uploaded = client.files.get(name=uploaded.name)

        content_kind = "video" if source_type == SourceType.VIDEO else "audio"
        prompt = _VIDEO_PROMPT if source_type == SourceType.VIDEO else _AUDIO_PROMPT
        return _create_multimodal_interaction(
            client,
            [
                {
                    "type": content_kind,
                    "uri": uploaded.uri,
                    "mime_type": uploaded.mime_type or mime_type,
                },
                {"type": "text", "text": prompt},
            ],
        )
    finally:
        if uploaded is not None and getattr(uploaded, "name", None):
            try:
                client.files.delete(name=uploaded.name)
            except Exception:
                pass
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


# === YouTube & Web Article Extraction ===

_YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def extract_youtube_video_id(url: str) -> Optional[str]:
    """Return the 11-char YouTube video ID if `url` is a YouTube link, else None."""
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m."):
        host = host[2:]

    candidate: Optional[str] = None
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/")[0] if parsed.path.strip("/") else None
    elif host in {"youtube.com", "youtube-nocookie.com"}:
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [None])[0]
        else:
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v"}:
                candidate = parts[1]

    if candidate and _YOUTUBE_ID_RE.match(candidate):
        return candidate
    return None


def _format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _fetch_youtube_oembed_title(canonical_url: str) -> Optional[str]:
    try:
        resp = httpx.get(
            "https://www.youtube.com/oembed",
            params={"url": canonical_url, "format": "json"},
            timeout=6.0,
        )
        if resp.status_code == 200:
            title = resp.json().get("title")
            if isinstance(title, str) and title.strip():
                return title.strip()
    except Exception:
        pass
    return None


def extract_youtube_transcript(url: str, title: Optional[str] = None) -> tuple[str, str]:
    """Fetch a timestamped YouTube lecture transcript via captions, with Gemini video fallback."""
    video_id = extract_youtube_video_id(url)
    if not video_id:
        raise ValueError("Invalid YouTube URL.")

    canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    resolved_title = (title or "").strip() or _fetch_youtube_oembed_title(canonical_url) or f"YouTube ({video_id})"

    # 1) Fast, free YouTube captions (English / Filipino / Tagalog / any available track)
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        yt_api = YouTubeTranscriptApi()
        try:
            fetched = yt_api.fetch(video_id, languages=("en", "en-US", "en-GB", "fil", "tl"))
        except Exception:
            transcript_list = yt_api.list(video_id)
            first_track = next(iter(transcript_list), None)
            fetched = first_track.fetch() if first_track is not None else None

        if fetched:
            # Group short caption fragments into clean ~30s timestamped study paragraphs
            paragraphs: list[str] = []
            buf: list[str] = []
            block_start: Optional[float] = None

            for item in fetched:
                text = (getattr(item, "text", None) or "").replace("\n", " ").strip()
                if not text:
                    continue
                start = float(getattr(item, "start", 0.0) or 0.0)
                if block_start is None:
                    block_start = start
                buf.append(text)
                if start - block_start >= 30.0 or sum(len(s) for s in buf) >= 340:
                    paragraphs.append(f"[{_format_timestamp(block_start)}] {' '.join(buf)}")
                    buf = []
                    block_start = None

            if buf and block_start is not None:
                paragraphs.append(f"[{_format_timestamp(block_start)}] {' '.join(buf)}")

            if paragraphs:
                header = f"# {resolved_title}\nSource: {canonical_url}\n\n"
                return resolved_title, header + "\n\n".join(paragraphs)
    except Exception:
        # Fall through to Gemini native YouTube video transcription if API key is present
        pass

    # 2) Fallback: Gemini native YouTube video understanding using transformative study-notes prompts
    # (avoids verbatim-transcript 'recitation' copyright blocks on public YouTube videos)
    if os.getenv("GEMINI_API_KEY", "").strip():
        client = _require_gemini_client()
        last_exc: Optional[Exception] = None
        for prompt_text in (_YOUTUBE_STUDY_NOTES_PROMPT, _YOUTUBE_OUTLINE_FALLBACK_PROMPT):
            try:
                notes_text = _create_multimodal_interaction(
                    client,
                    [
                        {"type": "video", "uri": canonical_url, "mime_type": "video/mp4"},
                        {"type": "text", "text": prompt_text},
                    ],
                )
                if notes_text:
                    header = f"# {resolved_title}\nSource: {canonical_url}\n\n"
                    return resolved_title, header + notes_text
            except Exception as exc:
                last_exc = exc
                if "recitation" in str(exc).lower() or "copyright" in str(exc).lower():
                    continue
                break

        if last_exc is not None:
            msg = str(last_exc).lower()
            if "recitation" in msg or "copyright" in msg:
                raise ValueError(
                    "YouTube/Gemini blocked automatic extraction for this video due to copyright restrictions. "
                    "Try a lecture or educational video, or copy the video's transcript and add it via '+ Paste'."
                ) from last_exc
            raise ValueError(
                f"Could not extract study notes from this YouTube video ({type(last_exc).__name__}). "
                "Check that the video is public, or paste its transcript via '+ Paste'."
            ) from last_exc

    raise ValueError(
        "Could not fetch captions for this YouTube video (captions may be disabled) "
        "and GEMINI_API_KEY is not configured for audio/video transcription fallback."
    )


class _ReadableHTMLParser(HTMLParser):
    """Lightweight stdlib HTML-to-text extractor stripping navigation/scripts/styles."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "aside", "iframe"}
    _BLOCK_TAGS = {"p", "div", "section", "article", "li", "h1", "h2", "h3", "h4", "br", "tr"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True
        elif self._skip_depth == 0 and t in self._BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False
        elif self._skip_depth == 0 and t in self._BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._skip_depth == 0:
            cleaned = re.sub(r"\s+", " ", data)
            if cleaned.strip():
                self.chunks.append(cleaned)


def _assert_safe_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http:// and https:// URLs are supported.")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local"):
        raise ValueError("Local or private network URLs are not allowed.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("Private network IP addresses are not allowed.")
    except ValueError as exc:
        if "Private network" in str(exc):
            raise
        # Hostname, resolve safely if possible
        try:
            resolved = socket.getaddrinfo(host, None)
            for _, _, _, _, sockaddr in resolved:
                ip = ipaddress.ip_address(sockaddr[0])
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                    raise ValueError("URL resolves to a private network address.")
        except socket.gaierror:
            pass


def extract_web_article(url: str, title: Optional[str] = None) -> tuple[str, str]:
    """Fetch a public web article/page and extract readable study text."""
    _assert_safe_public_url(url)
    resp = httpx.get(
        url,
        follow_redirects=True,
        timeout=20.0,
        headers={"User-Agent": "Mozilla/5.0 (compatible; VerityStudy/1.0)"},
    )
    if resp.status_code >= 400:
        raise ValueError(f"Could not fetch URL (HTTP {resp.status_code}).")

    content_type = (resp.headers.get("content-type") or "").lower()
    if "text/plain" in content_type or "text/markdown" in content_type:
        body = resp.text.strip()
        resolved_title = (title or "").strip() or urlparse(url).path.rsplit("/", 1)[-1] or urlparse(url).netloc
        return resolved_title, body

    parser = _ReadableHTMLParser()
    parser.feed(resp.text)
    parsed_title = html.unescape("".join(parser.title_parts)).strip()
    resolved_title = (title or "").strip() or parsed_title or urlparse(url).netloc

    raw_text = html.unescape("".join(parser.chunks))
    lines = [line.strip() for line in raw_text.splitlines() if len(line.strip()) > 1]
    body = "\n\n".join(lines)
    if not body:
        raise ValueError("Could not extract readable text from this webpage.")

    return resolved_title, f"# {resolved_title}\nSource: {url}\n\n{body}"
