"""Module globals that are built on first use, so a short command never loads what it never uses.

A bot binds a heavy library or object as a module global::

    requests = LazyGlobal(globals(), "requests", lambda: import_module("requests"))
    console = LazyGlobal(globals(), "console", lambda: Console())

The first attribute read, attribute write or call builds the real object once (thread safe) and
writes it back over the global. Code that looks the global up at call time then holds the real
object, so a hot loop pays nothing after the first use.

Never put a LazyGlobal where Python needs the real type before any use: an ``except`` clause,
``isinstance`` or ``issubclass``, a default argument, or an attribute of another object.
"""

import threading
from collections.abc import Callable, MutableMapping
from typing import Any

_UNSET = object()


class LazyGlobal:
    """Stand-in for ``namespace[name]`` that builds ``factory()`` on first use."""

    __slots__ = ("_factory", "_lock", "_name", "_namespace", "_value")

    def __init__(
        self, namespace: MutableMapping[str, Any], name: str, factory: Callable[[], Any]
    ) -> None:
        object.__setattr__(self, "_namespace", namespace)
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_factory", factory)
        object.__setattr__(self, "_lock", threading.Lock())
        object.__setattr__(self, "_value", _UNSET)

    def _resolve(self) -> Any:
        value = self._value
        if value is not _UNSET:
            return value
        with self._lock:
            if self._value is _UNSET:
                built = self._factory()
                object.__setattr__(self, "_value", built)
                if self._namespace.get(self._name) is self:
                    self._namespace[self._name] = built
            return self._value

    def __getattr__(self, attr: str) -> Any:
        return getattr(self._resolve(), attr)

    def __setattr__(self, attr: str, value: Any) -> None:
        setattr(self._resolve(), attr, value)

    def __delattr__(self, attr: str) -> None:
        delattr(self._resolve(), attr)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self._resolve()(*args, **kwargs)

    def __repr__(self) -> str:
        state = "unbuilt" if self._value is _UNSET else "built"
        return f"<LazyGlobal {self._name} ({state})>"
