"""
Custom exceptions for Paker - Zazaki POS Tagger
"""

class PakerError(Exception):
    """Base exception for all Paker-related errors"""
    pass

class AnalysisError(PakerError):
    """Base exception for analysis-related errors"""
    pass

class HunspellError(AnalysisError):
    """Hunspell-specific errors"""
    pass

class HunspellTimeoutError(HunspellError):
    """Hunspell operation timeout"""
    pass

class HunspellNotFoundError(HunspellError):
    """Hunspell not installed or not found"""
    pass

class DictionaryError(AnalysisError):
    """Dictionary-related errors"""
    pass

class DictionaryFileNotFoundError(DictionaryError):
    """Dictionary file not found"""
    pass

class AffixError(AnalysisError):
    """Affix-related errors"""
    pass

class FileProcessingError(PakerError):
    """File processing errors"""
    pass

class UnsupportedFileFormatError(FileProcessingError):
    """Unsupported file format"""
    pass

class FileTooBigError(FileProcessingError):
    """File too large to process"""
    pass

class EncodingError(FileProcessingError):
    """File encoding error"""
    pass

class CacheError(PakerError):
    """Cache-related errors"""
    pass

class ConfigurationError(PakerError):
    """Configuration-related errors"""
    pass

class SpellingError(PakerError):
    """Spelling correction related errors"""
    pass

class SecurityError(PakerError):
    """Security-related errors"""
    pass

class InputValidationError(SecurityError):
    """Input validation failed"""
    pass

class PathValidationError(SecurityError):
    """File path validation failed"""
    pass