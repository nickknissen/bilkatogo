import subprocess
import sys

import bilkatogo
from bilkatogo.recipes import RecipeReader


def test_every_public_name_can_be_imported_from_the_package() -> None:
    for name in bilkatogo.__all__:
        assert getattr(bilkatogo, name) is not None, name


def test_the_recipe_reader_is_exported_from_the_package() -> None:
    assert bilkatogo.RecipeReader is RecipeReader


def test_importing_the_package_does_not_load_the_recipes_module() -> None:
    # ADR 0007: the recipes module stays apart, so it is loaded when asked for.
    check = (
        "import sys, bilkatogo; "
        "assert 'bilkatogo.recipes' not in sys.modules; "
        "bilkatogo.RecipeReader; "
        "assert 'bilkatogo.recipes' in sys.modules"
    )

    subprocess.run([sys.executable, "-c", check], check=True)


def test_a_name_the_package_does_not_have_is_an_attribute_error() -> None:
    assert not hasattr(bilkatogo, "NoSuchName")
