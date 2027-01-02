from typing import TYPE_CHECKING

# Type checkers see plain imports. At runtime, the import is lazy, so that using
# other modules of this package does not load Tools.
if TYPE_CHECKING:
    from .session_tools import ToolError, Tools
else:

    def __getattr__(name):
        if name == "Tools":
            from .session_tools import Tools

            return Tools
        if name == "ToolError":
            from .session_tools import ToolError

            return ToolError
        msg = f"module {__name__} has no attribute {name}"
        raise AttributeError(msg)


__all__ = ["ToolError", "Tools"]
