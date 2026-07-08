from __future__ import annotations

import pytest

from app.core.errors import TaskOSError
from app.security.secret_store import KeyringSecretStore, SecretReference


class FakeKeyringErrors:
    class KeyringError(Exception):
        pass

    class NoKeyringError(KeyringError):
        pass

    class InitError(KeyringError):
        pass

    class PasswordSetError(KeyringError):
        pass

    class PasswordDeleteError(KeyringError):
        pass


class FakeKeyring:
    def __init__(self) -> None:
        self.values: dict[tuple[str, str], str] = {}
        self.set_error: Exception | None = None
        self.get_error: Exception | None = None
        self.delete_error: Exception | None = None
        self.delete_calls: list[tuple[str, str]] = []

    def set_password(self, service: str, username: str, password: str) -> None:
        if self.set_error is not None:
            raise self.set_error
        self.values[(service, username)] = password

    def get_password(self, service: str, username: str) -> str | None:
        if self.get_error is not None:
            raise self.get_error
        return self.values.get((service, username))

    def delete_password(self, service: str, username: str) -> None:
        self.delete_calls.append((service, username))
        if self.delete_error is not None:
            raise self.delete_error
        self.values.pop((service, username))


def make_store(fake_keyring: FakeKeyring) -> KeyringSecretStore:
    return KeyringSecretStore(
        keyring_module=fake_keyring,
        errors_module=FakeKeyringErrors,
    )


def test_keyring_secret_store_round_trip() -> None:
    fake_keyring = FakeKeyring()
    store = make_store(fake_keyring)

    reference = store.put("google_calendar", "oauth", "secret-token")

    assert reference == SecretReference(
        backend="credential_manager",
        namespace="google_calendar",
        key="oauth",
    )
    assert fake_keyring.values == {("TaskOS.google_calendar", "oauth"): "secret-token"}
    assert store.get(reference) == "secret-token"

    store.delete(reference)

    assert store.get(reference) is None
    assert fake_keyring.delete_calls == [("TaskOS.google_calendar", "oauth")]


def test_keyring_secret_store_delete_missing_is_noop() -> None:
    fake_keyring = FakeKeyring()
    store = make_store(fake_keyring)

    store.delete(SecretReference("credential_manager", "gmail", "oauth"))

    assert fake_keyring.delete_calls == []


def test_keyring_secret_store_wraps_backend_errors() -> None:
    fake_keyring = FakeKeyring()
    fake_keyring.set_error = FakeKeyringErrors.NoKeyringError("no backend")
    store = make_store(fake_keyring)

    with pytest.raises(TaskOSError) as exc_info:
        store.put("gmail", "oauth", "secret-token")

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "credential_manager_secret_error"


def test_keyring_secret_store_wraps_delete_errors_after_presence_check() -> None:
    fake_keyring = FakeKeyring()
    fake_keyring.values[("TaskOS.gmail", "oauth")] = "secret-token"
    fake_keyring.delete_error = FakeKeyringErrors.PasswordDeleteError("delete failed")
    store = make_store(fake_keyring)

    with pytest.raises(TaskOSError) as exc_info:
        store.delete(SecretReference("credential_manager", "gmail", "oauth"))

    assert exc_info.value.status_code == 500
    assert exc_info.value.code == "credential_manager_secret_error"
