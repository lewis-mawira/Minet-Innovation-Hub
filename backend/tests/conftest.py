import pytest

from helpers import reset_admin


@pytest.fixture(scope="session", autouse=True)
def restore_admin_at_end():
    yield
    reset_admin()
