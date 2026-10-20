"""SigForge CLI package (`sf`).

`main` is resolved lazily so that `python -m sigforge.cli.main` does not import
`sigforge.cli.main` twice (once via this package, once as `__main__`).
"""

__all__ = ["main"]


def __getattr__(name: str):
    if name == "main":
        from sigforge.cli.main import main

        # Importing the submodule binds `sigforge.cli.main` to the module;
        # rebind it to the function, as the former eager import did.
        globals()["main"] = main
        return main
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
