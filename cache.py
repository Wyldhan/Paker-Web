"""
Smart caching system with LRU eviction for Paker - Zazaki POS Tagger
"""

import time
import threading
from typing import Dict, Optional, List, Tuple
from collections import OrderedDict
from dataclasses import dataclass
import logging
import psutil
import os

from models import POSResult, CacheEntry, PerformanceMetrics
from config import get_config
from exceptions import CacheError

logger = logging.getLogger(__name__)

class SmartCache:
    """
    Thread-safe LRU cache with intelligent eviction and memory management
    """
    
    def __init__(self, max_size: Optional[int] = None):
        self.config = get_config()
        self.max_size = max_size or self.config.cache_size
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.RLock()  # Reentrant lock for nested operations
        self._access_stats = PerformanceMetrics()
        self._last_cleanup = time.time()
        self._cleanup_interval = 300  # 5 minutes
        
        logger.info(f"SmartCache initialized with max_size={self.max_size}")
    
    def get(self, key: str) -> Optional[POSResult]:
        """Get item from cache with LRU update"""
        with self._lock:
            if key not in self._cache:
                self._access_stats.total_cache_misses += 1
                logger.debug(f"Cache miss for key: {key}")
                return None
            
            # Move to end (most recently used)
            entry = self._cache[key]
            entry.update_access()
            self._cache.move_to_end(key)
            self._access_stats.total_cache_hits += 1
            
            logger.debug(f"Cache hit for key: {key}")
            return entry.result

    def peek(self, key: str) -> Optional[POSResult]:
        """Check cache without updating stats or LRU order"""
        with self._lock:
            entry = self._cache.get(key)
            return entry.result if entry else None
    
    def set(self, key: str, value: POSResult) -> None:
        """Set item in cache with eviction if needed"""
        with self._lock:
            current_time = time.time()
            
            # Check if cleanup is needed
            if current_time - self._last_cleanup > self._cleanup_interval:
                self._intelligent_cleanup()
            
            # If key already exists, update it
            if key in self._cache:
                self._cache[key].result = value
                self._cache[key].update_access()
                self._cache.move_to_end(key)
                logger.debug(f"Updated existing cache entry: {key}")
                return
            
            # Check if we need to evict
            if len(self._cache) >= self.max_size:
                self._evict_lru()
            
            # Add new entry
            entry = CacheEntry(result=value, created_at=current_time)
            self._cache[key] = entry
            logger.debug(f"Added new cache entry: {key}")
    
    def _evict_lru(self) -> None:
        """Evict least recently used items"""
        evict_count = max(1, int(self.max_size * 0.1))  # Evict 10%
        
        for _ in range(evict_count):
            if self._cache:
                oldest_key = next(iter(self._cache))
                del self._cache[oldest_key]
                logger.debug(f"Evicted LRU item: {oldest_key}")
    
    def _intelligent_cleanup(self) -> None:
        """Intelligent cleanup based on memory usage and access patterns"""
        with self._lock:
            current_time = time.time()
            memory_usage = self._get_memory_usage()
            
            # If memory usage is high, be more aggressive
            if memory_usage > 80:  # 80% memory usage
                self._aggressive_cleanup(current_time)
            else:
                self._standard_cleanup(current_time)
            
            self._last_cleanup = current_time
            logger.info(f"Cache cleanup completed. Size: {len(self._cache)}, Memory: {memory_usage}%")
    
    def _standard_cleanup(self, current_time: float) -> None:
        """Standard cleanup - remove old unused entries"""
        cutoff_time = current_time - 3600  # 1 hour
        to_remove = []
        
        for key, entry in self._cache.items():
            if entry.last_access < cutoff_time and entry.access_count < 2:
                to_remove.append(key)
        
        for key in to_remove[:int(self.max_size * 0.2)]:  # Max 20%
            del self._cache[key]
    
    def _aggressive_cleanup(self, current_time: float) -> None:
        """Aggressive cleanup for high memory usage"""
        # Sort by access frequency and recency
        sorted_items = sorted(
            self._cache.items(),
            key=lambda x: (x[1].access_count, x[1].last_access)
        )
        
        # Remove bottom 30%
        remove_count = int(len(sorted_items) * 0.3)
        for key, _ in sorted_items[:remove_count]:
            del self._cache[key]
    
    def _get_memory_usage(self) -> float:
        """Get current memory usage percentage"""
        try:
            process = psutil.Process(os.getpid())
            memory_info = process.memory_info()
            memory_percent = process.memory_percent()
            
            self._access_stats.memory_usage = memory_info.rss
            return memory_percent
        except Exception as e:
            logger.warning(f"Could not get memory usage: {e}")
            return 0.0
    
    def clear(self) -> None:
        """Clear all cache entries"""
        with self._lock:
            cleared_count = len(self._cache)
            self._cache.clear()
            logger.info(f"Cache cleared. Removed {cleared_count} entries")
    
    def size(self) -> int:
        """Get current cache size"""
        return len(self._cache)
    
    def get_stats(self) -> Dict[str, any]:
        """Get cache statistics"""
        with self._lock:
            total_accesses = self._access_stats.total_cache_hits + self._access_stats.total_cache_misses
            hit_rate = (self._access_stats.total_cache_hits / total_accesses) if total_accesses > 0 else 0.0
            
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "hit_rate": hit_rate,
                "total_hits": self._access_stats.total_cache_hits,
                "total_misses": self._access_stats.total_cache_misses,
                "memory_usage": self._access_stats.memory_usage,
                "last_cleanup": self._last_cleanup
            }
    
    def get_top_accessed(self, limit: int = 10) -> List[Tuple[str, int]]:
        """Get most accessed cache entries"""
        with self._lock:
            sorted_items = sorted(
                self._cache.items(),
                key=lambda x: x[1].access_count,
                reverse=True
            )
            return [(key, entry.access_count) for key, entry in sorted_items[:limit]]

class BatchProcessor:
    """
    Batch processor for efficient Hunspell operations
    """
    
    def __init__(self, cache: SmartCache):
        self.config = get_config()
        self.cache = cache
        self.batch_size = self.config.batch_size
        logger.info(f"BatchProcessor initialized with batch_size={self.batch_size}")
    
    def prepare_batch(self, words: List[str]) -> Tuple[List[str], List[str]]:
        """
        Separate words into cached and uncached batches
        
        Returns:
            Tuple[List[str], List[str]]: (cached_words, uncached_words)
        """
        cached_words = []
        uncached_words = []
        
        for word in words:
            if self.cache.peek(word) is not None:
                cached_words.append(word)
            else:
                uncached_words.append(word)
        
        logger.debug(f"Batch prepared: {len(cached_words)} cached, {len(uncached_words)} uncached")
        return cached_words, uncached_words
    
    def create_batches(self, words: List[str]) -> List[List[str]]:
        """Create batches of optimal size"""
        batches = []
        for i in range(0, len(words), self.batch_size):
            batch = words[i:i + self.batch_size]
            batches.append(batch)
        
        logger.debug(f"Created {len(batches)} batches from {len(words)} words")
        return batches
    
    def merge_results(self, cached_results: List[POSResult], 
                     new_results: List[POSResult],
                     original_order: List[str]) -> List[POSResult]:
        """Merge cached and new results in original order"""
        result_map = {}
        
        # Add all results to map
        for result in cached_results + new_results:
            result_map[result.word] = result
        
        # Return in original order
        ordered_results = []
        for word in original_order:
            if word in result_map:
                ordered_results.append(result_map[word])
            else:
                # Create unknown result if not found
                ordered_results.append(POSResult(word=word, pos_tag="UNK"))
        
        return ordered_results