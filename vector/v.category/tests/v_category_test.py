# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test v.category option=transfer with a feature that has several categories

Regression test for https://trac.osgeo.org/grass/ticket/2618
"""

from io import StringIO

import pytest

from grass.tools import Tools


@pytest.fixture
def multiple_cats_session(xy_dataset_session):
    """Session with a point which has categories 1 and 2 in layer 1"""
    tools = Tools(session=xy_dataset_session)
    tools.v_in_ascii(input=StringIO("100|100|1"), output="multiple_cats")
    feature_id = tools.v_edit(
        map="multiple_cats", layer=1, tool="select", cats=1, quiet=True
    ).stdout.strip()
    tools.v_edit(map="multiple_cats", layer=1, tool="catadd", ids=feature_id, cats=2)
    return xy_dataset_session


def test_transfer_copies_all_categories(multiple_cats_session):
    """Transferring layer 1 to layers 1 and 2 keeps both categories in each"""
    tools = Tools(session=multiple_cats_session)
    tools.v_category(
        input="multiple_cats", output="transferred", option="transfer", layer=[1, 2]
    )
    for layer in (1, 2):
        out = tools.v_category(input="transferred", option="print", layer=layer)
        assert out.stdout.strip() == "1/2"
