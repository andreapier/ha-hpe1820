#!/bin/bash
#
# Download test fixtures and dependency constraints from a Home Assistant release.
#
#   Usage: ./scripts/download_fixtures.sh <Home Assistant Version>
#   Example: ./scripts/download_fixtures.sh 2021.3.4
set -e

# Parameters
VERSION=$1

# Abort if no version is specified
if [ -z "$VERSION" ]; then
    echo "Usage: ./scripts/download_fixtures.sh <Home Assistant Version>"
    exit 1
fi

# Variables
DOWNLOAD_FOLDER=$(mktemp -d)
trap 'rm -rf "$DOWNLOAD_FOLDER"' EXIT
HASS_TESTS_FOLDER=$DOWNLOAD_FOLDER/core-$VERSION/tests/

# Download the archive before replacing the generated fixtures.
echo "Downloading Home Assistant $VERSION"
curl --fail --silent --show-error --location \
    "https://codeload.github.com/home-assistant/core/tar.gz/refs/tags/$VERSION" \
    -o "$DOWNLOAD_FOLDER/core.tar.gz"
ARCHIVE=$DOWNLOAD_FOLDER/core.tar.gz

# Remove previous folder if exists
if [ -d "tests/hass" ]; then
    echo "Removing previous tests/hass/ folder"
    rm -rf tests/hass
fi

CORE_FOLDER=core-$VERSION
tar -C "$DOWNLOAD_FOLDER" -xf "$ARCHIVE" "$CORE_FOLDER/.python-version" "$CORE_FOLDER/homeassistant/package_constraints.txt"

if tar -tf "$ARCHIVE" | grep -F "$CORE_FOLDER/packages/pytest-homeassistant/pyproject.toml" > /dev/null; then
    tar -C "$DOWNLOAD_FOLDER" -xf "$ARCHIVE" "$CORE_FOLDER/packages/pytest-homeassistant"
    mkdir -p tests/hass
    mv "$DOWNLOAD_FOLDER/$CORE_FOLDER/packages/pytest-homeassistant" tests/hass/
else
    # Older releases ship fixtures as part of the Core test tree.
    tar -C "$DOWNLOAD_FOLDER" --exclude='*/components/*' --exclude='*/pylint/*' -xf "$ARCHIVE" "$CORE_FOLDER/tests"
    find "$HASS_TESTS_FOLDER" -type f -name 'test_*.py' -delete
    find "$HASS_TESTS_FOLDER" -type f -name '*.py' -exec sed -i 's/from tests\./from tests.hass./g' {} +
    mv "$HASS_TESTS_FOLDER/conftest.py" "$HASS_TESTS_FOLDER/fixtures.py"
    mv "$HASS_TESTS_FOLDER" tests/hass
fi

cp "$DOWNLOAD_FOLDER/$CORE_FOLDER/.python-version" tests/hass/python-version
cp "$DOWNLOAD_FOLDER/$CORE_FOLDER/homeassistant/package_constraints.txt" tests/hass/package_constraints.txt
printf '%s\n' '-c package_constraints.txt' "homeassistant==$VERSION" > tests/hass/requirements.txt

if [ -d tests/hass/pytest-homeassistant ]; then
    printf '%s\n' './tests/hass/pytest-homeassistant' >> tests/hass/requirements.txt
else
    tar -xOf "$ARCHIVE" "$CORE_FOLDER/requirements_test.txt" |
        grep -E '^(pytest|pytest-aiohttp|pytest-asyncio|pytest-cov|pytest-socket|respx|syrupy)=' >> tests/hass/requirements.txt
fi

echo "Home Assistant $VERSION tests are now in tests/hass/"
