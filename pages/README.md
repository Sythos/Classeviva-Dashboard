# Pages source and publishing

The public site uses Material for MkDocs. English source files are in `pages/en/docs/`. Italian pages are translations of the English source and are in `pages/it/docs/`.

For a version tag, the release workflow does these steps:

1. The tag run builds the two language sites.
2. The tag run creates and verifies a signed provenance attestation for `cvv_dashboard.zip`.
3. The tag run creates the release.
4. The job `start-pages-deploy` starts a second run on `main`.

Only a `workflow_dispatch` run on `main` deploys the two sites to GitHub Pages (job `deploy-pages`). The Marketplace and the HACS catalog use the release archive. It contains only `custom_components/cvv_dashboard/`.

## Install the documentation tools

From the repository root, run:

~~~powershell
python -m pip install -r pages/requirements.txt
~~~

## Build the site

To build both languages on your computer, run:

~~~powershell
python -m mkdocs build --strict --config-file pages/en/mkdocs.yml
python -m mkdocs build --strict --config-file pages/it/mkdocs.yml
~~~

The English site is in `.pages-build/en/`. The Italian site is in `.pages-build/it/`.

The `Pages` job of the `Validation` workflow runs the same two builds on each pull request. The job does not deploy the sites.

## Publish the first site

1. Set the Pages source to **GitHub Actions** in the repository settings.
2. Open **Actions** and select **Release**.
3. Select **Run workflow** and choose `main`.
4. Wait for the workflow to deploy the site.

This manual run builds and deploys the guide. It does not create a release. A later version tag also deploys the guide, through a second run on `main`. The site URL is `https://sythos.github.io/Classeviva-Dashboard/`.
