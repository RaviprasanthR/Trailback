"""Policy text in, draft rows out: file reading and the one LLM call (design doc A8)."""
import io
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from . import config
from .service import Refused

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
TYPES = (".pdf", ".docx", ".txt", ".md")


# ---- files ----

def read_text(filename: str, data: bytes) -> str:
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise Refused(400, "The file is over 2 MB; paste the policy text instead.")
    kind = Path(filename).suffix.lower()
    if kind not in TYPES:
        raise Refused(400, "Upload a PDF, DOCX, TXT or MD file, or paste the text.")
    try:
        if kind == ".pdf":
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
        elif kind == ".docx":
            import docx
            text = "\n".join(par.text for par in docx.Document(io.BytesIO(data)).paragraphs)
        else:
            text = data.decode("utf-8-sig", errors="replace")
    except Exception as e:  # a broken file is the uploader's problem, not a 500
        raise Refused(400, f"Could not read {filename}: {e}") from e
    if not text.strip():
        raise Refused(400, f"{filename} has no readable text (a scan?); paste the text instead.")
    return text


# ---- the answer's shape (OpenAI structured outputs: every field present, nullable where optional) ----

# The model only copies numbers as the policy writes them; every conversion is done in to_rows.
class ExtractedRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cutoff: float
    cutoff_unit: Literal["hours", "days", "calendar_days", "inr"]
    includes_cutoff: bool
    charge_type: Literal["percent", "fixed", "unknown"]
    percent: float | None
    percent_of: Literal["charge", "refund"] | None
    fee_amount: float | None
    fee_currency: str | None
    fee_unit: Literal["per_item", "per_passenger"] | None
    source_quote: str
    flag: str | None


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rows: list[ExtractedRow]


class ExtractionFailed(Exception):
    def __init__(self, reason: str, attempts: int, usage: dict):
        super().__init__(reason)
        self.reason, self.attempts, self.usage = reason, attempts, usage




STORED_UNIT = {"hours": "seconds", "days": "seconds", "calendar_days": "calendar_days", "inr": "inr"}
SECONDS = {"hours": 3600, "days": 86400}


def to_rows(answer: Extraction, is_pyt: bool = False) -> tuple[str, list[dict]]:
    """Numbers as written → stored rows: hours and days to seconds, a refund % to a charge %, exact decimals.
    ValueError when the rows mix kinds of cutoff, or use rupees on a supplier (or time on PYT's fee bands)."""
    dec = lambda x: None if x is None else Decimal(str(x))  # noqa: E731
    units = {STORED_UNIT[r.cutoff_unit] for r in answer.rows if r.cutoff}  # a cutoff of 0 has no real unit
    if len(units) > 1:
        raise ValueError(f"the rows mix cutoff units ({', '.join(sorted(units))}); use one kind for the whole policy")
    unit = units.pop() if units else ("inr" if is_pyt else "seconds")
    if (unit == "inr") != is_pyt:
        raise ValueError("rupee cutoffs are only for PYT's fee bands" if not is_pyt else "fee bands are in rupees")
    rows = []
    for r in answer.rows:
        percent = dec(r.percent)
        if percent is not None and r.percent_of == "refund":
            percent = Decimal(100) - percent
        rows.append({"cutoff": round(dec(r.cutoff) * SECONDS.get(r.cutoff_unit, 1)),
                     "includes_cutoff": r.includes_cutoff, "charge_type": r.charge_type, "charge_percent": percent,
                     "fee_amount": dec(r.fee_amount), "fee_currency": r.fee_currency, "fee_unit": r.fee_unit,
                     "source_quote": r.source_quote, "flag": r.flag})
    return unit, rows


# shortcut: reasoning models only take the default temperature; extend when another such family is tried
NO_TEMPERATURE = ("gpt-5.6-", "gpt-6")


class OpenAIExtractor:
    def __init__(self, client, model: str):
        self.client, self.model = client, model

    def prompt_version(self, is_pyt: bool) -> str:
        return "extract_pyt_policy.v2" if is_pyt else "extract_supplier_policy.v2"

    def extract(self, text: str, service_type: str, contract_currency: str, is_pyt: bool):
        """→ (unit, rows, usage, attempts); two tries, the first error fed back; else ExtractionFailed."""
        from openai import OpenAIError
        system = (PROMPTS / f"{self.prompt_version(is_pyt)}.md").read_text(encoding="utf-8")
        user = ("" if is_pyt else f"Service type: {service_type}\nContract currency: {contract_currency}\n\n") + \
            f"<policy_text>\n{text}\n</policy_text>"
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        usage, error = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0}, ""
        temperature = {} if self.model.startswith(NO_TEMPERATURE) else {"temperature": 0}
        for attempt in (1, 2):
            try:
                res = self.client.chat.completions.parse(model=self.model, messages=messages, response_format=Extraction,
                                                         timeout=config.LLM_TIMEOUT_S, **temperature)
            except (OpenAIError, TimeoutError, ConnectionError) as e:
                error = f"API error: {e}"
                continue
            except ValidationError as e:
                error = f"answer did not fit the schema: {e}"
            else:
                if res.usage:
                    usage["input_tokens"] += res.usage.prompt_tokens
                    usage["output_tokens"] += res.usage.completion_tokens
                    details = getattr(res.usage, "prompt_tokens_details", None)
                    usage["cached_input_tokens"] += getattr(details, "cached_tokens", 0) or 0
                msg = res.choices[0].message
                if msg.parsed is not None and not msg.refusal:
                    try:
                        return (*to_rows(msg.parsed, is_pyt), usage, attempt)
                    except ValueError as e:
                        error = str(e)
                else:
                    error = f"model refused: {msg.refusal}" if msg.refusal else "answer did not fit the schema"
            messages = [*messages, {"role": "user", "content": f"Your previous answer was not usable ({error}). "
                                                                "Answer again in the required format."}]
        raise ExtractionFailed(error, 2, usage)


def get_extractor():
    """FastAPI dependency: the LLM extractor, or None without a key and a model (drafts then open empty)."""
    if not (config.OPENAI_API_KEY and config.OPENAI_MODEL):
        return None
    from openai import OpenAI
    return OpenAIExtractor(OpenAI(api_key=config.OPENAI_API_KEY), config.OPENAI_MODEL)
