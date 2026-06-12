"""
MCP Code Verifier - A robust MCP server for executing and verifying code in multiple languages.

This package provides a extensible framework for parallel code execution with timeout support,
isolation, and comprehensive error handling through the MCP protocol.
"""

from .core.executor import CodeExecutor
from .languages.c import CExecutor
from .languages.fortran import FortranExecutor
from .languages.python import PythonExecutor
from .languages.registry import get_executor, register_executor

__version__ = "0.1.0"
__author__ = "Your Name"
__email__ = "your.email@example.com"

__all__ = [
    "CodeExecutor",
    "PythonExecutor",
    "CExecutor",
    "FortranExecutor",
    "get_executor",
    "register_executor",
]
