# Branching How-To

## Assumptions

The release branch is created from the tag of a major or minor release
(e.g., 8.5.0 for `releasebranch_8_5`) right after the tag is pushed, so see
the assumptions in the `howto_release.md` document.

## Create a New Branch

Given how the branch protection rules are set up and work,
you need to temporarily bypass protection against merge commits on branches.
(We don't want any new merge commits. However, there are merge commits
from the past and they prevent the creation of a new branch when the rules are
applied.)

To bypass, go to _Settings > Rules > Rulesets > Rules for release branches_.
Press _Add bypass_ and add the team or user who is creating the branch (e.g.,
"Repository admin"). Then _Save_ the new settings.

[Create the new branch from the tag using command line](#create-in-command-line).

Now remove the bypass in _Settings_ and _Save_.

## Check the Version

```bash
git fetch upstream
git switch releasebranch_8_5
```

The branch has the version of the release. After the release is published,
it gets the next micro version (e.g., 8.5.1dev), see `howto_release.md`.

## Increase Version on the main Branch

The version number needs to be increased on the main branch immediately after
the release branch is created. Merges to main can continue after that. Then
switch the cronjobs on the server (see `howto_release.md`).

```bash
git switch main
git fetch upstream
git rebase upstream/main
```

Update the version in the source code (use `minor` or `major`):

```bash
./utils/update_version.py minor
```

If you are using a clone you use for building GRASS,
clean up (`make distclean`) your GRASS build to remove
the now outdated generated version numbers.
(You don't need to build GRASS if you have a fresh clone.)

Search for all other mentions of the last few versions to see
if they need to be updated, for example:

```bash
grep --exclude-dir=.git -IrnE "[^0-9^a-z]8[\._][0-9][^0-9]"
grep --exclude-dir=.git -IrnE "grass8.?[0-9]"
```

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

## Server Updates

On grass.osgeo.org (grasslxd), directories need to be created for the next
version, which is now on main:

```bash
cd /var/www/code_and_data/
VER=grass87
mkdir -p ${VER}/manuals \
                ${VER}/source/snapshot \
                ${VER}/binary/mswindows/native \
                ${VER}/binary/linux/snapshot
cd /var/www/html/
ln -s /var/www/code_and_data/${VER} .
```

## Updates of grass-addon Repo

* Add new branch into the build matrix ("jobs") in
[`.github/workflows/ci.yml`](https://github.com/OSGeo/grass-addons/blob/grass8/.github/workflows/ci.yml).

## Additional Notes

### Making Changes in General

If you make changes, commit them, push them to your fork, and create a PR:

```bash
git commit -m "version: ..."
git push origin HEAD:branch-name
```

Release branches accept changes only through PRs, like main (branches older
than 8.6 also accept direct pushes).

### Create in Command Line

Get the tag:

```bash
git fetch upstream --tags
```

Create the branch from the tag:

```bash
git switch -c releasebranch_8_5 8.5.0
```

Push the branch to the upstream repo:

```bash
git push upstream releasebranch_8_5
```
