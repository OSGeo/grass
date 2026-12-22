"""Test the topology check of v.generalize

Areas and isles with many boundaries, centroids close to modified
boundaries, and boundaries without areas.
"""

import math
import random

import pytest

import grass.script as gs

N_SIDE = 50  # neighbours on each side of the large area


def ring(with_z=False):
    """A large square area bordered by 4 x N_SIDE small squares

    The boundaries between the large area and the small squares wiggle by
    random amounts up to 2 map units, so a few of them span the box of the
    large area. The outer edges of the small squares form an isle.
    """
    size = 50.0
    length = N_SIDE * size
    corners = [(0, 0), (length, 0), (length, length), (0, length)]
    rng = random.Random(42)

    def point(x, y):
        z = f" {100 + x / 100 + y / 50}" if with_z else ""
        return f" {x} {y}{z}\n"

    text = []
    centroids = [(length / 2, length / 2)]
    for k in range(4):
        (ax, ay), (bx, by) = corners[k], corners[(k + 1) % 4]
        dx, dy = (bx - ax) / N_SIDE, (by - ay) / N_SIDE
        nx, ny = dy, -dx  # outwards
        for i in range(N_SIDE + 1):
            px, py = ax + i * dx, ay + i * dy
            text.append("B 2\n" + point(px, py) + point(px + nx, py + ny))
            if i == N_SIDE:
                continue
            amplitude = rng.uniform(0.5, 2.0) / size
            wiggle = [
                (
                    px + dx * j / 19 + nx * amplitude * math.sin(j * 1.3),
                    py + dy * j / 19 + ny * amplitude * math.sin(j * 1.3),
                )
                for j in range(1, 19)
            ]
            points = [(px, py), *wiggle, (px + dx, py + dy)]
            text.append("B 20\n" + "".join(point(x, y) for x, y in points))
            text.append(
                "B 2\n" + point(px + nx, py + ny) + point(px + dx + nx, py + dy + ny)
            )
            centroids.append((px + (dx + nx) / 2, py + (dy + ny) / 2))
    text += [
        f"C 1 1\n{point(x, y)} 1 {cat}\n"
        for cat, (x, y) in enumerate(centroids, start=1)
    ]
    return "".join(text)


def create(session, name, text, flags="n"):
    """Create a map from features in standard format"""
    tools = Tools(session=session, overwrite=True)  # or as a parameter
    tools.v_in_ascii(
        input=io.StringIO(text),
        output=name,
        format="standard",
        flags=flags,
    )
    return name


def generalize(session, name, threshold):
    """Run v.generalize with douglas, return the output name and stderr"""
    output = f"{name}_output"
    module = gs.start_command(
        "v.generalize", input=name, output=output, method="douglas",
        threshold=threshold, overwrite=True, stderr=gs.PIPE, env=session.env,
    )  # fmt: skip
    stderr = gs.decode(module.communicate()[1])
    assert module.returncode == 0, stderr
    return output, stderr


def topology(session, name):
    """Topology counts of a map"""
    return gs.vector_info_topo(name, env=session.env)


def boundaries(session, name):
    """Vertices (x, y) of each boundary"""
    text = gs.read_command(
        "v.out.ascii", input=name, format="standard", type="boundary", layer=-1,
        env=session.env,
    )  # fmt: skip
    # skip blank lines, which Windows output may contain
    lines = [line for line in text.splitlines() if line.strip()]
    lines = lines[lines.index("VERTI:") + 1 :]
    result = []
    i = 0
    while i < len(lines):
        header = lines[i].split()
        n_points = int(header[1])
        n_cats = int(header[2]) if len(header) > 2 else 0
        points = lines[i + 1 : i + 1 + n_points]
        result.append([tuple(map(float, p.split()[:2])) for p in points])
        i += 1 + n_points + n_cats
    return result


def vertices(session, name):
    """Vertices (x, y) of all boundaries"""
    return [point for line in boundaries(session, name) for point in line]


def area_cat(session, name, x, y):
    """Category of the area at a point"""
    info = gs.parse_command(
        "v.what", map=name, coordinates=(x, y), type="area", format="json",
        env=session.env,
    )  # fmt: skip
    return info[0]["data"][0]["category"]


@pytest.mark.parametrize("with_z", [False, True], ids=["2d", "3d"])
def test_large_area(session, with_z):
    """All areas and isles of a large area with 200 boundaries stay, and
    every boundary is simplified"""
    name = create(
        session,
        "ring_3d" if with_z else "ring",
        ring(with_z),
        "nz" if with_z else "n",
    )
    before = topology(session, name)
    output, stderr = generalize(session, name, 10)
    assert "not modified" not in stderr
    after = topology(session, output)
    for key in ("areas", "islands", "boundaries", "centroids"):
        assert after[key] == before[key], key
    assert before["areas"] == 4 * N_SIDE + 1
    # 2 vertices left from each wiggling boundary of 20 vertices
    sizes = [len(points) for points in boundaries(session, output)]
    assert sizes == [2] * len(sizes)
    assert len(sizes) == 3 * 4 * N_SIDE + 4
    assert area_cat(session, output, 1250, 1250) == 1
    assert area_cat(session, output, 25, -25) == 2


def test_centroid_stays_inside(session):
    """A boundary is not simplified if the centroid would be outside"""
    name = create(
        session,
        "spike",
        "B 5\n 0 100\n 40 100\n 50 130\n 60 100\n 100 100\n"
        "B 4\n 100 100\n 100 0\n 0 0\n 0 100\n"
        "C 1 1\n 50 120\n 1 1\n",
    )
    output, stderr = generalize(session, name, 40)
    assert "1 boundaries were not modified" in stderr
    assert (50, 130) in vertices(session, output)
    assert area_cat(session, output, 50, 120) == 1


def test_centroid_stays_inside_3d(session):
    """The centroid test uses x and y only, as topology is 2D: a centroid
    below the boundaries of a 3D map is protected too"""
    name = create(
        session,
        "spike_3d",
        "B 5\n 0 100 100\n 40 100 100\n 50 130 100\n 60 100 100\n 100 100 100\n"
        "B 4\n 100 100 100\n 100 0 100\n 0 0 100\n 0 100 100\n"
        "C 1 1\n 50 120 0\n 1 1\n",
        "nz",
    )
    output, stderr = generalize(session, name, 40)
    assert "1 boundaries were not modified" in stderr
    assert (50, 130) in vertices(session, output)
    assert area_cat(session, output, 50, 120) == 1


def test_centroid_stays_outside_isle(session):
    """An isle boundary is not simplified if it would cover the centroid of
    the area around the isle"""
    name = create(
        session,
        "notch",
        "B 5\n 0 0\n 0 100\n 100 100\n 100 0\n 0 0\n"
        "B 5\n 30 70\n 45 70\n 50 50\n 55 70\n 70 70\n"
        "B 4\n 70 70\n 70 30\n 30 30\n 30 70\n"
        "C 1 1\n 50 60\n 1 1\nC 1 1\n 50 40\n 1 2\n",
    )
    output, stderr = generalize(session, name, 25)
    assert "1 boundaries were not modified" in stderr
    assert (50, 50) in vertices(session, output)
    after = topology(session, output)
    assert (after["areas"], after["centroids"]) == (2, 2)
    assert area_cat(session, output, 50, 60) == 1
    assert area_cat(session, output, 50, 40) == 2


def test_boundary_without_area(session):
    """A boundary which does not close a ring is simplified"""
    name = create(session, "dangle", "B 5\n 0 0\n 10 3\n 20 0\n 30 3\n 40 0\n")
    output, stderr = generalize(session, name, 5)
    assert "not modified" not in stderr
    assert boundaries(session, output) == [[(0, 0), (40, 0)]]


def test_boundary_without_area_next_to_area(session):
    """A boundary which does not close a ring is simplified in a map with
    areas, and the areas stay"""
    name = create(
        session,
        "dangle_area",
        "B 5\n 0 0\n 0 100\n 100 100\n 100 0\n 0 0\n"
        "C 1 1\n 50 50\n 1 1\n"
        "B 5\n 200 0\n 210 3\n 220 0\n 230 3\n 240 0\n",
    )
    output, stderr = generalize(session, name, 5)
    assert "not modified" not in stderr
    assert [(200, 0), (240, 0)] in boundaries(session, output)
    after = topology(session, output)
    assert (after["areas"], after["centroids"]) == (1, 1)
    assert area_cat(session, output, 50, 50) == 1
