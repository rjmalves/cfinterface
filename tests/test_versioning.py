import pytest

from cfinterface.versioning import SchemaVersion, resolve_version


class A:
    pass


class B:
    pass


class C:
    pass


def test_resolve_version_exact_match():
    assert resolve_version("v1", {"v1": [A], "v2": [B]}) == [A]


def test_resolve_version_between_versions():
    assert resolve_version("v1.5", {"v1": [A], "v2": [B]}) == [A]


def test_resolve_version_above_all():
    assert resolve_version("v3", {"v1": [A], "v2": [B]}) == [B]


def test_resolve_version_below_all():
    assert resolve_version("v0", {"v1": [A], "v2": [B]}) is None


def test_resolve_version_empty_dict():
    assert resolve_version("v1", {}) is None


def test_resolve_version_numeric_keys():
    # Numeric comparison: 28 <= 28.12 < 28.16 < 29.4.1
    assert resolve_version(
        "28.12", {"28": [A], "28.16": [B], "29.4.1": [C]}
    ) == [A]


def test_resolve_version_numeric_exact():
    assert resolve_version("28.16", {"28": [A], "28.16": [B]}) == [B]


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        ("31.0.1", None),
        ("31.14", [B]),
        ("32.8.2", [B]),
        ("32.9", [C]),
        ("32.9.1", [C]),
        ("32.10", [C]),
        ("32.15.1_coin", [C]),
        ("32.15.1(L)", [C]),
        ("33.0", [C]),
    ],
)
def test_resolve_version_multidigit_and_suffixes(requested, expected):
    versions = {"31.0.2": [A], "31.1.2": [B], "32.9": [C]}
    assert resolve_version(requested, versions) == expected


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        ("30.9", None),
        ("31.0", [A]),
        ("32.2", [A]),
        ("32.8", [A]),
        ("32.9", [A]),
        ("32.10", [B]),
        ("32.11", [B]),
    ],
)
def test_resolve_version_single_digit_against_multidigit(requested, expected):
    versions = {"31.0": [A], "32.10": [B]}
    assert resolve_version(requested, versions) == expected


def test_resolve_version_suffix_equivalence_and_exact_match():
    assert resolve_version("32.15.1", {"32.15.1_coin": [A]}) == [A]
    assert resolve_version("32.15.1_coin", {"32.15.1": [A]}) == [A]
    versions = {"32.15.1": [A], "32.15.1_coin": [B]}
    assert resolve_version("32.15.1", versions) == [A]
    assert resolve_version("32.15.1_coin", versions) == [B]


def test_resolve_version_suffix_does_not_outrank_patch():
    versions = {"32.15.1_coin": [A], "32.15.1.1": [B]}
    assert resolve_version("32.15.1", versions) == [A]
    assert resolve_version("32.15.1.1", versions) == [B]
    assert resolve_version("32.15.1-beta", {"32.9": [A], "32.15.1": [B]}) == [B]


def test_resolve_version_intermediate_suffix_and_non_numeric_tail():
    assert resolve_version("32.9_x.2", {"32.9.1": [A], "32.10": [B]}) == [A]
    assert resolve_version("32.9.foo", {"32.9": [A], "32.10": [B]}) == [A]
    assert resolve_version("32..1", {"32.0.1": [A], "32.1": [B]}) == [A]


def test_resolve_version_unsorted_dict():
    versions = {"32.9": [B], "32.10": [C], "31.1.2": [A]}
    assert resolve_version("32.2", versions) == [A]
    assert resolve_version("32.9.5", versions) == [B]
    assert resolve_version("32.15.1_coin", versions) == [C]


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        ("v1", None),
        ("v1.5", [A]),
        ("v1.9", [A]),
        ("v1.10", [B]),
        ("v1.10_coin", [B]),
        ("v2", [C]),
        ("v10", [C]),
    ],
)
def test_resolve_version_prefixed_multidigit(requested, expected):
    versions = {"v1.2": [A], "v1.10": [B], "v2": [C]}
    assert resolve_version(requested, versions) == expected


def test_resolve_version_prefixed_non_numeric_and_mixed():
    rev_versions = {"rev": [A], "rev2": [B], "rev10": [C]}
    assert resolve_version("rev", rev_versions) == [A]
    assert resolve_version("rev1", rev_versions) == [A]
    assert resolve_version("rev2.5", rev_versions) == [B]
    assert resolve_version("rev10", rev_versions) == [C]

    alpha_versions = {"alpha": [A], "beta": [B]}
    assert resolve_version("alpha", alpha_versions) == [A]
    assert resolve_version("gamma", alpha_versions) == [B]
    assert resolve_version("0", alpha_versions) is None

    mixed_versions = {"1.0": [A], "v1": [B], "alpha": [C]}
    assert resolve_version("", mixed_versions) is None
    assert resolve_version("1.5", mixed_versions) == [A]
    assert resolve_version("alpha", mixed_versions) == [C]
    assert resolve_version("v1.5", mixed_versions) == [B]


def test_blockfile_read_resolves_multidigit_version():
    from cfinterface.components.block import Block
    from cfinterface.files.blockfile import BlockFile

    class OldBlock(Block):
        BEGIN_PATTERN = "BEGIN"
        END_PATTERN = "END"

        def read(self, file, *args, **kwargs):
            self.data = ["old", file.readline()]
            file.readline()

    class NewBlock(Block):
        BEGIN_PATTERN = "BEGIN"
        END_PATTERN = "END"

        def read(self, file, *args, **kwargs):
            self.data = ["new", file.readline()]
            file.readline()

    class VersionedNumericBlockFile(BlockFile):
        BLOCKS = [OldBlock]
        VERSIONS = {"31.1.2": [OldBlock], "32.9": [NewBlock]}

    content = "BEGIN\npayload\nEND\n"
    f_old = VersionedNumericBlockFile.read(content, version="32.2")
    f_new = VersionedNumericBlockFile.read(content, version="32.15.1_coin")
    assert len(list(f_old.data.of_type(OldBlock))) == 1
    assert len(list(f_old.data.of_type(NewBlock))) == 0
    assert len(list(f_new.data.of_type(NewBlock))) == 1
    assert len(list(f_new.data.of_type(OldBlock))) == 0
    assert f_old.validate(version="32.2").expected_types == [OldBlock]
    assert f_old.validate(version="32.2").missing_types == []
    assert f_new.validate(version="32.15.1_coin").expected_types == [NewBlock]
    assert f_new.validate(version="32.15.1_coin").missing_types == []


def test_schema_version_construction():
    sv = SchemaVersion(key="v1", components=[A], description="initial")
    assert sv.key == "v1"
    assert sv.components == [A]
    assert sv.description == "initial"


def test_schema_version_default_description():
    assert SchemaVersion(key="v1", components=[A]).description == ""


def test_schema_version_immutability():
    sv = SchemaVersion(key="v1", components=[A])
    with pytest.raises(AttributeError):
        sv.key = "v2"  # type: ignore[misc]


def test_schema_version_equality():
    sv1 = SchemaVersion(key="v1", components=[A], description="release")
    sv2 = SchemaVersion(key="v1", components=[A], description="release")
    assert sv1 == sv2


def test_import_from_top_level():
    from cfinterface import SchemaVersion as SV  # noqa: F401
    from cfinterface import resolve_version as rv

    assert SV is SchemaVersion
    assert rv is resolve_version


from cfinterface.versioning import (  # noqa: E402
    VersionMatchResult,
    validate_version,
)


class TypeA:
    pass


class TypeB:
    pass


class DefaultType:
    pass


def test_version_match_result_construction():
    r = VersionMatchResult(True, [TypeA], [TypeA], [], [], 0.0)
    assert r.matched is True
    assert r.expected_types == [TypeA]
    assert r.default_ratio == 0.0


def test_validate_version_all_matched():
    items = [TypeA(), TypeB(), DefaultType()]
    result = validate_version(items, [TypeA, TypeB], DefaultType)
    assert result.matched is True
    assert result.missing_types == []
    assert result.default_ratio == pytest.approx(1 / 3)


def test_validate_version_missing_type():
    items = [TypeA(), DefaultType()]
    result = validate_version(items, [TypeA, TypeB], DefaultType)
    assert result.matched is False
    assert TypeB in result.missing_types


def test_validate_version_all_defaults():
    items = [DefaultType(), DefaultType()]
    result = validate_version(items, [TypeA, TypeB], DefaultType)
    assert result.matched is False
    assert result.default_ratio == 1.0
    assert set(result.missing_types) == {TypeA, TypeB}


def test_validate_version_high_default_ratio_below_threshold():
    items = [TypeA(), TypeB(), DefaultType(), DefaultType(), DefaultType()]
    result = validate_version(items, [TypeA, TypeB], DefaultType, threshold=0.8)
    assert result.matched is True  # 0.6 < 0.8 and no missing types


def test_validate_version_high_default_ratio_above_threshold():
    items = [TypeA(), TypeB(), DefaultType(), DefaultType(), DefaultType()]
    result = validate_version(items, [TypeA, TypeB], DefaultType, threshold=0.5)
    assert result.matched is False  # 0.6 >= 0.5


def test_validate_version_unexpected_types():
    items = [TypeA(), TypeB()]
    result = validate_version(items, [TypeA], DefaultType)
    assert TypeB in result.unexpected_types


def test_validate_version_empty_data():
    items = []
    result = validate_version(items, [TypeA], DefaultType)
    assert result.default_ratio == 1.0
    assert result.matched is False


def test_import_version_match_result():
    from cfinterface import VersionMatchResult as VMR  # noqa: F401
    from cfinterface import validate_version as vv

    assert VMR is not None
    assert vv is not None
