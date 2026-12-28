# Contributing to FAuth

Thanks for helping improve `fauth`. This guide covers how to report problems,
set up a development environment, and get a change merged.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Reporting bugs and requesting features

- Search [existing issues](https://github.com/justmatias/fauth/issues) first.
- Open a new issue with the **Bug report** or **Feature request** template.
- For a bug, include the `fauth`, FastAPI and Python versions and a minimal
  example that reproduces it.
- **Do not report security vulnerabilities in public issues.** Follow the
  [security policy](SECURITY.md) instead.

## Development setup

You need Python 3.12 or newer and [uv](https://github.com/astral-sh/uv).

```bash
git clone https://github.com/<your-username>/fauth.git
cd fauth
uv sync --all-groups
uv run pre-commit install
```

## Running checks

CI runs the same two commands on Python 3.12, 3.13 and 3.14. Run them before
you push:

```bash
uv run poe format   # pre-commit: ruff, pylint, mypy, bandit, gitleaks, ...
uv run poe test     # pytest with coverage
```

To preview the documentation locally:

```bash
uv run --extra docs mkdocs serve
```

## Commits added by CI

On pull requests from branches of this repository, CI may push commits that
update the pre-commit hooks and the shared rule packs. Pull before you push
again. A rule upgrade can report new findings, which the same pull request has
to fix. Pull requests from forks and from Dependabot are not updated.

## Making a change

1. Fork the repository and create a branch from `main`, named
   `type/short-description` (for example `fix/refresh-token-expiry`).
2. Keep each pull request focused on one change.
3. Add or update tests for any behavior you change. Tests use `pytest`; put
   shared setup in fixtures.
4. Update the docs in `docs/` when you change public behavior.
5. Open a pull request against `main` and fill in the template.

## Commit messages

Releases are automated with
[python-semantic-release](https://python-semantic-release.readthedocs.io/), so
commit messages and pull request titles must follow
[Conventional Commits](https://www.conventionalcommits.org/):

```text
type(scope): summary in the imperative mood
```

Allowed types:

| Type       | Use for                                    | Release |
| ---------- | ------------------------------------------ | ------- |
| `feat`     | A new feature                              | minor   |
| `fix`      | A bug fix                                  | patch   |
| `refactor` | A code change that does not alter behavior | none    |
| `docs`     | Documentation only                         | none    |
| `chore`    | Tooling, CI, dependencies                  | none    |

Mark a breaking change with `!` after the type (`feat!: ...`) or a
`BREAKING CHANGE:` footer. Do not edit the version in `pyproject.toml` or
`docs/changelog.md` by hand; the release workflow does it.

## License

By contributing, you agree that your contributions are licensed under the
[MIT License](LICENSE).
