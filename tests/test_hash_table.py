import unittest

from src.hash_table import HashTable


class HashTableTests(unittest.TestCase):
    def test_empty_table(self):
        table = HashTable()

        self.assertEqual(table.size, 0)
        self.assertEqual(table.capacity, 101)
        self.assertIsNone(table.get("missing"))

    def test_insert_and_retrieve_item(self):
        table = HashTable()

        table.put("key", "value")

        self.assertEqual(table.size, 1)
        self.assertEqual(table.get("key"), "value")

    def test_inserting_same_key_does_not_duplicate_or_overwrite(self):
        table = HashTable()

        table.put("key", "original")
        table.put("key", "replacement")

        self.assertEqual(table.size, 1)
        self.assertEqual(table.get("key"), "original")

    def test_distinct_keys_with_hash_collision_are_retrievable(self):
        table = HashTable()

        # "Aa" and "BB" have the same Horner hash modulo 101.
        table.put("Aa", "first")
        table.put("BB", "second")

        self.assertEqual(table.size, 2)
        self.assertEqual(table.get("Aa"), "first")
        self.assertEqual(table.get("BB"), "second")

    def test_get_missing_key_returns_none(self):
        table = HashTable()

        self.assertIsNone(table.get("missing"))

    def test_default_initial_capacity_is_101(self):
        table = HashTable()

        self.assertEqual(table.capacity, 101)

    def test_capacity_is_unchanged_after_75_insertions(self):
        table = HashTable()

        for index in range(75):
            table.put(f"key-{index}", index)

        self.assertEqual(table.size, 75)
        self.assertEqual(table.capacity, 101)

    def test_capacity_grows_after_76th_insertion_and_preserves_entries(self):
        table = HashTable()
        entries = [(f"key-{index}", index) for index in range(76)]

        for key, value in entries[:75]:
            table.put(key, value)
        self.assertEqual(table.capacity, 101)

        key, value = entries[75]
        table.put(key, value)

        self.assertEqual(table.size, 76)
        self.assertGreater(table.capacity, 101)
        for key, value in entries:
            with self.subTest(key=key):
                self.assertEqual(table.get(key), value)

    def test_custom_capacity_with_disabled_resize_keeps_capacity(self):
        table = HashTable(capacity=5, max_load=None)
        entries = [(f"key-{index}", f"value-{index}") for index in range(20)]

        self.assertEqual(table.capacity, 5)

        for key, value in entries:
            table.put(key, value)

        self.assertEqual(table.size, 20)
        self.assertEqual(table.capacity, 5)
        for key, value in entries:
            with self.subTest(key=key):
                self.assertEqual(table.get(key), value)


if __name__ == "__main__":
    unittest.main()
