# Releasing `useceleris-server`

The **Release** workflow publishes the package to PyPI with PyPI trusted publishing. The workflow gets a short-lived PyPI credential only after a reviewer approves the `release` environment. No PyPI token is kept in the repository, in GitHub secrets, or on a developer machine. Do not upload a version from a local machine.

## One-time setup

The PyPI project `useceleris-server` has a GitHub Actions trusted publisher with these values:

| Setting | Value |
| --- | --- |
| Owner | `useceleris` |
| Repository | `sdk-py-server` |
| Workflow | `release.yml` |
| Environment | `release` |

The repository also has:

- a protected `release` branch, which holds the reviewed source of each release;
- a `release` environment with a required reviewer.

## Prepare a release

1. Publish the client version that this package needs. See `docs/readme.md` in `sdk-py-client`.
2. Make sure that `main` has the changes and that its CI passes.
3. Make a `release-prep/x.y.z` branch from `main`.
4. Set the final `x.y.z` version in `pyproject.toml`, three numbers without a suffix. Set the `useceleris-client` requirement to the published client version, then run `uv lock`.
5. Open a pull request from `release-prep/x.y.z` into `release`. Merge it after review.

## Release

1. In GitHub Actions, open **Release**. Click **Run workflow** and select the `release` branch. On any other branch, the workflow skips all jobs.
2. The workflow checks the version and runs `uv run --locked nox` without `CELERIS_CLIENT_SOURCE`, so the suites run against the client from PyPI that `uv.lock` pins. Then it builds the wheel and the source distribution, and imports the wheel in a clean environment.
3. The `publish` job waits at the `release` environment. Review the run, then select **Approve and deploy**.
4. The job uploads the files that the build job made, then makes the tag `vx.y.z` on the release commit and the GitHub release.
5. Run `make smoke` to install the published version from PyPI in a fresh environment.

A PyPI version cannot be replaced. Do not run the workflow again after PyPI accepts a version. To correct a bad release, publish a new version.
