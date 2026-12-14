# Branching How-To

## Assumptions

Given the creation of a new release branch will typically happen right
before RC1 of a new release series, please see assumptions in the
`howto_release.md` document.

## Before You Start

The first release candidate is created right after the branch, so that
nothing is backported to the new branch in between. Prepare the main branch
in the days before:

1. Create the [milestones](#milestones) for the version which comes after
   the release (e.g., 8.7.0) and for the first micro release (e.g., 8.6.1),
   if they do not exist.
2. Announce a soft freeze of the main branch in the release topic at
   <https://discourse.osgeo.org> and in a pinned GitHub issue. Until the
   branch is created, only documentation, tests, CI changes, and safe bug
   fixes are merged.
3. Go through the open PRs and issues in the milestone of the release
   (e.g., 8.6.0). Merge what is ready and move the rest, bug fixes to the
   micro release, and drafts and everything else to the next version.
   Assign open PRs without a milestone to the next version, too. When such
   a PR is merged before the branch is created, change its milestone to the
   release (a milestone which is already set is kept on merge).
4. If a workaround for a problem in a dependency is merged, open an issue
   for its removal which links the PR.

The release branch starts from the latest commit on the main branch, so check
that the CI checks pass for that commit, e.g., at
[GitHub Branches](https://github.com/OSGeo/grass/branches), and that no PR
which should be in the new branch from the beginning is about to be merged.
After the branch is created, changes get to it only as backports.

## Create a New Branch

Given how the branch protection rules are set up and work,
you need to temporarily bypass protection against merge commits on branches.
(We don't want any new merge commits. However, there are merge commits
from the past and they prevent the creation of a new branch when the rules are
applied.)

To bypass, go to _Settings > Rules > Rulesets > Rules for release branches_.
Press _Add bypass_ and add the team or user who is creating the branch (e.g.,
"Repository admin"). Then _Save_ the new settings.

Use GitHub web interface to create a new branch:

1. Go to _branches_ (<https://github.com/OSGeo/grass/branches>).
2. Copy the name of one of the existing branches.
3. Click _New branch_.
4. Paste the name of the existing branch.
5. Modify the name.
6. Click _Create branch_.

As an alternative to creation in GitHub, you can
[create a new branch using command line](#create-in-command-line).

Now remove the bypass in _Settings_ and _Save_.

## Check the New Branch

Get the new branch and check that it contains what you expect.
The following picks the newest release branch, so the name printed should be
the one you just created. The commands below use this and other Bash
variables, so set them again if you continue in a new terminal.

```bash
git fetch --prune upstream
BRANCH=$(git branch -r --list "upstream/releasebranch_*" \
    --sort=-v:refname --format="%(refname:lstrip=3)" | head -n 1)
echo "$BRANCH"
git switch $BRANCH
git log --max-count=5
```

The version on the release branch does not change at this point.
It stays a development version (e.g., 8.6.0dev) until the first release
candidate is created (see `howto_release.md`). Check it and store
the version of the new branch for the later steps:

```bash
./utils/update_version.py status
eval $(./utils/update_version.py status --bash)
BRANCH_VERSION=$MAJOR.$MINOR
echo "$BRANCH_VERSION"
```

Note down the commit hash where the branch was created to record it in the
[release history overview](https://grass.osgeo.org/about/history/releases/).
The instructions for updating the website come later in the procedure.
The following gives that commit even after the first backports:

```bash
git merge-base upstream/main upstream/$BRANCH
```

## Increase Version on the main Branch

The version number needs to be increased on the main branch.

```bash
git switch main
git fetch upstream
git rebase upstream/main
```

Update the version in the source code (use `minor` or `major`):

```bash
./utils/update_version.py minor
eval $(./utils/update_version.py status --bash)
MAIN_VERSION=$MAJOR.$MINOR
echo "$MAIN_VERSION"
```

If you are using a clone you use for building GRASS,
clean up (`make distclean`) your GRASS build to remove
the now outdated generated version numbers.
(You don't need to build GRASS if you have a fresh clone.)

The version is also written in other files, mostly as a part of a directory
or executable name (e.g., `grass86`). Currently, these are the Dockerfiles
(`Dockerfile` and `docker/*/Dockerfile`), `.github/workflows/osgeo4w.yml`,
and links to the manual in `doc/python_intro.md`. Replace the version there:

```bash
sed -i "s/grass${BRANCH_VERSION/./}/grass${MAIN_VERSION/./}/g" \
    Dockerfile docker/*/Dockerfile \
    .github/workflows/osgeo4w.yml doc/python_intro.md
```

Then, search for all other mentions of the version to see
if they need to be updated, for example:

```bash
git grep -n -I -E "grass${BRANCH_VERSION/./.?}" \
    -- ":!locale" ":!doc/development"
git grep -n -I -E "(^|[^0-9.])${BRANCH_VERSION/./[._]}([^0-9]|$)" \
    -- ":!locale" ":!doc/development"
```

Not all matches are to be changed. Statements about when a feature was
introduced (e.g., "since 8.6") stay as they are, and so do examples which
are not tied to the current version. The search skips translations and
this directory.

After the check and update, commit

```bash
git switch -c update-version
git add -p
./utils/update_version.py suggest
git commit -m "version: ..."
git push --set-upstream origin update-version
```

Create a PR and review and merge it as soon as possible to avoid having
the wrong version on the branch in case other PRs need to be merged.
The milestone for the new version needs to exist before the PR is merged
(see [Milestones](#milestones) below) because merged PRs are assigned
to a milestone according to the version on the main branch.

## GitHub Repository Updates

### Renovate

Renovate updates dependencies only on the branches listed in its configuration,
so add the new branch to `baseBranchPatterns` in `renovate.json5`
in a PR to the main branch, for example:

```text
"baseBranchPatterns" : [
  "$default",
  "releasebranch_8_5",
  "releasebranch_8_6",
],
```

In the same PR, remove branches which will no longer get releases.

### Backport Label

PRs which need to be backported to the new branch are marked by a label.
Create the label in the same way as the existing ones
(see [labels](https://github.com/OSGeo/grass/labels?q=backport)),
in the web interface or with GitHub CLI:

```bash
gh label create "backport to ${BRANCH_VERSION:?}" --repo OSGeo/grass \
    --color fcbaed \
    --description "PR needs to be backported to release branch $BRANCH_VERSION"
```

### Milestones

A PR without a milestone gets one automatically when it is merged.
The milestone is determined from the version on the branch the PR was merged
to (see `.github/workflows/milestones.yml`), so a milestone needs to exist
for the new version on the main branch (8.7.0). The milestone for the first
release from the new branch (8.6.0) exists already because PRs merged
to the main branch were assigned to it.
If the milestone for the new version was not created
[before branching](#before-you-start), create it at
<https://github.com/OSGeo/grass/milestones> or with GitHub CLI:

```bash
gh api repos/OSGeo/grass/milestones -f title="${MAIN_VERSION:?}.0"
```

## Server Updates

This part requires access to the server and needs to be done by one of the
development coordinators.

On grass.osgeo.org (grasslxd), new version directories need to be created
for the new version on the main branch (set `VER` by hand, here for 8.7):

```bash
cd /var/www/code_and_data/
VER=grass87
mkdir -p ${VER}/manuals \
                ${VER}/source/snapshot \
                ${VER}/binary/mswindows/native \
                ${VER}/binary/linux/snapshot
```

### Manual for the New Version

The manual for the new version on the main branch needs to be online right
after the version is increased. _g.manual_ and the GUI link to the online
manual of the running version (`grassXY/manuals`), so until the manual is
online, these links lead to a missing page in builds of the main branch.

The manual is published by `fetch_unpack_manual_GHA.sh` (see the cronjobs
below), which takes the manual built for the main branch on GitHub and
unpacks it to the directory given by `GRASSSDEVEL`. Set `GRASSSDEVEL` to
the new version (e.g., 87) and run the script, or wait for its next
scheduled run (every six hours). Change the versions in the other _preview_
jobs only after the manual is online because the preview build copies
the manual of its version to `grass-devel`.

The directory created above needs to exist. Otherwise, the script does not
publish the manual and does not report it. Check that the manual is online,
i.e., that the response is 200 and not 404 (here for 8.7):

```bash
curl -I "https://grass.osgeo.org/grass87/manuals/index.html"
```

The manual of the release branch version (e.g., grass86) stays online as it
was last published from the main branch until the _current stable_ jobs are
switched to the new branch (see below).

### Other Server Updates

Update the `grass-devel` redirect and the winGRASS development packages
as described for new branches in `howto_release.md`
(_Update redirects_ and _Update winGRASS related files_).

The cronjobs on the server have the versions written in the scripts.
The scripts are in the grass-addons repo in
[`utils/cronjobs_osgeo_lxd`](https://github.com/OSGeo/grass-addons/tree/grass8/utils/cronjobs_osgeo_lxd)
and their copies on the server need to be updated together with the repo.

The _preview_ jobs follow the main branch, so they need the new version
right after the version on the main branch is increased:

- `GMINOR` (and `GMAJOR` for a major version) in
  `cron_grass_preview_build_binaries.sh` and
  `cron_grass_preview_src_snapshot.sh`
- `GRASSSDEVEL` in `fetch_unpack_manual_GHA.sh`
- the version directory in the log file path in `cron_job_list_grass`

The _current stable_ jobs follow one release branch. Switch them to the new
branch when it should replace the previous one on the server
(a decision of the development coordinator):

- `GMINOR` (and `GMAJOR`) in `cron_grass_current_stable_build_binaries.sh`
  and `cron_grass_current_stable_src_snapshot.sh`
- `GRASSSTABLE` and the branch name passed to `fetch_and_unpack`
  in `fetch_unpack_manual_GHA.sh`
- the version directory in the log file path in `cron_job_list_grass`
- `GMINOR` in `cron_grass_old_build_binaries.sh` and
  `cron_grass_old_src_snapshot.sh` and their entries in
  `cron_job_list_grass`, if the previous branch should still be built
- a clone of the new branch in the source code directory on the server
  (see `README.md` in the directory with the scripts)

## Updates of grass-addon Repo

Add the new branch into the build matrix (`grass-version`) in
[`.github/workflows/ci.yml`](https://github.com/OSGeo/grass-addons/blob/grass8/.github/workflows/ci.yml)
and remove branches which will no longer get releases.

The workflow building addons for Windows
([`ci-windows.yml`](https://github.com/OSGeo/grass-addons/blob/grass8/.github/workflows/ci-windows.yml))
needs no change for a new branch. It builds for the main branch and for
released versions, which are added during the release procedure.

## Website Updates

Submit the changes to the [website repo](https://github.com/OSGeo/grass-website)
in a single PR:

- Add the branch creation to the release history (use the commit hash you
  saved earlier) in
  [`content/about/history/releases.md`](https://github.com/OSGeo/grass-website/blob/main/content/about/history/releases.md).
- Update the `preview_version` variables in
  [`data/grass.json`](https://github.com/OSGeo/grass-website/blob/main/data/grass.json)
  to the new version on the main branch, so that they match the preview
  jobs on the server.

## Additional Notes

### Making Changes in General

If you make changes, commit them:

```bash
git commit -m "version: ..."
git push
```

(You can directly push to release branches.)

### Create in Command Line

Get the latest main branch:

```bash
git switch main
git fetch upstream
git rebase upstream/main
```

Create the branch named after the current version on the main branch:

```bash
eval $(./utils/update_version.py status --bash)
BRANCH=releasebranch_${MAJOR}_${MINOR}
echo "$BRANCH"
git switch -c $BRANCH
```

Push the version to the upstream repo:

```bash
git push upstream
