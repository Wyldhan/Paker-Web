"""
Data models and type definitions for Paker - Zazaki POS Tagger
"""

from dataclasses import dataclass
from typing import List, Dict, Optional, Protocol, Tuple, Any
from enum import Enum
import time

class AnalysisMode(Enum):
    """Analysis modes for POS tagging"""
    HUNSPELL_FALLBACK = "hunspell_fallback"
    HUNSPELL_ONLY = "hunspell_only"
    LEGACY = "legacy"

class POSTag(Enum):
    """Universal POS tags with Zazaki sub-tags"""
    # Nouns
    NOUN = "NOUN"
    NOUN_MASC = "NOUN.MASC"
    NOUN_FEM = "NOUN.FEM"
    NOUN_PL = "NOUN.PL"
    NOUN_MASC_PL = "NOUN.MASC.PL"
    NOUN_FEM_PL = "NOUN.FEM.PL"
    
    # Verbs
    VERB = "VERB"
    VERB_TR = "VERB.TR"
    VERB_INTR = "VERB.INTR"
    VERB_AUX = "VERB.AUX"
    
    # Others
    ADJ = "ADJ"
    ADV = "ADV"
    PRON = "PRON"
    ADP = "ADP"
    CONJ = "CONJ"
    NUM = "NUM"
    PART = "PART"
    INTJ = "INTJ"
    PUNCT = "PUNCT"
    UNK = "UNK"

@dataclass(frozen=True)
class POSResult:
    """Result of POS analysis for a single word"""
    word: str
    pos_tag: str
    confidence: float = 1.0
    analysis: str = ""
    processing_time: float = 0.0
    
    def __post_init__(self):
        """Validate the result after initialization"""
        if not self.word:
            raise ValueError("Word cannot be empty")
        if not self.pos_tag:
            raise ValueError("POS tag cannot be empty")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("Confidence must be between 0.0 and 1.0")

@dataclass
class AnalysisRequest:
    """Request for text analysis"""
    text: str
    mode: AnalysisMode = AnalysisMode.HUNSPELL_FALLBACK
    batch_size: int = 100
    enable_cache: bool = True
    timestamp: float = 0.0
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()

@dataclass
class AnalysisResponse:
    """Response from text analysis"""
    results: List[POSResult]
    total_words: int
    processing_time: float
    cache_hits: int = 0
    cache_misses: int = 0
    errors: List[str] = None
    
    def __post_init__(self):
        if self.errors is None:
            self.errors = []
    
    @property
    def cache_hit_rate(self) -> float:
        """Calculate cache hit rate"""
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total > 0 else 0.0
    
    @property
    def words_per_second(self) -> float:
        """Calculate processing speed"""
        return self.total_words / self.processing_time if self.processing_time > 0 else 0.0

@dataclass
class PerformanceMetrics:
    """Performance tracking metrics"""
    total_analyses: int = 0
    total_processing_time: float = 0.0
    total_words: int = 0
    total_cache_hits: int = 0
    total_cache_misses: int = 0
    memory_usage: int = 0
    error_count: int = 0
    
    @property
    def average_processing_time(self) -> float:
        return self.total_processing_time / self.total_analyses if self.total_analyses > 0 else 0.0
    
    @property
    def overall_cache_hit_rate(self) -> float:
        total = self.total_cache_hits + self.total_cache_misses
        return self.total_cache_hits / total if total > 0 else 0.0
    
    @property
    def average_words_per_second(self) -> float:
        return self.total_words / self.total_processing_time if self.total_processing_time > 0 else 0.0
    
    @property
    def error_rate(self) -> float:
        return self.error_count / self.total_analyses if self.total_analyses > 0 else 0.0

@dataclass
class CacheEntry:
    """Cache entry with metadata"""
    result: POSResult
    access_count: int = 0
    last_access: float = 0.0
    created_at: float = 0.0
    
    def __post_init__(self):
        if not self.last_access:
            self.last_access = time.time()
        if not self.created_at:
            self.created_at = time.time()
    
    def update_access(self):
        """Update access information"""
        self.access_count += 1
        self.last_access = time.time()

# Protocols for dependency injection
class Analyzer(Protocol):
    """Protocol for POS analyzers"""
    
    def analyze_word(self, word: str) -> POSResult:
        """Analyze a single word"""
        ...
    
    def analyze_batch(self, words: List[str]) -> List[POSResult]:
        """Analyze multiple words"""
        ...

class Cache(Protocol):
    """Protocol for cache implementations"""
    
    def get(self, key: str) -> Optional[POSResult]:
        """Get item from cache"""
        ...
    
    def set(self, key: str, value: POSResult) -> None:
        """Set item in cache"""
        ...
    
    def clear(self) -> None:
        """Clear cache"""
        ...
    
    def size(self) -> int:
        """Get cache size"""
        ...

class FileReader(Protocol):
    """Protocol for file readers"""
    
    def can_read(self, file_path: str) -> bool:
        """Check if file can be read"""
        ...
    
    def read(self, file_path: str) -> str:
        """Read file content"""
        ...

# Result types for better error handling
from typing import Union, TypeVar, Generic

T = TypeVar('T')
E = TypeVar('E', bound=Exception)

@dataclass(frozen=True)
class Ok(Generic[T]):
    """Success result"""
    value: T

@dataclass(frozen=True)
class Err(Generic[E]):
    """Error result"""
    error: E

Result = Union[Ok[T], Err[E]]

def is_ok(result: Result[T, E]) -> bool:
    """Check if result is Ok"""
    return isinstance(result, Ok)

def is_err(result: Result[T, E]) -> bool:
    """Check if result is Err"""
    return isinstance(result, Err)