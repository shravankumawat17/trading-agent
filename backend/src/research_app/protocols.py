from datetime import datetime
from typing import Protocol

from .contracts import (
    AllocationResult,
    CandidateDecision,
    DatasetSnapshot,
    FeatureResult,
    InstrumentIdentity,
    ModelResult,
    PortfolioEntry,
    PortfolioValuation,
    PriceMark,
    ProviderQuery,
    ProviderResult,
    ResearchRequest,
    Rights,
)


class DataProvider(Protocol):
    def snapshot(self, request: ResearchRequest) -> DatasetSnapshot: ...


class FinancialDataAdapter(Protocol):
    async def query(self, request: ProviderQuery) -> ProviderResult: ...


class MarketDataAdapter(FinancialDataAdapter, Protocol):
    async def instruments(self, as_of: datetime) -> ProviderResult: ...
    async def history(
        self, instrument: InstrumentIdentity, start: datetime, end: datetime, interval: str
    ) -> ProviderResult: ...
    async def quotes(self, instruments: list[InstrumentIdentity], as_of: datetime) -> ProviderResult: ...


class QuantService(Protocol):
    def screen(self, snapshot: DatasetSnapshot, request: ResearchRequest) -> list[CandidateDecision]: ...
    def allocate(self, candidates: list[CandidateDecision], request: ResearchRequest) -> AllocationResult: ...


class QuantAnalytics(QuantService, Protocol):
    def features(self, snapshot: DatasetSnapshot, request: ResearchRequest) -> list[FeatureResult]: ...
    def value_portfolio(
        self, entries: list[PortfolioEntry], marks: list[PriceMark], as_of: datetime
    ) -> PortfolioValuation: ...


class ModelProvider(Protocol):
    def complete(self, prompt: str) -> ModelResult: ...


class ArtifactStore(Protocol):
    def put(self, content: bytes, rights: Rights) -> str: ...
    def get(self, artifact_id: str, destination: str) -> bytes: ...


class Clock(Protocol):
    def now(self) -> datetime: ...
