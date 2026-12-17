"""
TEST:      list.c

PURPOSE:   Test appending to integer lists (struct ilist)

SPDX-FileCopyrightText: GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later
"""

import ctypes
import random

import grass.lib.vector as libvect
from grass.gunittest.case import TestCase
from grass.gunittest.main import test


def append_reference(values, new_values):
    """Python model of calling Vect_list_append() for each new value"""
    result = list(values)
    for value in new_values:
        if value not in result:
            result.append(value)
    return result


class TestListAppendArray(TestCase):
    """Test Vect_list_append_array() and Vect_list_append_list()"""

    def setUp(self):
        self.c_list = libvect.Vect_new_list()
        self.c_other = libvect.Vect_new_list()

    def tearDown(self):
        libvect.Vect_destroy_list(self.c_list)
        libvect.Vect_destroy_list(self.c_other)

    def to_python(self, c_list):
        """Return values of a struct ilist as a Python list"""
        return [c_list.contents.value[i] for i in range(c_list.contents.n_values)]

    def fill(self, c_list, values):
        """Reset a struct ilist and append values one by one"""
        libvect.Vect_reset_list(c_list)
        for value in values:
            libvect.Vect_list_append(c_list, value)

    def append_array(self, values):
        """Call Vect_list_append_array() with a Python list"""
        c_values = (ctypes.c_int * len(values))(*values)
        ret = libvect.Vect_list_append_array(self.c_list, c_values, len(values))
        self.assertEqual(ret, 0)

    def check_append_array(self, initial, new_values):
        """Compare Vect_list_append_array() with the reference"""
        self.fill(self.c_list, initial)
        self.append_array(new_values)
        self.assertEqual(
            self.to_python(self.c_list), append_reference(initial, new_values)
        )

    def test_short_array(self):
        """Arrays below the sorting threshold"""
        self.check_append_array([], [])
        self.check_append_array([], [3, -3, 1, 3])
        self.check_append_array([5, -1], [-1, 2, 5, 7])

    def test_long_unique_signed(self):
        """Long array of unique signed ids, as for area boundaries"""
        values = [i if i % 2 else -i for i in range(1, 5001)]
        self.check_append_array([], values)

    def test_long_with_repeats(self):
        """Long array with repeated values keeps first occurrences"""
        rng = random.Random(42)
        values = [rng.randint(-50, 50) for _ in range(1000)]
        self.check_append_array([], values)

    def test_long_into_non_empty(self):
        """Values already in the list are not appended again"""
        rng = random.Random(7)
        initial = list(dict.fromkeys(rng.randint(-500, 500) for _ in range(300)))
        values = [rng.randint(-1000, 1000) for _ in range(2000)]
        self.check_append_array(initial, values)

    def test_int_limits(self):
        """Extreme int values are compared without overflow"""
        values = [2**31 - 1, -(2**31), 0, *range(100), 2**31 - 1, -(2**31)]
        self.check_append_array([], values)

    def test_append_list(self):
        """Vect_list_append_list() including a list appended to itself"""
        rng = random.Random(3)
        initial = list(dict.fromkeys(rng.randint(-300, 300) for _ in range(200)))
        values = [rng.randint(-600, 600) for _ in range(500)]
        self.fill(self.c_list, initial)
        self.fill(self.c_other, values)
        libvect.Vect_list_append_list(self.c_list, self.c_other)
        expected = append_reference(initial, values)
        self.assertEqual(self.to_python(self.c_list), expected)
        libvect.Vect_list_append_list(self.c_list, self.c_list)
        self.assertEqual(self.to_python(self.c_list), expected)

    def test_threshold_sizes(self):
        """Sizes around the switch from linear appending to sorting"""
        for n in (63, 64, 65):
            values = list(range(n, 0, -1))
            self.check_append_array([], values)
            self.check_append_array(values[::2], values)
            self.check_append_array([], values + values)

    def test_order_of_first_occurrences(self):
        """Input order is kept, not the sorted order"""
        values = [7, -7, 100, 3, 7, 50, -7, 1] * 20 + list(range(200, 100, -1))
        self.check_append_array([0, 50], values)

    def test_all_present(self):
        """Nothing is appended when every value is in the list already"""
        initial = list(range(-100, 100))
        self.check_append_array(initial, list(reversed(initial)) * 2)

    def test_empty_array(self):
        """Empty array with a valid pointer leaves the list unchanged"""
        self.check_append_array([4, 5, 6], [])
        self.fill(self.c_list, [4, 5, 6])
        c_values = (ctypes.c_int * 1)(9)
        ret = libvect.Vect_list_append_array(self.c_list, c_values, 0)
        self.assertEqual(ret, 0)
        self.assertEqual(self.to_python(self.c_list), [4, 5, 6])

    def test_array_inside_list(self):
        """Array pointing into the list itself appends nothing"""
        initial = list(range(1, 201))
        self.fill(self.c_list, initial)
        start = ctypes.addressof(self.c_list.contents.value.contents)
        offset = 10 * ctypes.sizeof(ctypes.c_int)
        c_values = ctypes.cast(start + offset, ctypes.POINTER(ctypes.c_int))
        ret = libvect.Vect_list_append_array(self.c_list, c_values, 100)
        self.assertEqual(ret, 0)
        self.assertEqual(self.to_python(self.c_list), initial)

    def test_append_after_array(self):
        """List grows correctly when single values follow an array"""
        values = list(range(1000))
        self.fill(self.c_list, [])
        self.append_array(values)
        for value in (1000, 5, 1001):
            libvect.Vect_list_append(self.c_list, value)
        self.assertEqual(self.to_python(self.c_list), [*values, 1000, 1001])
        self.append_array(list(range(990, 1100)))
        self.assertEqual(self.to_python(self.c_list), list(range(1100)))

    def test_errors(self):
        """Invalid arguments return 1"""
        self.assertEqual(libvect.Vect_list_append_array(self.c_list, None, 5), 1)
        self.assertEqual(libvect.Vect_list_append_array(self.c_list, None, -1), 1)
        self.assertEqual(libvect.Vect_list_append_array(self.c_list, None, 0), 0)
        self.assertEqual(libvect.Vect_list_append_array(None, None, 0), 1)


if __name__ == "__main__":
    test()
