"""
Configuration management for Paker - Zazaki POS Tagger
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any
import json
import os

@dataclass
class Config:
    """Main configuration class for Paker application"""
    
    # Performance settings
    hunspell_timeout: int = 5
    cache_size: int = 10000
    batch_size: int = 100
    max_workers: int = 4
    
    # UI settings
    window_width: int = 1200
    window_height: int = 900
    theme: str = 'clam'
    
    # File handling
    max_file_size_mb: int = 100
    supported_encodings: List[str] = field(default_factory=lambda: ['utf-8', 'latin-1', 'cp1254', 'iso-8859-9'])
    supported_formats: List[str] = field(default_factory=lambda: ['.txt', '.pdf', '.docx', '.doc', '.rtf', '.odt', '.xlsx', '.xls'])
    
    # Analysis settings
    default_analysis_mode: str = "hunspell_fallback"
    enable_cache: bool = True
    cache_cleanup_threshold: float = 0.8  # Clean when cache is 80% full
    
    # Logging
    log_level: str = "INFO"
    log_file: str = "app.log"
    enable_performance_logging: bool = True
    
    # Security
    validate_file_paths: bool = True
    sanitize_inputs: bool = True
    max_input_length: int = 1000000  # 1MB max input

    # Dictionaries for dialects (web app)
    dialect_dictionaries: Dict[str, Dict[str, str]] = field(default_factory=dict)
    
    @classmethod
    def load_from_file(cls, config_path: str) -> 'Config':
        """Load configuration from JSON file"""
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                return cls(**data)
            except Exception as e:
                print(f"Warning: Could not load config from {config_path}: {e}")
        return cls()
    
    def save_to_file(self, config_path: str) -> None:
        """Save configuration to JSON file"""
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                # Convert dataclass to dict, excluding functions
                config_dict = {k: v for k, v in self.__dict__.items() 
                              if not callable(v) and not k.startswith('_')}
                json.dump(config_dict, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Warning: Could not save config to {config_path}: {e}")
    
    def validate(self) -> List[str]:
        """Validate configuration values"""
        errors = []
        
        if self.hunspell_timeout <= 0:
            errors.append("hunspell_timeout must be positive")
        
        if self.cache_size <= 0:
            errors.append("cache_size must be positive")
        
        if self.batch_size <= 0:
            errors.append("batch_size must be positive")
        
        if self.max_workers <= 0:
            errors.append("max_workers must be positive")
        
        if self.max_file_size_mb <= 0:
            errors.append("max_file_size_mb must be positive")
        
        if self.cache_cleanup_threshold <= 0 or self.cache_cleanup_threshold >= 1:
            errors.append("cache_cleanup_threshold must be between 0 and 1")
        
        if self.log_level not in ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']:
            errors.append("log_level must be a valid logging level")
        
        return errors

# Global config instance
_config_instance = None

def get_config() -> Config:
    """Get global configuration instance"""
    global _config_instance
    if _config_instance is None:
        _config_instance = Config.load_from_file('config.json')
    return _config_instance

def set_config(config: Config) -> None:
    """Set global configuration instance"""
    global _config_instance
    _config_instance = config