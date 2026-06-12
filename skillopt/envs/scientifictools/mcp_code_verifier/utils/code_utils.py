"""
Utility functions for code processing and validation.
"""

import re
from typing import Optional, Tuple


def extract_code_block(code: str, language: Optional[str] = None) -> str:
    """
    Extract code from markdown code blocks.

    Args:
        code: Code string that may contain markdown code block markers
        language: Expected language (e.g., 'python', 'c', 'julia', 'lean')

    Returns:
        Extracted code without markdown markers
    """
    code = code.strip()

    # Pattern for code blocks with optional language specification
    if language:
        pattern = rf"```{re.escape(language)}\n([\s\S]*?)```"
    else:
        pattern = r"```(?:\w+)?\n([\s\S]*?)```"

    match = re.match(pattern, code)
    if match:
        return match.group(1).strip()

    # Also handle inline code blocks
    pattern_inline = r"`([^`]+)`"
    match = re.match(pattern_inline, code)
    if match:
        return match.group(1).strip()

    return code


def detect_language_from_code_block(code: str) -> Optional[str]:
    """
    Detect programming language from markdown code block markers.

    Args:
        code: Code string that may contain markdown code block markers

    Returns:
        Detected language or None if not found
    """
    pattern = r"```(\w+)\n"
    match = re.match(pattern, code.strip())
    if match:
        return match.group(1).lower()
    return None


def validate_code_syntax(code: str, language: str) -> Tuple[bool, Optional[str]]:
    """
    Basic syntax validation for supported languages.

    Args:
        code: Code to validate
        language: Programming language

    Returns:
        Tuple of (is_valid, error_message)
    """
    code = code.strip()
    if not code:
        return False, "Empty code"

    language = language.lower()

    if language in ["python", "py"]:
        return _validate_python_syntax(code)
    elif language in ["c", "cpp", "c++"]:
        return _validate_c_syntax(code)
    elif language == "julia":
        return _validate_julia_syntax(code)
    elif language == "lean":
        return _validate_lean_syntax(code)
    else:
        # For unknown languages, just check if it's not empty
        return True, None


def _validate_python_syntax(code: str) -> Tuple[bool, Optional[str]]:
    """Validate Python syntax."""
    try:
        compile(code, "<string>", "exec")
        return True, None
    except SyntaxError as e:
        return False, f"Python syntax error: {e}"
    except Exception as e:
        return False, f"Python validation error: {e}"


def _validate_c_syntax(code: str) -> Tuple[bool, Optional[str]]:
    """Basic C syntax validation (very simple checks)."""
    # Simple checks for basic C structure
    
    if not any(keyword in code for keyword in ["#include", "int main", "void"]):
        return False, "Missing basic C structure (#include or main function)"
    
    # Check for balanced braces
    open_braces = code.count("{")
    close_braces = code.count("}")
    if open_braces != close_braces:
        return False, f"Unmatched braces: {open_braces} open, {close_braces} close"

    # Check for balanced parentheses in function definitions
    open_parens = code.count("(")
    close_parens = code.count(")")
    if open_parens != close_parens:
        return False, f"Unmatched parentheses: {open_parens} open, {close_parens} close"

    return True, None


def _validate_julia_syntax(code: str) -> Tuple[bool, Optional[str]]:
    """Basic Julia syntax validation (very simple checks)."""
    # Check for basic Julia function structure
    if "function" in code and not "end" in code:
        return False, "Missing 'end' keyword for function definition"

    # Check for balanced quotes in strings (simple check)
    single_quotes = code.count("'")
    double_quotes = code.count('"')
    if single_quotes % 2 != 0 or double_quotes % 2 != 0:
        return False, "Unmatched quotes detected"

    return True, None

def _validate_lean_syntax(code: str) -> Tuple[bool, Optional[str]]:
    """Basic Lean syntax validation (simple checks)."""
    
    # Check for missing 'end' keyword after 'def' (function definition)
    if "def" in code and "end" not in code:
        return False, "Missing 'end' keyword for function definition"
    
    # Check for missing 'end' keyword after 'inductive' (structure definition)
    if "inductive" in code and "end" not in code:
        return False, "Missing 'end' keyword for inductive definition"
    
    # Check for missing 'end' keyword after 'theorem' (theorem definition)
    if "theorem" in code and "end" not in code:
        return False, "Missing 'end' keyword for theorem definition"
    
    # Check for balanced quotes in strings (simple check)
    single_quotes = code.count("'")
    double_quotes = code.count('"')
    if single_quotes % 2 != 0 or double_quotes % 2 != 0:
        return False, "Unmatched quotes detected"
    
    return True, None

def sanitize_code(code: str) -> str:
    """
    Basic code sanitization.

    Args:
        code: Code to sanitize

    Returns:
        Sanitized code
    """
    # Remove leading/trailing whitespace
    code = code.strip()

    # Remove null bytes
    code = code.replace("\x00", "")

    # Limit maximum length to prevent abuse
    if len(code) > 100000:  # 100KB limit
        raise ValueError("Code too large (max 100KB)")

    return code


def get_language_info(language: str) -> Optional[dict]:
    """
    Get information about a programming language.

    Args:
        language: Language name/identifier

    Returns:
        Dictionary with language information or None if not found
    """
    language = language.lower()

    language_info = {
        "python": {
            "name": "Python",
            "extensions": [".py", ".pyw"],
            "interpreter": "python",
            "version_flag": "--version",
            "syntax_family": "pythonic",
        },
        "c": {
            "name": "C",
            "extensions": [".c", ".h"],
            "compiler": "gcc",
            "version_flag": "--version",
            "syntax_family": "c-family",
        },
        "julia": {
            "name": "Julia",
            "extensions": [".jl"],
            "interpreter": "julia",
            "version_flag": "--version",
            "syntax_family": "julia",
        },
        "lean": {
            "name": "Lean",
            "extensions": [".lean"],
            "interpreter": "lean",
            "version_flag": "--version",
            "syntax_family": "lean",
        },
    }

    return language_info.get(language)
