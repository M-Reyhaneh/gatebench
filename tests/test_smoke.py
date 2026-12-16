import gatebench


def test_package_imports_and_has_version():
    assert gatebench.__version__ == "0.1.0"
