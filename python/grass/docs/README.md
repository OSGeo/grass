# GRASS Python Docs

## Local Development

### Prerequisites

From the repository root, install the documentation dependencies listed in
[requirements.txt](requirements.txt).

```bash
pip install -r python/grass/docs/requirements.txt
```

### Build the Documentation

Run the following command from the repository root.

```bash
make sphinxdoclib
```

This will generate the documentation in the `dist` directory.

### View the Documentation

To view the documentation, open the `index.html` file in the
`dist/docs/html/libpython`
directory with a local web server.

## CI/CD

The documentation is built and deployed automatically using GitHub Actions.
The workflow is triggered on every push to the `main` branch `.github/workflows/documentation.yml`.
