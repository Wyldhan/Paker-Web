"""
Security utilities for Paker - Zazaki POS Tagger
"""

import os
import re
import hashlib
from pathlib import Path
from typing import List, Optional
import logging

from exceptions import SecurityError, InputValidationError, PathValidationError
from config import get_config

logger = logging.getLogger(__name__)

class SecurityValidator:
    """Security validation utilities"""
    
    def __init__(self):
        self.config = get_config()
    
    def validate_file_path(self, file_path: str) -> str:
        """
        Validate and sanitize file path
        
        Args:
            file_path: File path to validate
            
        Returns:
            str: Sanitized file path
            
        Raises:
            PathValidationError: If path is invalid or dangerous
        """
        if not self.config.validate_file_paths:
            return file_path
        
        if not file_path or not isinstance(file_path, str):
            raise PathValidationError("File path cannot be empty or non-string")
        
        # Convert to Path object for better handling
        try:
            path = Path(file_path).resolve()
        except (OSError, ValueError) as e:
            raise PathValidationError(f"Invalid file path: {e}")
        
        # Check for dangerous patterns
        dangerous_patterns = [
            r'\.\.',  # Directory traversal
            r'^\s*$',  # Empty or whitespace only
        ]
        
        path_str = str(path)
        # Check for Windows invalid characters (excluding : for drive letters)
        if os.name == 'nt':  # Windows
            # Allow colon for drive letters like C:\, but not elsewhere
            path_without_drive = path_str[2:] if len(path_str) > 2 and path_str[1] == ':' else path_str
            if re.search(r'[<>"|?*]', path_without_drive):
                raise PathValidationError(f"Invalid characters in path: {path}")
        else:  # Unix-like systems
            if re.search(r'[<>"|?*]', path_str):
                raise PathValidationError(f"Invalid characters in path: {path}")
        for pattern in dangerous_patterns:
            if re.search(pattern, path_str):
                raise PathValidationError(f"Dangerous pattern in path: {pattern}")
        
        # Check if file exists and is readable
        if not path.exists():
            raise PathValidationError(f"File does not exist: {path}")
        
        if not path.is_file():
            raise PathValidationError(f"Path is not a file: {path}")
        
        # Check file permissions
        if not os.access(path, os.R_OK):
            raise PathValidationError(f"File is not readable: {path}")
        
        # Check file size
        file_size = path.stat().st_size
        max_size = self.config.max_file_size_mb * 1024 * 1024
        if file_size > max_size:
            raise PathValidationError(f"File too large: {file_size} bytes > {max_size} bytes")
        
        logger.debug(f"File path validated: {path}")
        return str(path)
    
    def sanitize_input_text(self, text: str) -> str:
        """
        Sanitize input text for security
        
        Args:
            text: Input text to sanitize
            
        Returns:
            str: Sanitized text
            
        Raises:
            InputValidationError: If input is invalid
        """
        if not self.config.sanitize_inputs:
            return text
        
        if not isinstance(text, str):
            raise InputValidationError("Input must be a string")
        
        # Check length
        if len(text) > self.config.max_input_length:
            raise InputValidationError(f"Input too long: {len(text)} > {self.config.max_input_length}")
        
        # Remove potentially dangerous characters but keep normal text
        # Keep alphanumeric, spaces, common punctuation, and Unicode letters
        sanitized = re.sub(r'[<>&"`{\\}]', '', text)  # Remove only truly dangerous chars
        
        # Normalize whitespace
        sanitized = re.sub(r'\s+', ' ', sanitized).strip()

        # Case-insensitive normalization
        sanitized = sanitized.lower()
        
        logger.debug(f"Input sanitized: {len(text)} -> {len(sanitized)} characters")
        return sanitized
    
    def validate_command_args(self, args: List[str]) -> List[str]:
        """
        Validate command arguments for subprocess calls
        
        Args:
            args: Command arguments
            
        Returns:
            List[str]: Validated arguments
            
        Raises:
            SecurityError: If arguments are dangerous
        """
        if not args or not isinstance(args, list):
            raise SecurityError("Command arguments must be a non-empty list")
        
        # Check for command injection patterns
        dangerous_patterns = [
            r'[;&|`$]',  # Command injection
            r'\.\.',     # Directory traversal
            r'[<>]',     # Redirection
        ]
        
        validated_args = []
        for arg in args:
            if not isinstance(arg, str):
                raise SecurityError(f"All arguments must be strings: {arg}")
            
            for pattern in dangerous_patterns:
                if re.search(pattern, arg):
                    raise SecurityError(f"Dangerous pattern in argument: {arg}")
            
            validated_args.append(arg)
        
        logger.debug(f"Command arguments validated: {validated_args}")
        return validated_args
    
    def generate_file_hash(self, file_path: str) -> str:
        """
        Generate SHA256 hash of file for integrity checking
        
        Args:
            file_path: Path to file
            
        Returns:
            str: SHA256 hash
        """
        hasher = hashlib.sha256()
        
        try:
            with open(file_path, 'rb') as f:
                # Read in chunks for large files
                for chunk in iter(lambda: f.read(8192), b''):
                    hasher.update(chunk)
            
            file_hash = hasher.hexdigest()
            logger.debug(f"File hash generated for {file_path}: {file_hash[:16]}...")
            return file_hash
        
        except Exception as e:
            raise SecurityError(f"Could not generate file hash: {e}")
    
    def is_safe_filename(self, filename: str) -> bool:
        """
        Check if filename is safe
        
        Args:
            filename: Filename to check
            
        Returns:
            bool: True if safe
        """
        if not filename or not isinstance(filename, str):
            return False
        
        # Check for dangerous characters
        dangerous_chars = '<>:"|?*\x00'
        for char in dangerous_chars:
            if char in filename:
                return False
        
        # Check for reserved names (Windows)
        reserved_names = {
            'CON', 'PRN', 'AUX', 'NUL',
            'COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',
            'LPT1', 'LPT2', 'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9'
        }
        
        base_name = filename.split('.')[0].upper()
        if base_name in reserved_names:
            return False
        
        return True
    
    def escape_shell_arg(self, arg: str) -> str:
        """
        Escape shell argument for safe subprocess execution
        
        Args:
            arg: Argument to escape
            
        Returns:
            str: Escaped argument
        """
        # Simple escaping - wrap in quotes and escape quotes
        escaped = arg.replace('"', '\\"')
        return f'"{escaped}"'

# Global security validator instance
_security_validator = None

def get_security_validator() -> SecurityValidator:
    """Get global security validator instance"""
    global _security_validator
    if _security_validator is None:
        _security_validator = SecurityValidator()
    return _security_validator