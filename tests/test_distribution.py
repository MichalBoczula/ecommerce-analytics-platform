from importlib.metadata import distribution

import ecommerce_analytics_platform


def test_distribution_includes_importable_package() -> None:
    package = distribution("ecommerce-analytics-platform")

    assert package.metadata["Name"] == "ecommerce-analytics-platform"
    assert ecommerce_analytics_platform.__spec__ is not None
