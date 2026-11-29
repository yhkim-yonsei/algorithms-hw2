"""A string-keyed hash table using Horner hashing and separate chaining."""

from __future__ import annotations

import math
from numbers import Real


class _Node:
    __slots__ = ("key", "value", "next")

    def __init__(
        self, key: str, value: object, next_node: _Node | None = None
    ) -> None:
        self.key = key
        self.value = value
        self.next = next_node


class HashTable:
    """A hash table with optional load-factor-based resizing."""

    def __init__(
        self, capacity: int = 101, max_load: float | None = 0.75
    ) -> None:
        if not isinstance(capacity, int) or isinstance(capacity, bool):
            raise TypeError("capacity must be an integer")
        if capacity < 1:
            raise ValueError("capacity must be positive")
        if max_load is not None:
            if not isinstance(max_load, Real) or isinstance(max_load, bool):
                raise TypeError("max_load must be a positive number or None")
            if not math.isfinite(max_load) or max_load <= 0:
                raise ValueError("max_load must be a positive finite number")

        self.capacity = capacity
        self.max_load = max_load
        self.size = 0
        self._buckets: list[_Node | None] = [None] * capacity

    def _index(self, key: str, capacity: int | None = None) -> int:
        if not isinstance(key, str):
            raise TypeError("key must be a string")
        modulus = self.capacity if capacity is None else capacity
        value = 0
        for character in key:
            value = (31 * value + ord(character)) % modulus
        return value

    def get(self, key: str) -> object | None:
        """Return the value for key, or None when key is absent."""
        index = self._index(key)
        node = self._buckets[index]
        while node is not None:
            if node.key == key:
                return node.value
            node = node.next
        return None

    def put(self, key: str, value: object) -> None:
        """Insert a key/value pair, retaining the original value for duplicates."""
        index = self._index(key)
        node = self._buckets[index]
        while node is not None:
            if node.key == key:
                return
            node = node.next

        self._buckets[index] = _Node(key, value, self._buckets[index])
        self.size += 1
        self._resize_if_needed()

    def _resize_if_needed(self) -> None:
        if self.max_load is None:
            return
        while self.size / self.capacity > self.max_load:
            new_capacity = _next_prime(self.capacity * 2)
            new_buckets: list[_Node | None] = [None] * new_capacity
            for head in self._buckets:
                node = head
                while node is not None:
                    index = self._index(node.key, new_capacity)
                    new_buckets[index] = _Node(
                        node.key, node.value, new_buckets[index]
                    )
                    node = node.next
            self._buckets = new_buckets
            self.capacity = new_capacity


def _next_prime(candidate: int) -> int:
    """Return the smallest prime greater than or equal to candidate."""
    number = max(candidate, 2)
    while True:
        is_prime = True
        divisor = 2
        while divisor * divisor <= number:
            if number % divisor == 0:
                is_prime = False
                break
            divisor += 1
        if is_prime:
            return number
        number += 1
