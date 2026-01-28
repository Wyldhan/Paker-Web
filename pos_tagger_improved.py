"""
Improved POS Tagger with modern architecture and performance optimizations
"""

import asyncio
import concurrent.futures
import subprocess
import os
import re
import time
import logging
from typing import List, Dict, Optional, Tuple, Union
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from dataclasses import dataclass
import threading

from models import (
    POSResult, AnalysisRequest, AnalysisResponse, AnalysisMode, 
    PerformanceMetrics, Result, Ok, Err
)
from cache import SmartCache, BatchProcessor
from security import get_security_validator
from config import get_config
from exceptions import (
    HunspellError, HunspellTimeoutError, HunspellNotFoundError,
    DictionaryError, DictionaryFileNotFoundError, AnalysisError,
    SecurityError
)

logger = logging.getLogger(__name__)

@dataclass
class HunspellConfig:
    """Configuration for Hunspell operations"""
    timeout: int = 5
    max_retries: int = 3
    batch_size: int = 100

class AsyncHunspellAnalyzer:
    """
    High-performance async Hunspell analyzer with batch processing
    """
    
    def __init__(self, dic_file: str, aff_file: str):
        self.config = get_config()
        self.security = get_security_validator()
        self.dic_file = self.security.validate_file_path(dic_file)
        self.aff_file = self.security.validate_file_path(aff_file)
        
        # Extract dictionary name for Hunspell
        self.dic_name = os.path.splitext(os.path.basename(self.dic_file))[0]
        self.dic_dir = os.path.dirname(self.dic_file)
        
        # Thread pool for subprocess operations
        self.executor = ThreadPoolExecutor(max_workers=self.config.max_workers)
        
        # Performance tracking
        self.metrics = PerformanceMetrics()
        self._lock = threading.Lock()
        
        # Validate Hunspell installation
        self._validate_hunspell()
        
        logger.info(f"AsyncHunspellAnalyzer initialized: {self.dic_name}")
    
    def _validate_hunspell(self) -> None:
        """Validate Hunspell installation and dictionary files"""
        try:
            # Check Hunspell installation
            result = subprocess.run(
                ['hunspell', '--version'], 
                capture_output=True, 
                timeout=2,
                text=True
            )
            if result.returncode != 0:
                raise HunspellNotFoundError("Hunspell not working properly")
            
            logger.info(f"Hunspell version: {result.stdout.strip()}")
            
        except FileNotFoundError:
            raise HunspellNotFoundError("Hunspell not installed. Please install hunspell.")
        except subprocess.TimeoutExpired:
            raise HunspellTimeoutError("Hunspell version check timed out")
        except Exception as e:
            raise HunspellError(f"Hunspell validation failed: {e}")
    
    async def analyze_word_async(self, word: str) -> Result[POSResult, AnalysisError]:
        """Async analysis of a single word"""
        start_time = time.time()
        
        try:
            # Security validation
            word = self.security.sanitize_input_text(word)
            
            # Handle punctuation early
            if re.match(r'[^\w\s]', word) or word == '_':
                result = POSResult(
                    word=word,
                    pos_tag='PUNCT',
                    confidence=1.0,
                    analysis="Punctuation mark",
                    processing_time=time.time() - start_time
                )
                return Ok(result)
            
            # Run Hunspell in thread pool
            loop = asyncio.get_event_loop()
            hunspell_result = await loop.run_in_executor(
                self.executor,
                self._run_hunspell_sync,
                word
            )
            
            if isinstance(hunspell_result, Err):
                return hunspell_result
            
            pos_analyses = hunspell_result.value
            processing_time = time.time() - start_time
            
            if pos_analyses:
                # Take the first (most likely) analysis
                pos_tag = pos_analyses[0][1]
                # Tekrarları önlemek için benzersiz POS etiketlerini al
                unique_pos = list(set([analysis[1] for analysis in pos_analyses]))
                analysis_text = "; ".join([f"{word}/{pos}" for pos in unique_pos])
                confidence = 1.0 / len(unique_pos)  # Lower confidence for ambiguous words
            else:
                pos_tag = 'UNK'
                analysis_text = "Analysis not found"
                confidence = 0.0
            
            result = POSResult(
                word=word,
                pos_tag=pos_tag,
                confidence=confidence,
                analysis=analysis_text,
                processing_time=processing_time
            )
            
            # Update metrics
            with self._lock:
                self.metrics.total_analyses += 1
                self.metrics.total_processing_time += processing_time
                self.metrics.total_words += 1
            
            return Ok(result)
            
        except Exception as e:
            logger.error(f"Analysis error for '{word}': {e}")
            error_result = POSResult(
                word=word,
                pos_tag='UNK',
                confidence=0.0,
                analysis=f"Error: {str(e)}",
                processing_time=time.time() - start_time
            )
            
            with self._lock:
                self.metrics.error_count += 1
            
            return Ok(error_result)  # Return UNK result instead of error for robustness
    
    def _run_hunspell_sync(self, word: str) -> Result[List[Tuple[str, str]], HunspellError]:
        """Synchronous Hunspell execution for thread pool"""
        try:
            # Validate command arguments
            args = ['hunspell', '-m', '-d', self.dic_name]
            args = self.security.validate_command_args(args)
            
            result = subprocess.run(
                args,
                input=word,
                text=True,
                capture_output=True,
                timeout=self.config.hunspell_timeout,
                cwd=self.dic_dir
            )
            
            if result.returncode != 0:
                logger.warning(f"Hunspell error for '{word}': {result.stderr.strip()}")
                return Ok([])  # Return empty result instead of error
            
            # Parse Hunspell output
            analyses = self._parse_hunspell_output(result.stdout.strip())
            return Ok(analyses)
            
        except subprocess.TimeoutExpired:
            logger.warning(f"Hunspell timeout for '{word}'")
            return Err(HunspellTimeoutError(f"Timeout for word: {word}"))
        except subprocess.CalledProcessError as e:
            return Err(HunspellError(f"Process error for '{word}': {e}"))
        except Exception as e:
            return Err(HunspellError(f"Unexpected error for '{word}': {e}"))

    def _run_hunspell_batch_sync(self, words: List[str]) -> Result[List[List[Tuple[str, str]]], HunspellError]:
        """Synchronous Hunspell execution for a batch of words"""
        try:
            args = ['hunspell', '-m', '-d', self.dic_name]
            args = self.security.validate_command_args(args)

            input_text = "\n".join(words) + "\n"
            result = subprocess.run(
                args,
                input=input_text,
                text=True,
                capture_output=True,
                timeout=self.config.hunspell_timeout,
                cwd=self.dic_dir
            )

            if result.returncode != 0:
                logger.warning(f"Hunspell batch error: {result.stderr.strip()}")
                return Ok([[] for _ in words])

            blocks = [block for block in result.stdout.split("\n\n") if block.strip()]
            if len(blocks) != len(words):
                logger.warning("Hunspell batch output count mismatch; falling back to per-word")
                return Err(HunspellError("Batch output mismatch"))

            analyses_per_word = [self._parse_hunspell_output(block.strip()) for block in blocks]
            return Ok(analyses_per_word)

        except subprocess.TimeoutExpired:
            logger.warning("Hunspell batch timeout")
            return Err(HunspellTimeoutError("Timeout for batch"))
        except subprocess.CalledProcessError as e:
            return Err(HunspellError(f"Batch process error: {e}"))
        except Exception as e:
            return Err(HunspellError(f"Unexpected batch error: {e}"))
    
    def _parse_hunspell_output(self, output: str) -> List[Tuple[str, str]]:
        """Parse Hunspell morphological analysis output"""
        results = []
        seen_pos = set()
        
        for line in output.split('\n'):
            line = line.strip()
            if not line:
                continue
            
            # Look for POS information
            if ' po:' in line:
                po_start = line.find(' po:')
                po_part = line[po_start + 4:].split()[0].lower()
                normalized_pos = self._normalize_pos(po_part)
                
                # Sadece benzersiz POS etiketlerini ekle
                if normalized_pos not in seen_pos:
                    results.append((line, normalized_pos))
                    seen_pos.add(normalized_pos)
        
        return results
    
    def _normalize_pos(self, pos: str) -> str:
        """Normalize POS tag to universal standard + Zazaki sub-tags"""
        pos_map = {
            # Basic tags
            'verb': 'VERB', 'numeral': 'NUM', 'punctuation': 'PUNCT',
            'adpositions': 'ADP', 'particle': 'PART', 'pronouns': 'PRON',
            'adverbs': 'ADV', 'conjunction': 'CONJ', 'interjection': 'INTJ',
            'adverb': 'ADV', 'adposition': 'ADP', 'pronoun': 'PRON',
            'adjective': 'ADJ', 'noun': 'NOUN', 'adjectives': 'ADJ',
            
            # Zazaki-specific tags
            'feminine': 'NOUN.FEM',
            'masculine': 'NOUN.MASC',
            'plural': 'NOUN.PL',
            'masculine_feminine': 'NOUN',
            'transitive_verb': 'VERB.TR',
            'intransitive_verb': 'VERB.INTR',
            'proper_noun': 'NOUN',
            'demonstrative': 'PRON',
            'possessive': 'PRON',
            'reflexive': 'PRON',
        }
        return pos_map.get(pos.lower(), 'UNK')
    
    async def analyze_batch_async(self, words: List[str]) -> List[POSResult]:
        """Async batch analysis with optimal concurrency"""
        batch_size = self.config.batch_size
        results = []
        
        # Process in batches to control concurrency
        for i in range(0, len(words), batch_size):
            batch = words[i:i + batch_size]
            
            # Split punctuation early, keep positions
            batch_results: List[Optional[POSResult]] = [None] * len(batch)
            analyzable_words = []
            analyzable_indexes = []

            for idx, word in enumerate(batch):
                try:
                    sanitized = self.security.sanitize_input_text(word)
                except Exception:
                    sanitized = word
                if re.match(r'[^\w\s]', sanitized) or sanitized == '_':
                    batch_results[idx] = POSResult(
                        word=word,
                        pos_tag='PUNCT',
                        confidence=1.0,
                        analysis="Punctuation mark",
                        processing_time=0.0
                    )
                else:
                    analyzable_words.append(sanitized)
                    analyzable_indexes.append(idx)

            if analyzable_words:
                loop = asyncio.get_event_loop()
                batch_hunspell = await loop.run_in_executor(
                    self.executor,
                    self._run_hunspell_batch_sync,
                    analyzable_words
                )

                if isinstance(batch_hunspell, Err):
                    # Fallback to per-word analysis
                    tasks = [self.analyze_word_async(word) for word in analyzable_words]
                    per_word_results = await asyncio.gather(*tasks, return_exceptions=True)
                    for idx, result in zip(analyzable_indexes, per_word_results):
                        if isinstance(result, Ok):
                            batch_results[idx] = result.value
                        else:
                            batch_results[idx] = POSResult(
                                word=batch[idx],
                                pos_tag='UNK',
                                confidence=0.0,
                                analysis=f"Error: {str(result)}",
                                processing_time=0.0
                            )
                else:
                    for word_idx, analyses in zip(analyzable_indexes, batch_hunspell.value):
                        word = batch[word_idx]
                        if analyses:
                            pos_tag = analyses[0][1]
                            unique_pos = list(set([analysis[1] for analysis in analyses]))
                            analysis_text = "; ".join([f"{word}/{pos}" for pos in unique_pos])
                            confidence = 1.0 / len(unique_pos)
                        else:
                            pos_tag = 'UNK'
                            analysis_text = "Analysis not found"
                            confidence = 0.0
                        batch_results[word_idx] = POSResult(
                            word=word,
                            pos_tag=pos_tag,
                            confidence=confidence,
                            analysis=analysis_text,
                            processing_time=0.0
                        )

            for item in batch_results:
                if item is not None:
                    results.append(item)
        
        return results
    
    def get_metrics(self) -> PerformanceMetrics:
        """Get current performance metrics"""
        with self._lock:
            return PerformanceMetrics(
                total_analyses=self.metrics.total_analyses,
                total_processing_time=self.metrics.total_processing_time,
                total_words=self.metrics.total_words,
                total_cache_hits=self.metrics.total_cache_hits,
                total_cache_misses=self.metrics.total_cache_misses,
                memory_usage=self.metrics.memory_usage,
                error_count=self.metrics.error_count
            )
    
    def close(self):
        """Close the executor and cleanup resources"""
        self.executor.shutdown(wait=True)
        logger.info("AsyncHunspellAnalyzer closed")

class ImprovedPOSTagger:
    """
    Main POS tagger with async processing, smart caching, and batch operations
    """
    
    def __init__(self, dic_file: str, aff_file: str):
        self.config = get_config()
        self.security = get_security_validator()
        
        # Initialize components
        self.cache = SmartCache()
        self.batch_processor = BatchProcessor(self.cache)
        self.hunspell_analyzer = AsyncHunspellAnalyzer(dic_file, aff_file)
        
        # Legacy components (for fallback mode)
        self._init_legacy_components(dic_file, aff_file)
        
        logger.info("ImprovedPOSTagger initialized")
    
    def _init_legacy_components(self, dic_file: str, aff_file: str):
        """Initialize legacy dictionary and affix components"""
        # Simple dictionary loader
        self.dictionary = {}
        try:
            with open(dic_file, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if line_num == 1 and line.isdigit():
                        continue
                    if '/' in line:
                        word, flags = line.split('/', 1)
                        parts = flags.split()
                        if len(parts) >= 2:
                            pos_info = parts[1]
                            pos_tag = pos_info[3:] if pos_info.startswith('po:') else pos_info
                        else:
                            pos_tag = 'UNK'
                        self.dictionary[word] = pos_tag
        except Exception as e:
            logger.error(f"Dictionary loading error: {e}")
            self.dictionary = {}
    
    def tokenize(self, text: str) -> List[str]:
        """Enhanced tokenization for Zazaki"""
        # Sanitize input
        text = self.security.sanitize_input_text(text)
        
        # Enhanced regex for Zazaki-specific patterns
        pattern = r"\w+(?:['-]\w+)*|[^\w\s]"
        tokens = re.findall(pattern, text)
        
        logger.debug(f"Tokenized {len(tokens)} tokens from text")
        return tokens
    
    async def analyze_async(self, request: AnalysisRequest) -> AnalysisResponse:
        """Main async analysis method"""
        start_time = time.time()
        
        try:
            # Tokenize text
            tokens = self.tokenize(request.text)
            
            if request.mode == AnalysisMode.HUNSPELL_ONLY:
                results = await self._analyze_hunspell_only(tokens)
            elif request.mode == AnalysisMode.LEGACY:
                results = self._analyze_legacy_only(tokens)
            else:  # HUNSPELL_FALLBACK
                results = await self._analyze_with_fallback(tokens)
            
            processing_time = time.time() - start_time
            
            # Get cache statistics
            cache_stats = self.cache.get_stats()
            
            response = AnalysisResponse(
                results=results,
                total_words=len(tokens),
                processing_time=processing_time,
                cache_hits=cache_stats.get('total_hits', 0),
                cache_misses=cache_stats.get('total_misses', 0)
            )
            
            logger.info(f"Analysis completed: {len(results)} words in {processing_time:.2f}s")
            return response
            
        except Exception as e:
            logger.error(f"Analysis failed: {e}")
            return AnalysisResponse(
                results=[],
                total_words=0,
                processing_time=time.time() - start_time,
                errors=[str(e)]
            )
    
    async def _analyze_hunspell_only(self, tokens: List[str]) -> List[POSResult]:
        """Analyze using only Hunspell"""
        # Check cache first
        cached_words, uncached_words = self.batch_processor.prepare_batch(tokens)
        
        # Get cached results
        cached_results = []
        for word in cached_words:
            cached_result = self.cache.get(word)
            if cached_result:
                cached_results.append(cached_result)
        
        # Analyze uncached words
        new_results = []
        if uncached_words:
            new_results = await self.hunspell_analyzer.analyze_batch_async(uncached_words)
            
            # Cache new results
            for result in new_results:
                self.cache.set(result.word, result)
        
        # Merge and return in original order
        return self.batch_processor.merge_results(cached_results, new_results, tokens)
    
    def _analyze_legacy_only(self, tokens: List[str]) -> List[POSResult]:
        """Analyze using only legacy dictionary"""
        results = []
        
        for token in tokens:
            if re.match(r'[^\w\s]', token):
                pos = 'PUNCT'
                analysis = "Punctuation mark"
            else:
                pos = self.dictionary.get(token, 'UNK')
                analysis = f"Dictionary lookup: {pos}"
            
            result = POSResult(
                word=token,
                pos_tag=pos,
                confidence=1.0 if pos != 'UNK' else 0.0,
                analysis=analysis
            )
            results.append(result)
        
        return results
    
    async def _analyze_with_fallback(self, tokens: List[str]) -> List[POSResult]:
        """Analyze with Hunspell + legacy fallback"""
        # First try Hunspell
        hunspell_results = await self._analyze_hunspell_only(tokens)
        
        # Apply fallback for unknown words
        final_results = []
        for result in hunspell_results:
            if result.pos_tag == 'UNK' and result.word in self.dictionary:
                # Use dictionary fallback
                fallback_pos = self.dictionary[result.word]
                fallback_result = POSResult(
                    word=result.word,
                    pos_tag=fallback_pos,
                    confidence=0.8,  # Lower confidence for fallback
                    analysis=f"Fallback: {fallback_pos}",
                    processing_time=result.processing_time
                )
                final_results.append(fallback_result)
            else:
                final_results.append(result)
        
        return final_results
    
    def get_performance_metrics(self) -> Dict[str, any]:
        """Get comprehensive performance metrics"""
        hunspell_metrics = self.hunspell_analyzer.get_metrics()
        cache_stats = self.cache.get_stats()
        
        return {
            "hunspell": {
                "total_analyses": hunspell_metrics.total_analyses,
                "average_processing_time": hunspell_metrics.average_processing_time,
                "words_per_second": hunspell_metrics.average_words_per_second,
                "error_rate": hunspell_metrics.error_rate,
            },
            "cache": cache_stats,
            "overall": {
                "total_cache_hits": hunspell_metrics.total_cache_hits,
                "total_cache_misses": hunspell_metrics.total_cache_misses,
                "cache_hit_rate": hunspell_metrics.overall_cache_hit_rate,
            }
        }
    
    def close(self):
        """Cleanup resources"""
        self.hunspell_analyzer.close()
        self.cache.clear()
        logger.info("ImprovedPOSTagger closed")