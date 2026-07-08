from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from threading import Lock
from typing import Any

from app.core.errors import TaskOSError


@dataclass(frozen=True)
class SecretReference:
    backend: str
    namespace: str
    key: str

    def model_dump(self) -> dict[str, str]:
        return {
            "backend": self.backend,
            "namespace": self.namespace,
            "key": self.key,
        }


class SecretStore:
    def put(self, namespace: str, key: str, value: str) -> SecretReference:
        raise NotImplementedError

    def get(self, reference: SecretReference) -> str | None:
        raise NotImplementedError

    def delete(self, reference: SecretReference) -> None:
        raise NotImplementedError

    def reset(self) -> None:
        return None


class MemorySecretStore(SecretStore):
    def __init__(self) -> None:
        self._values: dict[tuple[str, str], str] = {}
        self._lock = Lock()

    def put(self, namespace: str, key: str, value: str) -> SecretReference:
        with self._lock:
            self._values[(namespace, key)] = value
        return SecretReference(backend="memory", namespace=namespace, key=key)

    def get(self, reference: SecretReference) -> str | None:
        with self._lock:
            return self._values.get((reference.namespace, reference.key))

    def delete(self, reference: SecretReference) -> None:
        with self._lock:
            self._values.pop((reference.namespace, reference.key), None)

    def reset(self) -> None:
        with self._lock:
            self._values.clear()


class DarwinKeychainSecretStore(SecretStore):
    service_prefix = "TaskOS"

    def put(self, namespace: str, key: str, value: str) -> SecretReference:
        service = self._service_name(namespace)
        self._run(
            "add-generic-password",
            "-a",
            key,
            "-s",
            service,
            "-w",
            value,
            "-U",
        )
        return SecretReference(backend="keychain", namespace=namespace, key=key)

    def get(self, reference: SecretReference) -> str | None:
        service = self._service_name(reference.namespace)
        try:
            result = self._run(
                "find-generic-password",
                "-a",
                reference.key,
                "-s",
                service,
                "-w",
            )
        except TaskOSError as exc:
            if exc.code == "keychain_secret_missing":
                return None
            raise
        return result.stdout.rstrip("\n")

    def delete(self, reference: SecretReference) -> None:
        service = self._service_name(reference.namespace)
        try:
            self._run(
                "delete-generic-password",
                "-a",
                reference.key,
                "-s",
                service,
            )
        except TaskOSError as exc:
            if exc.code != "keychain_secret_missing":
                raise

    def _service_name(self, namespace: str) -> str:
        return f"{self.service_prefix}.{namespace}"

    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        command = ["security", *args]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0:
            return result
        stderr = (result.stderr or "").strip()
        if "could not be found" in stderr.lower():
            raise TaskOSError(
                "Requested connector secret was not found in the OS keychain.",
                404,
                "keychain_secret_missing",
            )
        raise TaskOSError(
            stderr or "OS keychain operation failed.",
            500,
            "keychain_secret_error",
        )


class KeyringSecretStore(SecretStore):
    service_prefix = "TaskOS"

    def __init__(self, keyring_module: Any | None = None, errors_module: Any | None = None) -> None:
        if keyring_module is None or errors_module is None:
            import keyring
            import keyring.errors

            keyring_module = keyring
            errors_module = keyring.errors
        self._keyring = keyring_module
        self._errors = errors_module

    def put(self, namespace: str, key: str, value: str) -> SecretReference:
        try:
            self._keyring.set_password(self._service_name(namespace), key, value)
        except self._error_types() as exc:
            raise self._taskos_error(exc) from exc
        return SecretReference(backend="credential_manager", namespace=namespace, key=key)

    def get(self, reference: SecretReference) -> str | None:
        try:
            return self._keyring.get_password(
                self._service_name(reference.namespace),
                reference.key,
            )
        except self._error_types() as exc:
            raise self._taskos_error(exc) from exc

    def delete(self, reference: SecretReference) -> None:
        service = self._service_name(reference.namespace)
        try:
            if self._keyring.get_password(service, reference.key) is None:
                return
            self._keyring.delete_password(service, reference.key)
        except self._error_types() as exc:
            raise self._taskos_error(exc) from exc

    def _service_name(self, namespace: str) -> str:
        return f"{self.service_prefix}.{namespace}"

    def _error_types(self) -> tuple[type[Exception], ...]:
        candidates = (
            "KeyringError",
            "NoKeyringError",
            "InitError",
            "PasswordSetError",
            "PasswordDeleteError",
        )
        return tuple(
            error_type
            for name in candidates
            if isinstance(error_type := getattr(self._errors, name, None), type)
        ) or (Exception,)

    def _taskos_error(self, _: Exception) -> TaskOSError:
        return TaskOSError(
            (
                "OS credential manager operation failed. On Windows, verify Credential "
                "Manager support. On Linux, verify a Secret Service backend such as "
                "GNOME Keyring or KWallet is installed and unlocked."
            ),
            500,
            "credential_manager_secret_error",
        )


_SECRET_STORE: SecretStore | None = None


def get_secret_store() -> SecretStore:
    global _SECRET_STORE
    if _SECRET_STORE is None:
        if "pytest" in sys.modules:
            _SECRET_STORE = MemorySecretStore()
        elif sys.platform == "darwin":
            _SECRET_STORE = DarwinKeychainSecretStore()
        else:
            _SECRET_STORE = KeyringSecretStore()
    return _SECRET_STORE


def reset_secret_store() -> None:
    store = get_secret_store()
    store.reset()
