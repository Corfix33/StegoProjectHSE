"""Общая иерархия исключений StegoVault."""


class StegoVaultError(Exception):
    """Базовый класс ошибок приложения."""


class CryptoError(StegoVaultError):
    """Ошибка при выполнении криптографической операции."""


class AuthenticationError(CryptoError, ValueError):
    """Не удалось подтвердить подлинность зашифрованных данных с переданными параметрами."""


class ContainerError(StegoVaultError, ValueError):
    """Некорректный формат контейнера или его закодированного представления."""


class IntegrityError(ContainerError):
    """Содержимое контейнера не прошло проверку целостности."""
