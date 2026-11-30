import pytest

from tally import prove


@pytest.fixture(autouse=True)
def _closed_breaker():
    """Every test starts with the live client's circuit breaker closed."""
    prove.breaker = prove.Breaker()
    yield
    prove.breaker = prove.Breaker()
