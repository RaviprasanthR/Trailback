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

class ExtractedRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cutoff: float
    includes_cutoff: bool
    charge_type: Literal["percent", "fixed", "unknown"]
    charge_percent: float | None
    fee_amount: float | None
    fee_currency: str | None
    fee_unit: Literal["per_item", "per_passenger"] | None
    source_quote: str
    flag: str | None


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cutoff_unit: Literal["hours", "calendar_days", "inr"]
    rows: list[ExtractedRow]


class ExtractionFailed(Exception):
    def __init__(self, reason: str, attempts: int, usage: dict):
        super().__init__(reason)
        self.reason, self.attempts, self.usage = reason, attempts, usage


def cost_usd(model: str, usage: dict) -> Decimal | None:
    price = config.PRICES_USD_PER_M.get(model)
    if price is None:
        return None
    return (usage["input_tokens"] * Decimal(str(price[0])) + usage["output_tokens"] * Decimal(str(price[1]))) / 1_000_000


def to_rows(answer: Extraction) -> tuple[str, list[dict]]:
    """The model's hours become stored seconds; numbers become exact decimals."""
    unit = "seconds" if answer.cutoff_unit == "hours" else answer.cutoff_unit
    dec = lambda x: None if x is None else Decimal(str(x))  # noqa: E731
    return unit, [{"cutoff": round(r.cutoff * 3600) if unit == "seconds" else round(r.cutoff),
                   "includes_cutoff": r.includes_cutoff, "charge_type": r.charge_type,
                   "charge_percent": dec(r.charge_percent), "fee_amount": dec(r.fee_amount),
                   "fee_currency": r.fee_currency, "fee_unit": r.fee_unit, "source_quote": r.source_quote,
                   "flag": r.flag} for r in answer.rows]


class OpenAIExtractor:
    def __init__(self, client, model: str):
        self.client, self.model = client, model

    def prompt_version(self, is_pyt: bool) -> str:
        return "extract_pyt_policy.v1" if is_pyt else "extract_supplier_policy.v1"

    def extract(self, text: str, service_type: str, contract_currency: str, is_pyt: bool):
        """→ (unit, rows, usage, attempts); two tries, the first error fed back; else ExtractionFailed."""
        from openai import OpenAIError
        system = (PROMPTS / f"{self.prompt_version(is_pyt)}.md").read_text(encoding="utf-8")
        user = ("" if is_pyt else f"Service type: {service_type}\nContract currency: {contract_currency}\n\n") + \
            f"<policy_text>\n{text}\n</policy_text>"
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        usage, error = {"input_tokens": 0, "output_tokens": 0}, ""
        for attempt in (1, 2):
            try:
                res = self.client.chat.completions.parse(model=self.model, messages=messages, response_format=Extraction,
                                                         temperature=0, timeout=config.LLM_TIMEOUT_S)
            except (OpenAIError, TimeoutError, ConnectionError) as e:
                error = f"API error: {e}"
                continue
            except ValidationError as e:
                error = f"answer did not fit the schema: {e}"
            else:
                if res.usage:
                    usage["input_tokens"] += res.usage.prompt_tokens
                    usage["output_tokens"] += res.usage.completion_tokens
                msg = res.choices[0].message
                if msg.parsed is not None and not msg.refusal:
                    return (*to_rows(msg.parsed), usage, attempt)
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
