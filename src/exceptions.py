"""Shared exception hierarchy for StegoVault."""


class StegoVaultError(Exception):
    """Base class for application errors."""


class CryptoError(StegoVaultError):
    """A cryptographic operation failed."""


class AuthenticationError(CryptoError, ValueError):
    """The encrypted data or credentials failed authentication."""


class ContainerError(StegoVaultError, ValueError):
    """A container or its encoded representation is malformed."""


class IntegrityError(ContainerError):
    """Container contents failed an integrity check."""
