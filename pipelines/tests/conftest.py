from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def cube_dir() -> Path:
    return REPO / "tests" / "fixtures" / "tile_cube"
