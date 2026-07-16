# Publishing nautilus-fyers

The distribution is already built and validated under `dist/`:

- `nautilus_fyers-0.1.0-py3-none-any.whl`
- `nautilus_fyers-0.1.0.tar.gz`

Both pass `twine check`, and the wheel has been smoke-tested in a clean venv
(imports + live symbol-master download). The name `nautilus-fyers` is
available on PyPI. Credentials (`access.txt`) are excluded via `.gitignore`
and are not in the sdist.

## 1. One-time setup

1. Create a PyPI account: https://pypi.org/account/register/
2. Enable 2FA, then create an API token: https://pypi.org/manage/account/token/
   (scope: "Entire account" for the first upload; re-scope to the project after)
3. Optionally do a dry run on TestPyPI first: https://test.pypi.org/account/register/

## 2. Upload

```bash
# Recommended dry run against TestPyPI:
.venv/bin/twine upload --repository testpypi dist/*
pip install -i https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ nautilus-fyers

# The real thing:
.venv/bin/twine upload dist/*
# username: __token__
# password: pypi-...  (your API token)
```

After that, anyone can:

```bash
pip install nautilus-fyers          # REST client, provider, auth
pip install "nautilus-fyers[live]"  # + websockets for the order socket
```

## 3. Releasing a new version

1. Bump `version` in `pyproject.toml` (and `Cargo.toml` if the Rust crate changed).
2. `.venv/bin/pytest && cargo test --manifest-path crates/adapters/fyers/Cargo.toml`
3. `rm -rf dist && .venv/bin/python -m build && .venv/bin/twine check dist/*`
4. `.venv/bin/twine upload dist/*`

## 4. Recommended: publish the source on GitHub

```bash
git init && git add -A && git commit -m "nautilus-fyers 0.1.0"
gh repo create nautilus-fyers --public --source=. --push
```

`pyproject.toml` already points `Homepage`/`Issues` at
`github.com/sunilsala/nautilus-fyers` — adjust if you pick a different name.
Consider adding a GitHub Actions workflow with *trusted publishing*
(https://docs.pypi.org/trusted-publishers/) so releases upload without long-lived
tokens.

## Known gaps to mention in release notes

- Live market-data streaming needs the binary HSM codec (order socket is fully
  functional; REST quotes/history work).
- Nautilus-native object conversion (`integration.py`) currently covers Equity.
