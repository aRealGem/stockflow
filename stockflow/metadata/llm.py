# stockflow/metadata/llm.py
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from stockflow.config import Config
from stockflow.qc.probe import VideoProbe, probe_video
from stockflow.metadata.generate import ClipText, generate_texts  # your heuristic seed
from stockflow.metadata.cache import master_path
import json, re
from openai import BadRequestError
# --- add/ensure these imports near the top of llm.py ---
import re
from pathlib import Path
from typing import Optional, Sequence

# --- add/ensure these imports near the top of llm.py ---
import re
import json
import calendar
from pathlib import Path
from typing import Optional, Sequence, Tuple, Dict
from openai import OpenAI
from typer import secho

def _resolve_model_name(raw: str) -> str:
    """Map friendly/legacy names to actual model IDs available to this project."""
    if not raw:
        return "gpt-5-mini"
    m = raw.strip().lower()
    alias = {
        "gpt5-pro": "gpt-5",
        "gpt-5-pro": "gpt-5",
        "gpt-5-latest": "gpt-5-chat-latest",   # keep working even if someone types this
        "gpt5": "gpt-5",
        "5-pro": "gpt-5",
        "5-mini": "gpt-5-mini",
    }
    return alias.get(m, raw)
# ========== FILENAME PARSING & NORMALIZATION ==========

def _extract_seed_phrase_from_filename(path: Path) -> str:
    """
    Your rule (#1): only use words/numbers between the *last* numeric character
    followed by a hyphen (exclusive) and the file extension. If absent, fall back
    to the cleaned stem.

    Also strips pipeline markers like _cleared, _transcode, etc., and a leading 'Subject-'.
    """
    stem = path.stem

    # Find last occurrence of "<digit>-"
    last_idx = -1
    for m in re.finditer(r"\d-", stem):
        last_idx = m.start()

    if last_idx != -1:
        segment = stem[last_idx + 2 :]
    else:
        segment = stem

    # Remove a leading Subject-
    segment = re.sub(r"^(?i)subject-", "", segment)

    # Drop common pipeline suffixes at the end (separated by underscores)
    pipeline_markers = {"cleared", "transcode", "passed", "export", "render", "final", "noaudio"}
    seg = segment
    while True:
        m = re.search(r"(.*?)(?:_([A-Za-z0-9]+))$", seg)
        if not m:
            break
        base, tail = m.group(1), m.group(2).lower()
        if tail in pipeline_markers:
            seg = base
        else:
            break
    segment = seg

    # Normalize separators to spaces
    segment = segment.replace("_", " ").replace("-", " ")
    segment = re.sub(r"\s+", " ", segment).strip()
    return segment


def _extract_date_tokens_from_filename(path: Path) -> Dict[str, str]:
    """
    After the FIRST hyphen in the filename, read the following contiguous digits.
    Accept YYMM, YYMMDD (as requested), but also gracefully handle YYYY, YYYYMM, YYYYMMDD.

    Returns dict with keys:
      'iso'     -> 'YYYY', 'YYYY-MM', or 'YYYY-MM-DD' (best effort)
      'pretty'  -> 'July 2024' or '2024-07-15' etc.
    Empty dict if no valid digit token found.
    """
    name = path.stem
    m = re.search(r"-(\d+)", name)  # first hyphen, then digits
    if not m:
        return {}

    digits = m.group(1)

    def month_name(mm: int) -> str:
        return calendar.month_name[mm] if 1 <= mm <= 12 else ""

    def y2k(yy: int) -> int:
        # 00..79 -> 2000..2079, 80..99 -> 1980..1999 (heuristic)
        return 2000 + yy if yy <= 79 else 1900 + yy

    Y = M = D = None

    if len(digits) == 4:
        # Could be YYMM OR YYYY
        val = int(digits)
        if 1900 <= val <= 2100:
            # Treat as YYYY
            Y = val
        else:
            # YYMM
            yy = int(digits[:2])
            mm = int(digits[2:4])
            Y, M = y2k(yy), mm
    elif len(digits) == 6:
        # Could be YYMMDD or YYYYMM
        first4 = int(digits[:4])
        if 1900 <= first4 <= 2100:
            # YYYYMM
            Y, M = first4, int(digits[4:6])
        else:
            # YYMMDD
            yy, mm, dd = int(digits[:2]), int(digits[2:4]), int(digits[4:6])
            Y, M, D = y2k(yy), mm, dd
    elif len(digits) == 8:
        # YYYYMMDD
        Y, M, D = int(digits[:4]), int(digits[4:6]), int(digits[6:8])
    else:
        # Fallback: try to make sense of first 4 as year
        maybeY = int(digits[:4])
        if 1900 <= maybeY <= 2100:
            Y = maybeY

    if not Y:
        return {}

    if Y and not M and not D:
        return {"iso": f"{Y:04d}", "pretty": f"{Y:04d}"}
    if Y and M and not D and 1 <= M <= 12:
        return {"iso": f"{Y:04d}-{M:02d}", "pretty": f"{month_name(M)} {Y:04d}"}
    if Y and M and D and 1 <= M <= 12 and 1 <= D <= 31:
        return {"iso": f"{Y:04d}-{M:02d}-{D:02d}", "pretty": f"{Y:04d}-{M:02d}-{D:02d}"}
    # If values are out of range, just return year
    return {"iso": f"{Y:04d}", "pretty": f"{Y:04d}"}


def _lighting_hint_from_filename(seed_phrase: str) -> Optional[str]:
    """
    Pull an OPTIONAL lighting hint only if explicit words exist in the seed or filename chunk.
    We do NOT infer lighting if we don't see clear tokens.
    """
    s = seed_phrase.lower()
    tokens = {
        "night": ["night", "nocturnal", "nighttime", "ir", "infrared"],
        "day": ["day", "daytime", "daylight"],
        "dusk": ["dusk", "twilight"],
        "dawn": ["dawn", "sunrise"],
    }
    for label, words in tokens.items():
        if any(w in s for w in words):
            return label
    return None

# ========== PROMPT & SCHEMA ==========

def _json_schema(strict: bool = True) -> dict:
    # Title <= 80, Description <= 300, Keywords 25..50
    return {
        "name": "clip_metadata",
        "strict": strict,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "title": {"type": "string", "maxLength": 80},
                "description": {"type": "string", "maxLength": 300},
                "keywords": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1, "maxLength": 40},
                    "minItems": 25,
                    "maxItems": 50,
                    "uniqueItems": True,
                },
            },
            "required": ["title", "description", "keywords"],
        },
    }


def _build_prompt(probe, seed_phrase: str, date_tokens: Dict[str, str], lighting_hint: Optional[str]) -> str:
    """
    Builds a content-accurate prompt that:
      - Uses ONLY filename-allowed information (plus the fixed location requirement)
      - Forbids any guessing
      - Asks the model to return ranked keywords (highest-importance first)
    """
    specs = (
        f"- Resolution: {probe.width}x{probe.height}\n"
        f"- FPS: ~{probe.fps:.2f}\n"
        f"- Duration: ~{probe.duration:.0f}s\n"
        f"- Codec/PixFmt/BitDepth: {probe.codec_name}/{probe.pix_fmt}/{probe.bits_per_raw_sample or 'n/a'}-bit"
    )

    location = "North Carolina foothills"
    recorded_fragment = ""
    if date_tokens.get("pretty"):
        recorded_fragment = f"Recorded in {date_tokens['pretty']}."

    lighting_line = ""
    # Only include lighting if we saw explicit tokens
    if lighting_hint:
        lighting_line = f"Lighting explicitly indicated by filename: {lighting_hint}."

    rules = f"""
Write metadata that helps STOCK FOOTAGE SELL, without inventing facts.

ALLOWED SOURCE MATERIAL:
- LOCATION is always: "{location}" (you MUST include this location in description and keywords).
- SOURCE TERMS (from filename): {seed_phrase}
- DATE HINT (from filename, optional): {recorded_fragment if recorded_fragment else "(none)"}
- {lighting_line if lighting_line else ""}

FORBIDDEN INFERENCES unless the exact word(s) are present in SOURCE TERMS:
- lighting (daylight/night/dawn/dusk), weather, season, camera brand/lens, exact coordinates, and scientific names
  (Latin) unless the common name is explicitly present and unambiguous.

DO NOT INCLUDE in title/description/keywords:
- generic media words: video, footage, clip, stock, scene
- links/domains: http, https, www., .com/.net/.org, or any URL
- marketplace/platform names: shutterstock, pond5, adobe
- camera brands/specs: sony, canon, nikon, gopro, dji, iso NNN, f/N.N, NNNmm
- trademarks or personally identifiable information

STYLE:
- Title: ≤80 chars, specific but not spammy; normal capitalization.
- Description: ≤300 chars. Accurately describe visible subjects/actions; include the fixed location phrase
  "{location}". If DATE HINT exists, append a brief non-intrusive phrase (e.g., "Recorded in July 2024.").
- Keywords: 25–50 UNIQUE items, ordered from MOST IMPORTANT to LEAST. The first 5 should be the strongest,
  then next 2 (top 7), next 3 (top 10), then the rest in rank order up to 50.
  Each keyword must be 1–3 words, lowercase, no punctuation except hyphens, no bare numbers, and avoid trivial plurals.
  Include the fixed location phrase, the state ("North Carolina"), subject(s), actions, and relevant terms such as
  "trail camera" and "wildlife". No misleading or unrelated terms.

Return ONLY a JSON object with keys: "title", "description", "keywords".
"""

    prompt = f"""You are a professional stock‑footage metadata editor.

VIDEO SPECS (context only; do not infer beyond allowed):
{specs}

{rules}
"""
    return prompt

# ========== KEYWORD RANKER ==========

def _rank_and_finalize_keywords(
    seed_phrase: str,
    kw_list: Sequence[str],
    *,
    date_tokens: Dict[str, str],
    max_items: int = 50
) -> Sequence[str]:
    """
    Re-rank keywords so the first 5 are the strongest, then next 2, then next 3, then the rest.
    Heuristic weights:
      +11 exact "north carolina foothills"
      +9  contains "north carolina"
      +7  token appears in seed phrase (subject/action words)
      +3  stock terms: trail camera, wildlife, stock footage
      +1  date-ish tokens (e.g., '2024', '2024-07'); we keep these but low priority
    """
    seed_low = " " + seed_phrase.lower() + " "
    def in_seed(tok: str) -> bool:
        t = " " + tok.lower().strip() + " "
        return t in seed_low

    def is_dateish(s: str) -> bool:
        s = s.strip()
        if re.fullmatch(r"\d{4}", s):  # '2024'
            return True
        if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", s):  # '2024-07' or '2024-07-15'
            return True
        return False

    # normalize, de-dup while preserving first occurrence
    seen = set()
    norm = []
    for k in kw_list:
        k = str(k).strip()
        if not k:
            continue
        lk = k.lower()
        if lk not in seen:
            seen.add(lk)
            norm.append(k)

    # Ensure mandatory location terms are present
    must_have = ["North Carolina foothills", "North Carolina"]
    for m in must_have:
        if m.lower() not in seen:
            norm.insert(0, m)  # inject at front so they rank highly
            seen.add(m.lower())

    # Optionally add a date keyword near the end (low weight)
    if date_tokens.get("iso"):
        date_kw = date_tokens["iso"]
        if date_kw.lower() not in seen:
            norm.append(date_kw)

    stock_terms = {"trail camera", "wildlife"}

    scored = []
    for k in norm:
        lk = k.lower()
        w = 0
        if lk == "north carolina foothills":
            w += 11
        if "north carolina" in lk:
            w += 9
        if in_seed(lk):
            w += 7
        if lk in stock_terms:
            w += 3
        if is_dateish(lk):
            w += 1
        scored.append((w, k))

    # sort by weight desc, then stable by original order
    scored.sort(key=lambda x: x[0], reverse=True)

    # clamp to max_items
    ranked = [k for _, k in scored][:max_items]
    return ranked

# ========== OPENAI CALL ==========

def _read_openai_key_from_cfg(cfg) -> str:
    """
    Resolve the API key from env/Keychain per your existing logic.
    """
    import os
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if key:
        return key
    try:
        import keyring  # type: ignore
        ref = getattr(cfg, "llm", None) and getattr(cfg.llm, "keyring", None)
        if ref and getattr(ref, "service", None) and getattr(ref, "username", None):
            k = keyring.get_password(ref.service, ref.username)
            if k:
                return k
    except Exception:
        pass
    raise RuntimeError("OpenAI API key not found (set OPENAI_API_KEY or store in Keychain stockflow/openai).")


def generate_texts_llm(probe, cfg, *, cost=None) -> "ClipText":
    """
    Calls OpenAI with strict JSON output and safe fallbacks.
    - Omits 'temperature' for gpt-5-mini to avoid 400s.
    - Uses response_format=json_object, and retries once without it if empty content.
    - Injects location and optional date into description & keywords (rank-ordered).
    """
    model = getattr(cfg.llm, "model", "gpt-5-mini")
    secho(f"Generating metadata for {probe.path} with model {model}")
    max_out = int(getattr(cfg.llm, "max_output_tokens", 700) or 700)

    path = Path(probe.path)
    seed_phrase = _extract_seed_phrase_from_filename(path)
    date_tokens = _extract_date_tokens_from_filename(path)
    lighting_hint = _lighting_hint_from_filename(seed_phrase)

    prompt = _build_prompt(probe, seed_phrase, date_tokens, lighting_hint)

    client = OpenAI(api_key=_read_openai_key_from_cfg(cfg))
    messages = [{"role": "user", "content": prompt}]

    model_from_cfg = getattr(cfg.llm, "model", "gpt-5-mini")
    model = _resolve_model_name(model_from_cfg)
    
    # Base args (do not send 'temperature' to gpt-5-mini)
    args = {
        "model": model,
        "messages": messages,
        "response_format": {"type": "json_object"},
        "max_completion_tokens": max_out,
    }
    if not model.startswith("gpt-5-mini"):
        args["temperature"] = float(getattr(cfg.llm, "temperature", 1.0))

    def _post(a):
        return client.chat.completions.create(**a)

    try:
        resp = _post(args)
    except Exception as e:
        msg = str(e)
        if "Unsupported value: 'temperature'" in msg or "does not support" in msg:
            args.pop("temperature", None)
            resp = _post(args)
        else:
            raise

    # token accounting
    try:
        if cost and hasattr(resp, "usage"):
            cost.input_tokens += int(resp.usage.prompt_tokens or 0)
            cost.output_tokens += int(resp.usage.completion_tokens or 0)
            cost.calls += 1
    except Exception:
        pass

    text = (resp.choices[0].message.content or "").strip()

    # Retry once without response_format if content is empty
    if not text:
        args_fallback = dict(args)
        args_fallback.pop("response_format", None)
        try:
            resp_fb = _post(args_fallback)
            if cost and hasattr(resp_fb, "usage"):
                cost.input_tokens += int(resp_fb.usage.prompt_tokens or 0)
                cost.output_tokens += int(resp_fb.usage.completion_tokens or 0)
                cost.calls += 1
            text = (resp_fb.choices[0].message.content or "").strip()
        except Exception:
            text = ""

    # Strip potential ```json fences
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()

    # Parse JSON; on failure, conservative fallback
    try:
        data = json.loads(text)
    except Exception:
        title = seed_phrase[:80]
        desc = f"{seed_phrase} — filmed in the North Carolina foothills."
        if date_tokens.get("pretty"):
            tail = f" Recorded in {date_tokens['pretty']}."
            if len(desc) + len(tail) <= 300:
                desc += tail
        base = re.sub(r"[^A-Za-z0-9\s\-]", " ", seed_phrase).lower()
        kw = [w for w in re.split(r"[\s\-]+", base) if w]
        kw = list(dict.fromkeys(kw + ["North Carolina foothills", "North Carolina", "trail camera", "wildlife"]))
        kw = _rank_and_finalize_keywords(seed_phrase, kw, date_tokens=date_tokens, max_items=50)
        return _normalize_restrictive(ClipText(title=title, description=desc, keywords=[k.lower() for k in kw]))

    # Build final object with injected location + optional date
    title = str(data.get("title", "")).strip()[:80]
    desc = str(data.get("description", "")).strip()
    if "north carolina foothills" not in desc.lower():
        tail = " Filmed in the North Carolina foothills."
        if len(desc) + len(tail) <= 300:
            desc = (desc + tail).strip()

    if date_tokens.get("pretty"):
        tail = f" Recorded in {date_tokens['pretty']}."
        if tail.strip(".") not in desc and len(desc) + len(tail) <= 300:
            desc = (desc + tail).strip()

    kw_raw = [str(k).strip() for k in data.get("keywords", []) if isinstance(k, str) and k.strip()]
    kw_ranked = _rank_and_finalize_keywords(seed_phrase, kw_raw, date_tokens=date_tokens, max_items=50)

    # Normalize to lower-case (common practice for CSV keyword columns)
    kw_out = [k.lower() for k in kw_ranked]

    raw = ClipText(title=title, description=desc, keywords=kw_out)
    return _normalize_restrictive(raw)


def generate_texts_for_path(path: Path, cfg, *, use_llm: bool = True, cost=None) -> "ClipText":
    pr = probe_video(path, cfg.encode.ffprobe)
    if use_llm:
        return generate_texts_llm(pr, cfg, cost=cost)
    else:
        return _normalize_restrictive(generate_texts(pr))



# -------------------------
# Cost / usage tracker
# -------------------------
@dataclass
class CostTracker:
    model: str
    per_million_in: float
    per_million_out: float
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    def add(self, in_toks: int, out_toks: int) -> None:
        self.input_tokens += int(in_toks or 0)
        self.output_tokens += int(out_toks or 0)
        self.calls += 1

    def est_cost(self) -> float:
        return (self.input_tokens / 1_000_000) * self.per_million_in + \
               (self.output_tokens / 1_000_000) * self.per_million_out

    def summary_str(self) -> str:
        return (f"LLM usage: model={self.model}, calls={self.calls}, "
                f"input_tokens={self.input_tokens}, output_tokens={self.output_tokens}, "
                f"est_cost=${self.est_cost():.4f}")

    def append_run_log(self, cfg: Config) -> None:
        log = {
            "ts": time.time(),
            "model": self.model,
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "est_cost_usd": round(self.est_cost(), 6),
        }
        # Append JSONL under csv_root
        log_path = Path(cfg.paths.csv_root) / "_llm_usage.jsonl"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(log) + "\n")


def _model_cfg(cfg: Config) -> Tuple[str, float, int, bool, float, float]:
    llm = getattr(cfg, "llm", None)
    if isinstance(llm, dict):
        model = llm.get("model", "gpt-5-mini")
        temp = float(llm.get("temperature", 0.4))
        max_out = int(llm.get("max_output_tokens", 700))
        strict = bool(llm.get("json_strict", True))
        c_in = float(llm.get("pricing_input_per_million", 0.25))
        c_out = float(llm.get("pricing_output_per_million", 2.00))
    else:
        model = getattr(llm, "model", "gpt-5-mini") if llm else "gpt-5-mini"
        temp = float(getattr(llm, "temperature", 0.4)) if llm else 0.4
        max_out = int(getattr(llm, "max_output_tokens", 700)) if llm else 700
        strict = bool(getattr(llm, "json_strict", True)) if llm else True
        c_in = float(getattr(llm, "pricing_input_per_million", 0.25)) if llm else 0.25
        c_out = float(getattr(llm, "pricing_output_per_million", 2.00)) if llm else 2.00
    return model, temp, max_out, strict, c_in, c_out

# -------------------------
# Normalization helpers
# -------------------------
def _normalize_restrictive(texts: ClipText) -> ClipText:
    title = (texts.title or "").strip()[:80]
    desc = (texts.description or "").strip()[:300]

    # Keep order, lowercase, and de-dup
    kw_in = [k.strip().lower() for k in (texts.keywords or []) if k and k.strip()]
    seen = set()
    dedup: List[str] = []
    for k in kw_in:
        if k not in seen:
            seen.add(k); dedup.append(k)

    # Ensure pinned SEO/location anchors exist
    anchors = ["north carolina foothills", "north carolina", "trail camera", "wildlife"]
    for a in anchors:
        if a not in seen:
            dedup.insert(0, a)  # keep these highly ranked
            seen.add(a)

    # Allow up to 50 here; per-site writers will further cap if needed
    dedup = dedup[:50]

    # Ensure at least ~20 generic terms if the list is short
    if len(dedup) < 20:
        for f in ["nature", "outdoors", "animal", "behavior", "forest", "woodland"]:
            if len(dedup) >= 20:
                break
            if f not in seen:
                dedup.append(f); seen.add(f)

    return ClipText(title=title, description=desc, keywords=dedup)


def make_tracker(cfg: Config, model_override: Optional[str] = None) -> CostTracker:
    model, _, _, _, c_in, c_out = _model_cfg(cfg)
    if model_override:
        model = model_override
    return CostTracker(model=model, per_million_in=c_in, per_million_out=c_out)

