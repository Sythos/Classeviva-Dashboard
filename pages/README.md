# Pages source and publishing

The public site uses Material for MkDocs. English source files are in `pages/en/docs/`. Italian pages are translations of the English source and are in `pages/it/docs/`.

For a version tag, the release workflow does these steps:

1. The tag run builds the two language sites.
2. The tag run creates and verifies a signed provenance attestation for `cvv_dashboard.zip`.
3. The tag run creates the release.
4. The job `start-pages-deploy` starts a second run on `main`. It gives the commit SHA of the tag to that run.

Only a `workflow_dispatch` run on `main` deploys the two sites to GitHub Pages (job `deploy-pages`). The Marketplace and the HACS catalog use the release archive. It contains only `custom_components/cvv_dashboard/`.

## Source of the site

| Run | Source of the sites |
| --- | --- |
| Deploy after a version tag | The commit of the tag, from the input `source_sha` |
| Manual run with an empty `source_sha` | The commit of `main` at the start of the run |

The workflow file and the order check always come from `main`.

The run summary shows the source SHA. The site also contains this SHA in `source.txt`.

Before each deploy, `.github/scripts/pages-order.sh` compares the source with `source.txt` of the live site:

- If the live source is newer, the job does not deploy and shows a warning.
- If the script cannot read the live source, the job fails.
- If the source is not a commit of `main`, the job fails.

To restore old text, revert the commit on `main`. Then start a manual run.

GitHub keeps only one waiting deploy job. If GitHub cancels a newer job, start a manual run on `main`.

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
3. Select **Run workflow** and choose `main`. Keep `source_sha` empty.
4. Wait for the workflow to deploy the site.

This manual run builds and deploys the guide. It does not create a release. A later version tag also deploys the guide, through a second run on `main`. The site URL is `https://sythos.github.io/Classeviva-Dashboard/`.
