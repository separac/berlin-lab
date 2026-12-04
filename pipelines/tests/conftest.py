from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def cube_dir() -> Path:
    return REPO / "tests" / "fixtures" / "tile_cube"


@pytest.fixture
def lod2_box() -> Path:
    """One 10 x 8 x 6 m building (CityGML 1.0) with a window hole and a closure surface."""
    return REPO / "tests" / "fixtures" / "lod2" / "box.gml"
