"""Reading and validating ``site.toml``."""

import pytest

from flash_cards import create_app
from flash_cards.config import load_site


def test_optional_settings(site):
    assert site.repository == "https://example.com/demo"
    assert site.unchecked_domains == ("blocks-robots.example",)


def test_storage_prefix_can_be_left_empty(site_dir):
    toml = site_dir / "site.toml"
    toml.write_text(
        'storage_prefix = ""\n' + toml.read_text(encoding="utf-8"), encoding="utf-8"
    )
    client = create_app(site_dir).test_client()
    html = client.get("/card/algebra/function").get_data(as_text=True)
    assert "'visited_cards'" in html
    assert "FC_STORAGE_PREFIX" not in html


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ('id = "demo"', 'id = "My Demo"', "'id' must be"),
        ('name = "Demo Flash Cards"\n', "", "'name' must be"),
        ('url_prefix = "/cards/demo"', 'storage_prefix = "a\'b"', "storage_prefix"),
        ("required = [", 'required = "Definition"\nother = [', "required"),
        (
            'unchecked_domains = ["blocks-robots.example"]',
            "unchecked_domains = 1",
            "un",
        ),
        (
            '"Geometry" = "#10b981"',
            '"Geometry" = "#10b981"\n"Logic Proof" = "#654321"',
            "share a URL slug",
        ),
    ],
)
def test_bad_settings_are_reported(site_dir, old, new, message):
    toml = site_dir / "site.toml"
    text = toml.read_text(encoding="utf-8")
    assert old in text
    toml.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_site(site_dir)


def test_folder_without_settings_is_reported(tmp_path):
    with pytest.raises(ValueError, match=r"No site\.toml"):
        load_site(tmp_path)
