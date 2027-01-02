"""
Created on Sun Jun 09 12:28:03 2018

@author: Sanjeet Bhatti
"""

from grass.gunittest.case import TestCase
from grass.gunittest.main import test
from grass.gunittest.gmodules import SimpleModule


class TestVDToLines(TestCase):
    """Test v.to.lines script"""

    inputMap = "boundary_municp"
    outputMap = "boundary_municp_lines"

    inputMap2 = "geodetic_pts_subset"
    outputMap2 = "geodetic_pts_lines"

    @classmethod
    def setUpClass(cls) -> None:
        """Create a small point map"""
        # Converting all 29,939 points of geodetic_pts took most of the test
        # time. Use the first 100 points, plus 439 and 817, which are at the
        # same place, and 6243, 6323 and 6324, which give the triangle with
        # the smallest angle when all the points are triangulated.
        cls.runModule(
            "v.extract",
            input="geodetic_pts",
            output=cls.inputMap2,
            where="cat <= 100 OR cat IN (439, 817, 6243, 6323, 6324)",
        )

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove created vector"""
        cls.runModule(
            "g.remove",
            type="vector",
            name=(cls.inputMap2, cls.outputMap, cls.outputMap2),
            flags="f",
        )

    def test_area_to_line_check(self):
        """Area to line conversion test"""
        module = SimpleModule("v.to.lines", input=self.inputMap, output=self.outputMap)
        self.assertModule(module)

        self.assertVectorExists(self.outputMap)

    def test_point_to_line_check(self) -> None:
        """Point to line conversion test"""
        module = SimpleModule(
            "v.to.lines", input=self.inputMap2, output=self.outputMap2, overwrite=True
        )
        self.assertModule(module)

        self.assertVectorExists(self.outputMap2)
        self.assertVectorFitsTopoInfo(
            self.outputMap2, {"points": 0, "lines": 300, "boundaries": 0}
        )


if __name__ == "__main__":
    test()
