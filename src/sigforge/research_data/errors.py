"""Shared exceptions for the research-scope data infrastructure."""


class CryptoHFTDataError(RuntimeError):
    """Base error for the CryptoHFTData research adapter."""


class MissingDataError(CryptoHFTDataError):
    """A required external object/row is absent; fail closed."""


class SdkCompatibilityError(CryptoHFTDataError):
    """The installed SDK does not match the pinned version."""


class DataValidationError(CryptoHFTDataError):
    """Fetched data violates the canonical contract."""
