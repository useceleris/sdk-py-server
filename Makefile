# Checks and builds this package. Run from the repository root:
#
#   make check   the full check (nox) against the committed uv.lock
#   make dist    check and build, without an upload
#   make smoke   install the published version in a fresh environment
#
# The Release workflow publishes to PyPI; see docs/release.md. Do not upload
# from a local machine.

NAME := $(shell sed -n 's/^name = "\(.*\)"/\1/p' pyproject.toml)
VERSION := $(shell sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)
MODULE := $(subst -,_,$(NAME))

# A release is checked against the published client it pins.
unexport CELERIS_CLIENT_SOURCE

.PHONY: check dist smoke

check:
	uv run --locked nox

dist: check
	rm -rf dist
	uv build

# --prerelease allow also accepts a pre-release version.
smoke:
	uv run --isolated --no-project --refresh --prerelease allow --with "$(NAME)==$(VERSION)" python -c "import $(MODULE)"
	@echo "$(NAME) $(VERSION) installs from PyPI and imports."
