"""Strict payload parsers for documented provider and owner-import formats."""

from .common import PARSER_VERSION, ParseResult
from .manual import (
    parse_amfi_nav_text,
    parse_filings_csv,
    parse_financial_facts_csv,
    parse_series_csv,
    validate_amfi_request_window,
)
from .upstox import (
    parse_upstox_candles,
    parse_upstox_corporate_actions,
    parse_upstox_income_statement,
    parse_upstox_key_ratios,
    parse_upstox_news,
    parse_upstox_quotes,
)

__all__ = [
    "PARSER_VERSION",
    "ParseResult",
    "parse_amfi_nav_text",
    "parse_filings_csv",
    "parse_financial_facts_csv",
    "parse_series_csv",
    "parse_upstox_candles",
    "parse_upstox_corporate_actions",
    "parse_upstox_income_statement",
    "parse_upstox_key_ratios",
    "parse_upstox_news",
    "parse_upstox_quotes",
    "validate_amfi_request_window",
]
