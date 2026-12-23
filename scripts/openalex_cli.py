# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
# Modified for Podarcis: credentials from the environment or the Podarcis user config, installable entry point,
# HTTPS-only, bounded, atomic PDF downloads that never replace a file, and a shared folder of downloaded,
# extracted sources that one call fills for any number of works.
# Upstream revision and license are recorded in ../NOTICE.md.

"""CLI tool for querying the OpenAlex API.

This script provides robust access to the OpenAlex REST API with automatic
pagination handling, rate limit backoffs, and error checking.
"""

# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "polite-http",
#   "pyyaml>=6.0",
#   "pymupdf>=2.0",
#   "pymupdf4llm>=2.0",
# ]
# ///

from __future__ import annotations

import argparse
import json
import logging
import os
import random
import re
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Sequence
from http.client import HTTPException
import urllib.error
import urllib.parse
import urllib.request

from polite_http import http_client

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

BASE_URL = "https://api.openalex.org"
PDF_BASE_URL = "https://content.openalex.org"

_API_CLIENT = http_client.HttpClient(
    BASE_URL,
    qps=10.0,
    referer="https://github.com/google-deepmind/science-skills/tree/main/literature-search-openalex",
)


DEFAULT_PER_PAGE = 25
MAX_PER_PAGE = 100
RESOLVE_PER_PAGE = 5
DEFAULT_TIMEOUT_SECS = 30
PDF_TIMEOUT_SECS = 60
MAX_RETRIES = 5
TRUNCATE_LINE_LIMIT = 500

# OpenAlex answers both rate limits and requests for plan-gated features (e.g.
# the `from_created_date` filter) with HTTP 429. Only the latter carry this
# error in the response body, and retrying them can never succeed.
PLAN_UPGRADE_ERROR = "Plan upgrade required"

ENTITY_TYPES = [
    "works",
    "authors",
    "sources",
    "institutions",
    "topics",
    "domains",
    "fields",
    "subfields",
    "sdgs",
    "countries",
    "continents",
    "languages",
    "keywords",
    "publishers",
    "funders",
    "awards",
    "work-types",
    "source-types",
    "institution-types",
    "licenses",
]


def _build_url_with_api_key(url: str, api_key: str | None) -> str:
  """Appends the ``api_key`` query parameter to *url* if a key is provided.

  Callers should keep the original *url* for logging so the key does not
  leak into log messages.

  Args:
      url: The base URL, which may already contain query parameters.
      api_key: Optional API key string.

  Returns:
      The URL with ``api_key`` appended, or the original URL unchanged
      if *api_key* is ``None``.
  """
  if not api_key:
    return url
  separator = "&" if "?" in url else "?"
  return f"{url}{separator}{urllib.parse.urlencode({'api_key': api_key})}"


def _is_plan_upgrade_error(error: http_client.HttpError) -> bool:
  """Returns True if OpenAlex rejected the request as needing a paid plan."""
  # Checks str(error) rather than error.body: polite_http appends a summary of
  # the response body to the message and un-gzips it first, whereas error.body
  # holds the raw, possibly gzip-compressed, bytes.
  return (
      error.status_code == 429
      and PLAN_UPGRADE_ERROR.lower() in str(error).lower()
  )


def _retry_delay_secs(attempt: int) -> float:
  """Returns the back-off before retry *attempt* (0-based), like polite_http."""
  delay = min(
      http_client.DEFAULT_BACKOFF_BASE_SECS * 2**attempt,
      http_client.DEFAULT_BACKOFF_MAX_SECS,
  )
  return delay + random.uniform(0, http_client.DEFAULT_JITTER_SECS)


def _fetch_api(full_url: str, max_retries: int) -> http_client.HttpResponse:
  """Fetches from the OpenAlex API, making at most `max_retries + 1` requests.

  Retries 429s, 5xx and network errors with exponential back-off, except 429s
  that say "Plan upgrade required", which fail on the first attempt. The
  retrying happens here, with polite_http limited to a single request per
  call, because polite_http would retry 429s without looking at the body.

  Args:
      full_url: The URL to fetch, including any API key.
      max_retries: Maximum number of retries after the first attempt.

  Returns:
      The successful response.

  Raises:
      http_client.HttpError: On a plan-gated 429, any other non-retriable
        error, or once all retries are exhausted.
  """
  attempt = 0
  while True:
    try:
      return _API_CLIENT.fetch(full_url, max_retries=0)
    except http_client.HttpError as e:
      retriable = (
          e.status_code is None  # Network error.
          or e.status_code in _API_CLIENT.retryable_status_codes
      )
      if not retriable or _is_plan_upgrade_error(e) or attempt >= max_retries:
        raise
      reason = f"HTTP {e.status_code}" if e.status_code else "network error"
      delay = _retry_delay_secs(attempt)
      logging.info(
          "OpenAlex request failed (%s); retrying in %.1fs (attempt %d/%d)",
          reason,
          delay,
          attempt + 1,
          max_retries + 1,
      )
      # Like polite_http's own back-off, this also pauses other processes
      # that share the client's cross-process rate limiter.
      _API_CLIENT.wait(min_sleep=delay)
      attempt += 1


def fetch_with_retry(
    url: str,
    params: dict[str, Any],
    api_key: str | None = None,
    max_retries: int = MAX_RETRIES,
    exit_on_error: bool = True,
    return_headers: bool = False,
) -> dict[str, Any] | None:
  """Fetches data from the OpenAlex API with exponential backoff.

  Retries transient errors, except 429s that say a paid plan is required:
  those fail immediately, since retrying them can never succeed.

  Args:
      url: The base URL to fetch.
      params: URL query parameters.
      api_key: Optional API key for authentication.
      max_retries: Maximum number of retry attempts.
      exit_on_error: If True, exit the process on non-retriable errors.
      return_headers: If True, include response headers under a
        "_response_headers" key in the returned dict.

  Returns:
      The JSON-parsed response as a dictionary.
  """
  # Build the URL from params, then append the API key separately via the
  # shared helper.  This keeps the key out of the params dict so it cannot
  # be accidentally logged or returned to the caller.
  query_string = urllib.parse.urlencode(params, doseq=True)
  full_url = f"{url}?{query_string}" if query_string else url
  full_url = _build_url_with_api_key(full_url, api_key)

  try:
    if url.startswith(BASE_URL):
      resp = _fetch_api(full_url, max_retries)
    else:
      raise ValueError(f"Unsupported URL base: {url}")
    data = resp.json()
    if return_headers:
      data["_response_headers"] = resp.headers
    return data
  except http_client.HttpError as e:
    detail = str(e)
    if api_key:
      detail = detail.replace(api_key, "[REDACTED]").replace(
          urllib.parse.quote_plus(api_key), "[REDACTED]"
      )
    if _is_plan_upgrade_error(e):
      logging.error(
          "OpenAlex says this request needs a paid plan (HTTP 429 '%s'), e.g."
          " because it uses a plan-gated filter such as from_created_date."
          " Retrying or adding a free API key will not help; drop that part"
          " of the query or see https://openalex.org/pricing.",
          PLAN_UPGRADE_ERROR,
      )
    elif e.status_code == 429 and not api_key:
      logging.warning(
          "Rate limit hit (429 Too Many Requests). You are currently running "
          "without an API key, which limits API usage. Please provide an API "
          "key via --api-key to increase your limit."
      )
    if e.status_code == 404:
      logging.error(
          "HTTP Error 404: Entity not found at %s. Hint: verify the ID is"
          " correct, or use the 'resolve' command to look it up by name.",
          url,
      )
    else:
      logging.error(
          "HTTP Error %s while fetching %s: %s", e.status_code, url, detail
      )
    if exit_on_error:
      sys.exit(1)
    return None


def print_json(data: Any) -> None:
  """Prints JSON data.

  Truncates output if it exceeds TRUNCATE_LINE_LIMIT lines to protect context
  when printing to a terminal. If output is redirected to a file, the full data
  is printed.

  Args:
      data: The JSON-serializable Python object to print.
  """
  output = json.dumps(data, indent=2)

  if not sys.stdout.isatty():
    print(output)
    return

  lines = output.splitlines()
  if len(lines) > TRUNCATE_LINE_LIMIT:
    remaining = len(lines) - TRUNCATE_LINE_LIMIT
    print("\n".join(lines[:TRUNCATE_LINE_LIMIT]))
    logging.warning(
        "Output truncated. %d additional lines not shown. Redirect"
        " output to a file if you need the full data.",
        remaining,
    )
  else:
    print(output)


# --- Command Handlers ---


def handle_resolve(args: argparse.Namespace) -> None:
  """Searches for an entity by name and returns candidate IDs.

  Args:
      args: Parsed command-line arguments containing `entity_type`, `query`,
        `per_page`, and optional `api_key`.
  """
  # Construct search URL (e.g., https://api.openalex.org/works)
  url = f"{BASE_URL}/{args.entity_type}"
  params = {
      "search": args.query,
      "per_page": max(1, min(args.per_page, MAX_PER_PAGE)),
  }
  data = fetch_with_retry(url, params, api_key=args.api_key)
  if data is None:
    logging.error("No response received from the API.")
    sys.exit(1)

  # Extract minimal fields to make disambiguation easier for the user/agent.
  results = []
  for item in data.get("results", []):
    entry = {
        "id": item.get("id"),
        "display_name": item.get("display_name"),
        "hint": item.get("hint") or item.get("works_count"),
    }
    results.append(entry)
  print_json(results)


# Matches standard OpenAlex short IDs like W2741809807, A5023888391, etc.
_OPENALEX_SHORT_ID_RE = re.compile(r"^[A-Za-z]\d+$")


def _is_valid_entity_id(entity_id: str) -> bool:
  """Returns True if *entity_id* looks like a valid OpenAlex entity reference.

  Accepted formats:
    - Short IDs: W2741809807, A5023888391
    - Full OpenAlex URLs: https://openalex.org/W2741809807
    - DOIs: https://doi.org/10.xxx or bare 10.xxx
  """
  return bool(
      _OPENALEX_SHORT_ID_RE.match(entity_id)
      or entity_id.startswith("https://openalex.org/")
      or entity_id.startswith("https://doi.org/")
      or _BARE_DOI_RE.match(entity_id)
  )


def handle_get(args: argparse.Namespace) -> None:
  """Retrieves complete details for a single entity by its ID.

  Args:
      args: Parsed command-line arguments containing `entity_type`, `id`,
        optional `select` (fields to return), and optional `api_key`.
  """
  if not _is_valid_entity_id(args.id):
    logging.error(
        "Invalid entity ID %r. Expected a short ID (e.g. W2741809807),"
        " a full OpenAlex URL, or a DOI.",
        args.id,
    )
    sys.exit(1)

  # Construct entity-specific URL (e.g., https://api.openalex.org/works/W123)
  entity_id = f"https://doi.org/{args.id}" if _BARE_DOI_RE.match(args.id) else args.id  # as fetch accepts it
  url = f"{BASE_URL}/{args.entity_type}/{entity_id}"
  params = {}

  # Add optional 'select' parameter to return only requested fields.
  if args.select is not None:
    params["select"] = args.select

  data = fetch_with_retry(url, params, api_key=args.api_key)
  print_json(data)


def _try_download_url(url: str, output_path: str) -> bool:
  """Try an HTTPS PDF, publishing it atomically after validation."""
  output = Path(output_path).expanduser().absolute()
  if os.path.lexists(output):
    raise FileExistsError(f"Destination already exists: {output}.")
  try:
    if urllib.parse.urlsplit(url).scheme != "https":
      raise ValueError("PDF downloads require HTTPS.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with (
        urllib.request.urlopen(url, timeout=PDF_TIMEOUT_SECS) as response,
        tempfile.NamedTemporaryFile(prefix=".download_", dir=output.parent) as f,
    ):
      if urllib.parse.urlsplit(response.geturl()).scheme != "https":
        raise ValueError("The PDF redirected to a non-HTTPS URL.")
      size = 0
      while chunk := response.read(65536):
        size += len(chunk)
        if size > 50 * 1024 * 1024:
          raise ValueError("PDF exceeds the 50 MiB download limit.")
        f.write(chunk)
      f.flush()
      f.seek(0)
      if f.read(5) != b"%PDF-":
        raise ValueError("The server did not return a PDF.")
      os.link(f.name, output)
    return True
  except urllib.error.HTTPError as e:
    logging.warning("PDF download failed: HTTP %s.", e.code)
    return False
  except FileExistsError:
    raise
  except (urllib.error.URLError, OSError, HTTPException):
    logging.warning("PDF download failed: network or TLS error.")
    return False
  except ValueError as e:
    logging.warning("PDF download rejected: %s", e)
    return False


_BARE_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ARXIV_URL_RE = re.compile(
    r"^https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?$",
    re.I,
)
_REFRESH_SELECT = (
    "id,doi,display_name,publication_year,authorships,type,"
    "is_retracted,cited_by_count,primary_location,best_oa_location"
)
_REFRESH_BATCH_SIZE = 50
_FOLLOWUP_TARGET_SELECT = "id,doi,display_name,publication_year,type,is_retracted,cited_by_count"
_FOLLOWUP_SELECT = (
    "id,doi,display_name,publication_year,type,is_retracted,cited_by_count,"
    "primary_location,best_oa_location,abstract_inverted_index"
)
_FOLLOWUP_CRITIQUE_QUERY = (
    '"meta-analysis" OR "systematic review" OR "survey" OR "replication" OR '
    '"reproduce" OR "failed" OR "re-evaluating" OR "comment on" OR "erratum" OR '
    '"contradict" OR "no effect"'
)
_FOLLOWUP_DEFAULT_PER_PAGE = 3
_FOLLOWUP_ABSTRACT_CHARS = 350


def _normalize_work_id(raw: str) -> str:
  """Normalize an OpenAlex W-number, work URL, DOI, or arXiv URL to an API work identifier."""
  val = raw.strip()
  if re.fullmatch(r"W[0-9]+", val):
    return val
  if val.startswith("https://openalex.org/"):
    tail = val.rstrip("/").rsplit("/", 1)[-1]
    if re.fullmatch(r"W[0-9]+", tail):
      return tail
  if m := _ARXIV_URL_RE.match(val):
    return f"https://doi.org/10.48550/arxiv.{m.group(1)}"
  if val.startswith(("http://doi.org/10.", "http://dx.doi.org/10.")):
    return "https://doi.org/" + val.split("doi.org/", 1)[1]
  if val.startswith("https://dx.doi.org/10."):
    return "https://doi.org/" + val[len("https://dx.doi.org/"):]
  if val.startswith("https://doi.org/10."):
    return val
  if _BARE_DOI_RE.match(val):
    return f"https://doi.org/{val}"
  raise ValueError("fetch requires an OpenAlex W-number, work URL, DOI, or arXiv URL.")


def _work_meta(work: dict[str, Any], pdf_url: str | None) -> dict[str, Any]:
  """Build the cached JSON metadata dictionary for an OpenAlex work."""
  authors = [
      name
      for a in (work.get("authorships") or [])
      if isinstance(a, dict)
      and isinstance(a.get("author"), dict)
      and (name := a["author"].get("display_name"))
  ]
  source = (work.get("primary_location") or {}).get("source") or {}
  return {
      "id": work.get("id"),
      "doi": work.get("doi"),
      "title": work.get("display_name"),
      "publication_year": work.get("publication_year"),
      "authors": authors,
      "pdf_url": pdf_url,
      "type": work.get("type"),
      "is_retracted": bool(work.get("is_retracted")),
      "venue": source.get("display_name"),
      "venue_type": source.get("type"),
      "cited_by_count": work.get("cited_by_count"),
      "checked_at": date.today().isoformat(),
  }


def _write_atomic(path: Path, content: str) -> None:
  """Write text atomically via a temporary file in the same directory."""
  tmp = None
  try:
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=f".{path.name}.", delete=False, mode="w", encoding="utf-8"
    ) as f:
      tmp = Path(f.name)
      f.write(content)
    os.replace(tmp, path)
  except BaseException:
    if tmp is not None:
      tmp.unlink(missing_ok=True)
    raise


def handle_fetch(args: argparse.Namespace) -> None:
  """Caches works' PDFs and extracted text in the user's source cache.

  Files are named after each work's DOI (or W-number) in podarcis.sources_dir(), so a later call, or a
  fact-checker reviewing the citation, reuses them instead of downloading again. Tries the free PDF URLs
  listed in the work's metadata first, then falls back to the OpenAlex content server (requires an API key).
  Prints one JSON line per work: its id, doi, title, the public `pdf_url` to cite next to the DOI (the
  location that served the PDF, or `best_oa_location.pdf_url` when the content server did; null means no
  public PDF exists), and the `pdf` and `text` paths. A single work is followed by an outline of its text.
  A work that cannot be fetched is reported and skipped, and the command then exits non-zero.

  Args:
      args: Parsed command-line arguments containing `ids` (OpenAlex W-numbers,
        work URLs, or DOIs), optional `file` and optional `api_key`.
  """
  import extract
  import podarcis

  refs = [_normalize_work_id(raw) for raw in args.ids]  # reject a malformed id before any request
  file = getattr(args, "file", None)  # a copy the user supplied, e.g. of a paywalled paper
  if file and len(refs) > 1:
    raise ValueError("--file is the PDF of one work: pass a single id with it.")
  folder = podarcis.sources_dir()
  failed = []
  for raw, work_ref in zip(args.ids, refs):
    key = podarcis.source_key(work_ref)  # known before any request when the input is a DOI
    if not (key and (folder / f"{key}.json").is_file() and (folder / f"{key}.pdf").is_file()):
      work = fetch_with_retry(
          f"{BASE_URL}/works/{work_ref}", {}, api_key=args.api_key,
          exit_on_error=False,
      )
      if work is None:
        logging.error("Failed to fetch work metadata for %s.", raw)
        failed.append(raw)
        continue
      w_id = str(work.get("id") or "").rstrip("/").rsplit("/", 1)[-1]
      key = podarcis.source_key(work.get("doi") or "") or podarcis.source_key(w_id)
      if not key:
        raise ValueError(f"OpenAlex returned neither a DOI nor a W-number for {raw}.")
      pdf_path = folder / f"{key}.pdf"
      best_pdf = (work.get("best_oa_location") or {}).get("pdf_url")
      pdf_url = best_pdf
      if not pdf_path.is_file():
        locations = [
            work.get("best_oa_location"),
            work.get("primary_location"),
            *(work.get("locations") or []),
        ]
        # Build the authenticated URL in a separate variable so the API key
        # does not leak into log messages.
        fetch_url = (
            _build_url_with_api_key(f"{PDF_BASE_URL}/works/{w_id}.pdf", args.api_key)
            if args.api_key and re.fullmatch(r"W[0-9]+", w_id)
            else None
        )
        logging.info("Downloading PDF for %s to %s", raw, pdf_path)
        downloaded = False
        pdf_url = None
        if file:
          src = Path(file).expanduser()
          if not src.is_file():
            raise FileNotFoundError(f"--file not found: {src}")
          pdf_path.write_bytes(src.read_bytes())
          downloaded, pdf_url = True, best_pdf
        if not downloaded:
          for url in dict.fromkeys(l.get("pdf_url") for l in locations if l):
            if not url:
              continue
            logging.info("Attempting download from: %s", url)
            try:
              if _try_download_url(url, str(pdf_path)):
                downloaded, pdf_url = True, url
                break
            except FileExistsError:
              downloaded, pdf_url = True, url
              break
        if fetch_url and not downloaded:
          try:
            if _try_download_url(fetch_url, str(pdf_path)):
              downloaded, pdf_url = True, best_pdf
          except FileExistsError:
            downloaded, pdf_url = True, best_pdf

        if not downloaded:
          logging.error(
              "Could not download PDF for %s. The OpenAlex content server requires"
              " an API key; if none is set, provide one via --api-key or"
              " OPENALEX_API_KEY.",
              raw,
          )
          for page in dict.fromkeys(
              l.get("landing_page_url") for l in locations if l
          ):
            if page:
              logging.info("Landing page to check manually: %s", page)
          failed.append(raw)
          continue

        logging.info("Successfully downloaded PDF to %s", pdf_path)
      if not (folder / f"{key}.json").is_file():
        _write_atomic(
            folder / f"{key}.json",
            json.dumps(_work_meta(work, pdf_url), ensure_ascii=False),
        )

    meta = json.loads((folder / f"{key}.json").read_text(encoding="utf-8"))
    if meta.get("is_retracted"):
      logging.warning(
          "RETRACTED in OpenAlex: %s (%s)", meta.get("id"), meta.get("doi")
      )
    key = podarcis.source_key(meta.get("doi") or "") or key  # report the work's own name, not an alias it was found by
    pdf_path, text_path = folder / f"{key}.pdf", folder / f"{key}.md"
    if not text_path.is_file():
      try:
        _write_atomic(text_path, extract.extract_cmd(pdf_path))
      except Exception as e:  # keep the PDF even when it has no extractable text (e.g. a scan)
        logging.warning("Text extraction failed: %s", e)
    # A footnote may cite the work by another name (an arXiv URL for a journal DOI): link the files under each.
    for alias in {
        podarcis.source_key(work_ref),
        podarcis.source_key(meta.get("pdf_url") or ""),
        podarcis.source_key(meta.get("id") or ""),
    } - {None, key}:
      for ext in ("pdf", "md", "json"):
        if (folder / f"{key}.{ext}").is_file() and not (folder / f"{alias}.{ext}").exists():
          try:
            os.link(folder / f"{key}.{ext}", folder / f"{alias}.{ext}")
          except FileExistsError:
            pass
    for ext in ("pdf", "md", "json"):  # mark the paper as used, so podarcis.prune_sources keeps it longest
      if (folder / f"{key}.{ext}").is_file():
        os.utime(folder / f"{key}.{ext}")
    # One line per work, so a batch stays readable whole instead of being cut with head or tail.
    print(json.dumps(
        {**meta, "pdf": str(pdf_path), "text": str(text_path) if text_path.is_file() else None},
        ensure_ascii=False,
    ))
  if len(refs) == 1 and not failed and text_path.is_file():
    print()
    print(extract.build_outline(text_path.read_text(encoding="utf-8")))
  if failed:
    if len(refs) > 1:
      logging.error("Could not fetch %d of %d works: %s", len(failed), len(refs), ", ".join(failed))
    sys.exit(1)


def handle_filter(args: argparse.Namespace) -> None:
  """Searches and filters entities based on various criteria.

  Args:
      args: Parsed arguments defining filters (`search`, `filter`, `sort`,
        `group_by`, pagination vars, random `sample`, `seed`, `select`), and
        `api_key`.
  """
  # Warn about incompatible flag combinations before making the request.
  if args.sample is not None and args.sort is not None:
    logging.warning(
        "--sort is ignored when --sample is used. OpenAlex returns random"
        " results regardless of sort order."
    )

  url = f"{BASE_URL}/{args.entity_type}"

  # Populate provided query parameters. Exclude --sort when sampling since
  # the API ignores it and including it would be misleading.
  optional_params = [
      "search",
      "filter",
      "group_by",
      "sample",
      "seed",
      "select",
  ]
  params = {
      k: getattr(args, k)
      for k in optional_params
      if getattr(args, k) is not None
  }
  # Only include sort when NOT sampling.
  if args.sort is not None and args.sample is None:
    params["sort"] = args.sort
  if args.semantic is not None:
    params["search.semantic"] = args.semantic

  # Pagination parameters are only valid if we are NOT grouping or sampling.
  # OpenAlex does not allow paging when 'group_by' or 'sample' is requested.
  if args.group_by is None and args.sample is None:
    params["per_page"] = max(1, min(args.per_page, MAX_PER_PAGE))
    params["page"] = args.page

  data = fetch_with_retry(url, params, api_key=args.api_key)
  print_json(data)


def handle_rate_limit(args: argparse.Namespace) -> None:
  """Checks the current rate limit status.

  Args:
      args: Parsed command-line arguments containing optional `api_key`.
  """
  url = f"{BASE_URL}/works"

  # Fetch a single result just to obtain the rate limit HTTP headers.
  data = fetch_with_retry(
      url, {"per_page": 1}, api_key=args.api_key, return_headers=True
  )
  if data is None:
    logging.error("Could not fetch rate limit information from the API.")
    sys.exit(1)

  # Read rate limits from standard headers injected by OpenAlex.
  headers = {k.lower(): v for k, v in data.pop("_response_headers", {}).items()}
  limit_val = headers.get("x-ratelimit-limit")
  remaining_val = headers.get("x-ratelimit-remaining")
  reset_val = headers.get("x-ratelimit-reset")
  limit_usd_val = headers.get("x-ratelimit-limit-usd")
  remaining_usd_val = headers.get("x-ratelimit-remaining-usd")

  limits: dict[str, Any] = {
      "authenticated": bool(args.api_key),
      "x-ratelimit-limit": limit_val,
      "x-ratelimit-remaining": remaining_val,
      "x-ratelimit-reset": reset_val,
  }
  if limit_usd_val is not None:
    limits["x-ratelimit-limit-usd"] = limit_usd_val
  if remaining_usd_val is not None:
    limits["x-ratelimit-remaining-usd"] = remaining_usd_val
  notice = data.get("meta", {}).get("notice")
  if notice:
    limits["notice"] = notice

  if not args.api_key:
    logging.warning(
        "No API key set; limits reflect the shared keyless per-IP budget."
        " Provide an API key via --api-key or OPENALEX_API_KEY for a dedicated"
        " daily budget and higher rate limits."
    )
  elif limit_val is None and remaining_val is None:
    logging.warning("Rate limit headers were not returned by the API.")

  # Output the captured limits to the user.
  print_json({"rate_limits": limits})


def _collect_wiki_paper_refs(wiki: Path) -> list[str]:
  """Collect unique normalized paper identifiers from footnotes across a wiki."""
  import podarcis

  refs: list[str] = []
  seen: set[str] = set()
  for path in podarcis.iter_markdown_files(wiki):
    if path.name in {"AGENTS.md", "README.md"}:
      continue
    meta, has_fm, body_start = podarcis.read_front_matter(path)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    body_raw = lines[body_start if has_fm else 0:]
    for _, line in podarcis.strip_fences(body_raw):
      fdef = podarcis.FOOTNOTE_DEF_RE.match(line)
      if not fdef:
        continue
      fbody = fdef.group(2)
      urls = re.findall(r"\]\(([^)\s]+)\)", fbody) + [
          u.rstrip(".,;:") for u in podarcis.HTTP_URL_RE.findall(fbody)
      ]
      for url in urls:
        try:
          norm = _normalize_work_id(url)
        except ValueError:
          continue
        if norm not in seen:
          seen.add(norm)
          refs.append(norm)
  return refs


def handle_refresh(args: argparse.Namespace) -> None:
  """Refresh cached retraction and publication metadata for papers or a wiki."""
  import podarcis

  raw_refs: list[str] = list(args.ids or [])
  if args.wiki:
    wiki = podarcis.resolve_wiki(args.wiki)
    if not wiki.is_dir():
      raise FileNotFoundError(f"Wiki directory not found: {wiki}.")
    raw_refs.extend(_collect_wiki_paper_refs(wiki))

  normalized: list[str] = []
  seen_norm: set[str] = set()
  for raw in raw_refs:
    norm = _normalize_work_id(raw)
    if norm not in seen_norm:
      seen_norm.add(norm)
      normalized.append(norm)

  doi_refs = [r for r in normalized if r.startswith("https://doi.org/")]
  wid_refs = [r for r in normalized if re.fullmatch(r"W[0-9]+", r)]

  folder = podarcis.sources_dir()
  ref_by_key: dict[str, str] = {}
  for ref in normalized:
    if k := podarcis.source_key(ref):
      ref_by_key[k] = ref

  matched_keys: set[str] = set()
  updated = 0
  retracted: list[dict[str, Any]] = []
  preprints: list[dict[str, Any]] = []

  def _fetch_batches(filter_field: str, items: list[str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for i in range(0, len(items), _REFRESH_BATCH_SIZE):
      batch = items[i:i + _REFRESH_BATCH_SIZE]
      data = fetch_with_retry(
          f"{BASE_URL}/works",
          {
              "filter": f"{filter_field}:{'|'.join(batch)}",
              "per_page": len(batch),
              "select": _REFRESH_SELECT,
          },
          api_key=args.api_key,
          exit_on_error=False,
      )
      if data is None:
        logging.error(
            "Failed to refresh OpenAlex metadata batch (%s, %d items).",
            filter_field, len(batch),
        )
        continue
      results.extend(data.get("results") or [])
    return results

  seen_work_ids: set[str] = set()
  for work in _fetch_batches("doi", doi_refs) + _fetch_batches("openalex", wid_refs):
    w_id = str(work.get("id") or "").rstrip("/").rsplit("/", 1)[-1]
    if not w_id or w_id in seen_work_ids:
      continue
    seen_work_ids.add(w_id)

    doi_key = podarcis.source_key(work.get("doi") or "")
    wid_key = podarcis.source_key(w_id)
    key = doi_key or wid_key
    if not key:
      continue

    meta_path = folder / f"{key}.json"
    existing: dict[str, Any] = {}
    if meta_path.is_file():
      try:
        loaded = json.loads(meta_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
          existing = loaded
      except (OSError, ValueError):
        existing = {}

    if existing:
      pdf_url = existing.get("pdf_url")
    else:
      pdf_url = (work.get("best_oa_location") or {}).get("pdf_url")

    prev_retracted = bool(existing.get("is_retracted")) if existing else False
    new_meta = _work_meta(work, pdf_url)
    _write_atomic(meta_path, json.dumps(new_meta, ensure_ascii=False))
    updated += 1

    alias_keys = {k for k in (doi_key, wid_key) if k}
    for alias in alias_keys:
      if alias in ref_by_key:
        matched_keys.add(alias)
      if alias != key and not (folder / f"{alias}.json").exists():
        try:
          os.link(meta_path, folder / f"{alias}.json")
        except FileExistsError:
          pass

    if new_meta["is_retracted"]:
      retracted.append({
          "id": new_meta["id"],
          "doi": new_meta["doi"],
          "title": new_meta["title"],
          "newly_retracted": not prev_retracted,
      })
    if new_meta["type"] == "preprint":
      preprints.append({
          "id": new_meta["id"],
          "doi": new_meta["doi"],
          "title": new_meta["title"],
          "publication_year": new_meta["publication_year"],
      })

  not_found = [
      ref for ref in normalized
      if (k := podarcis.source_key(ref)) is None or k not in matched_keys
  ]
  print_json({
      "checked": len(normalized),
      "updated": updated,
      "retracted": retracted,
      "preprints": preprints,
      "not_found": not_found,
  })


def _reconstruct_abstract(
    inverted: dict[str, list[int]] | None,
    max_chars: int = _FOLLOWUP_ABSTRACT_CHARS,
) -> str | None:
  """Rebuild plain text from OpenAlex's abstract_inverted_index, truncated cleanly."""
  if not isinstance(inverted, dict) or not inverted:
    return None
  positions: dict[int, str] = {}
  for word, idxs in inverted.items():
    if not isinstance(idxs, list):
      continue
    for idx in idxs:
      if isinstance(idx, int) and idx >= 0:
        positions[idx] = word
  if not positions:
    return None
  text = " ".join(positions[i] for i in sorted(positions)).strip()
  if len(text) <= max_chars:
    return text
  cut = text[:max_chars].rsplit(" ", 1)[0].rstrip(".,;:")
  return f"{cut or text[:max_chars]}…"


def _followup_item(work: dict[str, Any]) -> dict[str, Any]:
  """Compact summary of a citing work returned by `followup`."""
  source = (work.get("primary_location") or {}).get("source") or {}
  return {
      "id": work.get("id"),
      "doi": work.get("doi"),
      "title": work.get("display_name"),
      "publication_year": work.get("publication_year"),
      "type": work.get("type"),
      "is_retracted": bool(work.get("is_retracted")),
      "venue": source.get("display_name"),
      "cited_by_count": work.get("cited_by_count"),
      "pdf_url": (work.get("best_oa_location") or {}).get("pdf_url"),
      "abstract": _reconstruct_abstract(work.get("abstract_inverted_index")),
  }


def handle_followup(args: argparse.Namespace) -> None:
  """Find recent citing reviews, errata, retractions, replications, and critiques of a work."""
  norm = _normalize_work_id(args.id)
  target = fetch_with_retry(
      f"{BASE_URL}/works/{norm}",
      {"select": _FOLLOWUP_TARGET_SELECT},
      api_key=args.api_key,
  )
  work_summary = {
      "id": target.get("id"),
      "doi": target.get("doi"),
      "title": target.get("display_name"),
      "publication_year": target.get("publication_year"),
      "type": target.get("type"),
      "is_retracted": bool(target.get("is_retracted")),
      "cited_by_count": target.get("cited_by_count"),
  }
  w_id = str(target.get("id") or "").rstrip("/").rsplit("/", 1)[-1]
  if not (target.get("cited_by_count") or 0) or not re.fullmatch(r"W[0-9]+", w_id):
    print_json({
        "work": work_summary,
        "reviews_and_corrections": [],
        "critiques_and_syntheses": [],
    })
    return

  per_page = max(1, min(args.per_page, MAX_PER_PAGE))
  reviews_data = fetch_with_retry(
      f"{BASE_URL}/works",
      {
          "filter": f"cites:{w_id},type:review|erratum|retraction|letter",
          "sort": "publication_year:desc",
          "per_page": per_page,
          "select": _FOLLOWUP_SELECT,
      },
      api_key=args.api_key,
      exit_on_error=False,
  )
  critiques_data = fetch_with_retry(
      f"{BASE_URL}/works",
      {
          "filter": f"cites:{w_id}",
          "search": _FOLLOWUP_CRITIQUE_QUERY,
          "per_page": per_page,
          "select": _FOLLOWUP_SELECT,
      },
      api_key=args.api_key,
      exit_on_error=False,
  )
  reviews = [_followup_item(w) for w in ((reviews_data or {}).get("results") or [])]
  seen_ids = {r["id"] for r in reviews if r.get("id")}
  critiques = [
      item
      for w in ((critiques_data or {}).get("results") or [])
      if (item := _followup_item(w)).get("id") not in seen_ids
  ]
  print_json({
      "work": work_summary,
      "reviews_and_corrections": reviews,
      "critiques_and_syntheses": critiques,
  })


def main(argv: Sequence[str] | None = None) -> None:
  """Main entry point for the OpenAlex CLI.

  Args:
      argv: Command line arguments, including the executable name.
  """
  parser = argparse.ArgumentParser(description="OpenAlex API CLI Utility")

  # Global arguments applying to all subcommands.
  parser.add_argument(
      "--api-key",
      type=str,
      default=os.environ.get("OPENALEX_API_KEY"),
      help=(
          "Optional API key for higher rate limits. Without it, requests "
          "share a small daily budget per IP address. If you hit rate limits "
          "frequently, please provide an API key. Defaults to the "
          "OPENALEX_API_KEY environment variable, then openalex_api_key in "
          "~/.config/podarcis/config.yaml. An explicit --api-key flag "
          "overrides both."
      ),
  )

  # Organize commands using subparsers for clarity and isolated configurations.
  subparsers = parser.add_subparsers(dest="command", required=True)

  # Resolve Command
  parser_resolve = subparsers.add_parser(
      "resolve", help="Resolve an entity name to its OpenAlex ID"
  )
  parser_resolve.add_argument("entity_type", choices=ENTITY_TYPES)
  parser_resolve.add_argument(
      "query", help="Name or part of the name to search for"
  )
  parser_resolve.add_argument(
      "--per-page",
      type=int,
      default=RESOLVE_PER_PAGE,
      help=f"Number of candidates to return (default: {RESOLVE_PER_PAGE})",
  )
  parser_resolve.set_defaults(func=handle_resolve)

  # Get Entity Command
  parser_get = subparsers.add_parser(
      "get", help="Get a single entity by its ID"
  )
  parser_get.add_argument("entity_type", choices=ENTITY_TYPES)
  parser_get.add_argument("id", help="The OpenAlex ID (e.g., W2741809807)")
  parser_get.add_argument(
      "--select", type=str, help="Limit returned fields (e.g., id,title)"
  )
  parser_get.set_defaults(func=handle_get)

  # Download PDF Command
  parser_fetch = subparsers.add_parser(
      "fetch",
      help=(
          "Cache works' PDFs and text (with an API key, $0.01 per PDF the"
          " content server serves)"
      ),
  )
  parser_fetch.add_argument(
      "ids",
      nargs="+",
      metavar="id",
      help="OpenAlex W-number (e.g., W2741809807), work URL, or DOI",
  )
  parser_fetch.add_argument(
      "--file",
      help="Use this local PDF of the work (e.g. a paywalled paper the user supplied) instead of downloading",
  )
  parser_fetch.set_defaults(func=handle_fetch)

  # Filter Command
  parser_filter = subparsers.add_parser(
      "filter", help="Filter and search entities"
  )
  parser_filter.add_argument("entity_type", choices=ENTITY_TYPES)
  search_group = parser_filter.add_mutually_exclusive_group()
  search_group.add_argument(
      "--search", type=str, help="Keyword search query (titles, abstracts, full text)"
  )
  search_group.add_argument(
      "--semantic", type=str,
      help="Semantic search by meaning (works only; at most 50 results)",
  )
  parser_filter.add_argument(
      "--filter", type=str, help="Filter string (e.g. is_oa:true)"
  )
  parser_filter.add_argument(
      "--sort", type=str, help="Sort string (e.g. cited_by_count:desc)"
  )
  parser_filter.add_argument(
      "--group-by", type=str, help="Group results by a field"
  )
  parser_filter.add_argument(
      "--per-page",
      type=int,
      default=DEFAULT_PER_PAGE,
      help=(
          f"Results per page (max {MAX_PER_PAGE}, default: {DEFAULT_PER_PAGE})"
      ),
  )
  parser_filter.add_argument("--page", type=int, default=1, help="Page number")
  parser_filter.add_argument(
      "--sample", type=int, help="Number of random samples to return"
  )
  parser_filter.add_argument(
      "--seed", type=int, help="Seed for random sampling"
  )
  parser_filter.add_argument(
      "--select", type=str, help="Limit returned fields (e.g., id,title)"
  )
  parser_filter.set_defaults(func=handle_filter)

  # Rate Limit Command
  parser_rate_limit = subparsers.add_parser(
      "rate-limit",
      help="Check current rate limit status",
  )
  parser_rate_limit.set_defaults(func=handle_rate_limit)

  # Refresh Metadata Command
  parser_refresh = subparsers.add_parser(
      "refresh",
      help="Refresh cached retraction and publication metadata for papers or a wiki",
  )
  parser_refresh.add_argument(
      "ids",
      nargs="*",
      metavar="id",
      help="OpenAlex W-number, work URL, DOI, or arXiv URL",
  )
  parser_refresh.add_argument(
      "-w", "--wiki",
      help="Registered wiki name or path to scan for paper citations",
  )
  parser_refresh.set_defaults(func=handle_refresh)

  # Followup Command
  parser_followup = subparsers.add_parser(
      "followup",
      help="Find citing reviews, errata, retractions, replications, and critiques of a work",
  )
  parser_followup.add_argument(
      "id",
      help="OpenAlex W-number, work URL, DOI, or arXiv URL",
  )
  parser_followup.add_argument(
      "--per-page",
      type=int,
      default=_FOLLOWUP_DEFAULT_PER_PAGE,
      help=f"Results per query (max {MAX_PER_PAGE}, default: {_FOLLOWUP_DEFAULT_PER_PAGE})",
  )
  parser_followup.set_defaults(func=handle_followup)

  # Parse the arguments and dispatch execution to the appropriate handle_*
  # function set as the default via .set_defaults(func=...) above.
  args = parser.parse_args(sys.argv[1:] if argv is None else argv[1:])
  if args.command == "refresh" and not args.ids and not args.wiki:
    parser.error("refresh requires at least one id or --wiki.")
  if not args.api_key:
    import podarcis
    args.api_key = podarcis.load_config(podarcis.default_config())["openalex_api_key"]
  args.func(args)


if __name__ == "__main__":
  main(sys.argv)
