import pytest

from src.domain.shared.exceptions import ValidationError
from src.domain.shared.register import RegisterNo, mask_register


def test_valid_register_is_masked_everywhere() -> None:
    r = RegisterNo.parse(" уб95031412 ")
    assert r.value == "УБ95031412"
    assert r.masked == "УБ****12"
    assert "95031412" not in repr(r) and "95031412" not in str(r)


@pytest.mark.parametrize("raw", ["", "123", "UB95031412", "УБ9503141", "УБ950314123"])
def test_invalid_register_gives_field_error(raw: str) -> None:
    with pytest.raises(ValidationError) as e:
        RegisterNo.parse(raw)
    assert "register_no" in e.value.errors


def test_mask() -> None:
    assert mask_register("СХ93042863") == "СХ****63"
