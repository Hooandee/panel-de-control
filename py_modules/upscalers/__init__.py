"""Escaladores: OptiScaler, FSR and XeSS per game."""

__all__ = ["UpscalerError", "UpscalerService"]


def __getattr__(name):
    if name in __all__:
        from . import service

        return getattr(service, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
