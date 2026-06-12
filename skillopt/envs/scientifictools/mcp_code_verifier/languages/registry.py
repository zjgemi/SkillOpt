"""
Registry for language executors in MCP Code Verifier.
"""

from typing import Dict, Type, Optional, List  # 添加 Optional 和 List 导入

from ..core.executor import CodeExecutor


class ExecutorRegistry:
    """Registry for language-specific executors."""

    def __init__(self) -> None:  # 添加返回类型注解
        self._executors: Dict[str, Type[CodeExecutor]] = {}

    def register(self, language: str, executor_class: Type[CodeExecutor]) -> None:  # 添加返回类型注解
        """Register a language executor."""
        if not issubclass(executor_class, CodeExecutor):
            raise TypeError(f"{executor_class} must be a subclass of CodeExecutor")
        self._executors[language.lower()] = executor_class

    def get_executor(self, language: str) -> Type[CodeExecutor]:
        """Get executor class for a language."""
        language = language.lower()
        if language not in self._executors:
            raise ValueError(f"No executor registered for language: {language}")
        return self._executors[language]

    def list_languages(self) -> List[str]:  # 使用 List[str] 而不是 list[str]
        """List all registered languages."""
        return list(self._executors.keys())

    def is_language_supported(self, language: str) -> bool:
        """Check if a language is supported."""
        return language.lower() in self._executors


# Global registry instance
_registry = ExecutorRegistry()


# Convenience functions
def register_executor(language: str, executor_class: Type[CodeExecutor]) -> None:  # 添加返回类型注解
    """Register a language executor."""
    _registry.register(language, executor_class)


def get_executor(language: str) -> Type[CodeExecutor]:
    """Get executor class for a language."""
    return _registry.get_executor(language)


def list_languages() -> List[str]:  # 使用 List[str] 而不是 list[str]
    """List all registered languages."""
    return _registry.list_languages()


def is_language_supported(language: str) -> bool:
    """Check if a language is supported."""
    return _registry.is_language_supported(language)


# Available language configurations
AVAILABLE_LANGUAGES = {
    "python": (".python", "PythonExecutor"),
    "py": (".python", "PythonExecutor"),
    "c": (".c", "CExecutor"),
    "fortran": (".fortran", "FortranExecutor"),
    "f90": (".fortran", "FortranExecutor"),
    "for": (".fortran", "FortranExecutor"),
    "julia": (".julia", "JuliaExecutor"),
    "jl": (".julia", "JuliaExecutor"),
    "lean": (".lean", "LeanExecutor"),
    "R": (".R", "RExecutor"),
    "r": (".R", "RExecutor"),
}


# Auto-register built-in executors
def _register_builtin_executors(allowed_languages: Optional[List[str]] = None) -> None:  # 修复参数类型和返回类型
    """Register built-in language executors.

    Args:
        allowed_languages: Optional list of language names to register.
                          If None, registers all available languages.
                          Empty list means no languages will be registered.
    """
    if allowed_languages is not None:
        # Convert to lower case for case-insensitive comparison
        allowed_languages = [lang.lower() for lang in allowed_languages]

    for language, (module_name, class_name) in AVAILABLE_LANGUAGES.items():
        # If specific languages are specified, only register those
        if allowed_languages is not None and language not in allowed_languages:
            continue

        try:
            # Import the module relative to this package
            full_module_name = f"mcp_code_verifier.languages{module_name}"
            module = __import__(full_module_name, fromlist=[class_name])
            executor_class = getattr(module, class_name)
            register_executor(language, executor_class)
        except ImportError as e:
            # Language module not available (e.g., missing dependencies)
            # For debugging: print(f"Failed to import {language}: {e}")
            pass
        except Exception as e:
            # Catch any other initialization errors
            # For debugging: print(f"Failed to register {language}: {e}")
            pass


def reset_registry() -> None:  # 添加返回类型注解
    """Reset the registry by clearing all executors."""
    global _registry
    _registry = ExecutorRegistry()


def initialize_registry(allowed_languages: Optional[List[str]] = None) -> None:  # 修复参数类型和返回类型
    """Initialize the registry with the specified languages.

    Args:
        allowed_languages: List of language names to register.
                          If None, registers all available languages.
                          Empty list means no languages.
    """
    reset_registry()
    _register_builtin_executors(allowed_languages)


# Default initialization - loads all available languages
_register_builtin_executors()