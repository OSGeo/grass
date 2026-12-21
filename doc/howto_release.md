# How to release GRASS binaries and source code

## Assumptions

- You have communicated with other developers, e.g., through the
  [GRASS developer community on Discourse](https://discourse.osgeo.org/c/grass/developer/61).
- You have communicated with a development coordinator.
- You have evaluated status of issues and PRs associated with the relevant milestone.
- You have already cloned the repo with Git.
- The OSGeo repo is the remote called "upstream".
- Your own fork is the remote called "origin" or "fork".
- You don't have any local un-pushed or un-committed changes.
- You are using Bash or a similar shell.
- For a release from main, merges to main are stopped from the version
  change to the release until the change to the next version (e.g., CI limited
  to selected developers).

A major or minor release (x.Y.0, e.g., 8.6.0) is tagged on the main branch.
Immediately after the tag is pushed, the release branch (e.g.,
`releasebranch_8_6`) is created from the tag and main gets the next version
(e.g., 8.7.0dev), see `doc/development/branching_how-to.md`.
Micro releases (x.y.Z) are tagged on the release branch.

_Note: Some later steps in this text are to be done by the development coordinator
(currently Markus Neteler and Martin Landa) due to needed logins._

## Prepare the local repo

Update your remotes and store the name of the release branch as a Bash
variable. The following picks the newest release branch:

```bash
git fetch --prune upstream
BRANCH=$(git branch -r --list "upstream/releasebranch_*" \
    --sort=-v:refname --format="%(refname:lstrip=3)" | head -n 1)
echo "$BRANCH"
```

The commands below use the variable, so set it again if you continue
in a new terminal. To release from an older branch, set it by hand instead
(e.g., `BRANCH=releasebranch_8_4`). For a major or minor release, use
`BRANCH=main`.

Switch to the branch:

```bash
git switch $BRANCH
```

Confirm that you are on the right branch and have no local changes
and that you have no local unpushed commits:

```bash
# Should show no changes:
git status
# Should give no output at all:
git diff
git diff --staged
# Should give no output:
git log upstream/$BRANCH..HEAD
# There should be no commits which are not visible on GitHub:
git log --max-count=5
```

Now you can rebase updates from the remote your local branch.
Above, you confirmed you have no local commits, so this should happen
without rebasing any local commits, i.e., it should just add the new commits:

```bash
git rebase upstream/$BRANCH
```

Verify the result:

```bash
# Should give no output:
git log upstream/$BRANCH..HEAD
git log HEAD..upstream/$BRANCH
# Should give exactly the same as last commits visible on GitHub:
git log --max-count=5
```

Now or any time later, you can use `git status`, `git log`, and `git show`
to see a branch, latest commits and a last commit including the changes.

```bash
git status
git log --max-count=5
git show
```

## Update VERSION file to release version number

For RCs, modify the VERSION file using the dedicated script. The script needs
the number of the RC (e.g., `rc 1` for RC1). The following takes the number
from the existing RC tags of the version, so it gives 1 when there are none:

```bash
eval $(./utils/update_version.py status --bash)
RC=$(( $(git tag --list "$MAJOR.$MINOR.${MICRO%dev}RC*" | wc -l) + 1 ))
echo "$RC"
./utils/update_version.py rc $RC
```

For a release, change the version after the RC cycle to an official release:

```bash
./utils/update_version.py release
```

The script will compute the correct version string and print a message
containing it into the terminal (e.g., "version: GRASS 3.5.0RC1").

## Create variables

For convenience, create Bash variables with the version update script:

```bash
# Get VERSION and TAG as variables.
eval $(./utils/update_version.py status --bash)
```

If in doubt, run the script without `eval $(...)` to see all the variables created.

## Return to the work

Commit with a commit message suggested by the script, e.g.:

```bash
git diff
./utils/update_version.py suggest
git commit include/VERSION -m "..."
```

Check that there is exactly one commit on your local branch and that it is the
version change:

```bash
git status
git show
```

Push the commit to the upstream repo:

```bash
git push upstream
```

On main, push the commit to your fork and merge it through a PR instead.
The squash merge creates a new commit, so after the merge, drop your local
commit and get the merged one:

```bash
git fetch upstream
git reset --hard upstream/$BRANCH
git show
```

## Create release tag

The tag is created locally, while the release draft is created automatically by
GitHub Actions and can be later edited on GitHub. For background on GitHub releases,
see: <https://help.github.com/en/articles/creating-releases>.

### Check before the tag

A pushed tag is never moved, so check the commit which will be tagged (the
version change at the head of `$BRANCH`) before creating the tag. Several
parts of the release are built only on schedule, by hand, or from the tag,
so the CI of pull requests does not show their problems. Most checks below
have a command and the expected result.

1. The workflows on the branch pass. Not all workflows are required
   checks of pull requests, so look at all which run for pushes to the
   branch:

   ```bash
   gh run list --repo OSGeo/grass --branch "$BRANCH" --event push --limit 50 \
       --json databaseId,headSha,name,status,conclusion \
       --jq '.[] | [.databaseId, .headSha[0:10], .name, .status, .conclusion] | @tsv'
   ```

   Expected: `success` for each workflow on the commit to be tagged. Runs
   of the last commits are often still queued or in progress. When these
   commits are small, such as the version change, `success` for each
   workflow on the commit before them is enough. A failure on any of the
   listed commits needs a look, and a cancelled run needs a rerun
   (`gh run rerun <run id>`).

2. The macOS app builds. Its workflow runs only weekly, by hand, and for
   tags, so start it for the branch and wait for it (about an hour of
   runtime):

   ```bash
   gh workflow run macos_distribute_app.yml --repo OSGeo/grass --ref "$BRANCH"
   sleep 15
   RUN=$(gh run list --repo OSGeo/grass --workflow macos_distribute_app.yml \
       --branch "$BRANCH" --event workflow_dispatch --limit 1 \
       --json databaseId --jq '.[0].databaseId')
   gh run watch "$RUN" --repo OSGeo/grass
   gh run view "$RUN" --repo OSGeo/grass --json jobs \
       --jq '.jobs[] | [.name, .conclusion] | @tsv'
   ```

   Expected: `success` for both the x86_64 and the arm64 job. A cancelled
   job is a failure here, because a runner which is no longer available
   shows as cancelled.

3. [Binder](https://mybinder.org) can build and start the branch. Its
   configuration can't be fixed for the release after the tag is created.
   This check needs a person with a web browser. Open the following link:

   ```bash
   echo "https://mybinder.org/v2/gh/OSGeo/grass/$BRANCH"
   ```

   Expected: JupyterLab opens.

4. The addons for Windows are published. The ones for the new version are
   built only after the tag (see _Addons for Windows_), so check that the
   nightly build works:

   ```bash
   gh release list --repo OSGeo/grass-addons --limit 1
   ```

   Expected: a `windows-addons-...` pre-release from the last few days.

5. The packages can be built. Tell the packagers which commit will be
   tagged. Build the conda-forge recipe from the commit in a PR on your fork
   of [the feedstock](https://github.com/conda-forge/grass-feedstock) and
   wait for its CI. For a release from main, check that the nightly OSGeo4W
   package, which is built from main, is recent:

   ```bash
   COMMIT=$(curl -s https://download.osgeo.org/osgeo4w/v2/x86_64/setup.ini \
       | awk '/^@ grass-dev$/ {p = 1} p && /^version:/ {print $2; exit}' \
       | cut -d- -f3)
   git log -1 --format=%cs "$COMMIT"
   ```

   Expected: the CI of the feedstock passes, and the commit of the nightly
   package is at most a few days old.

6. For a major or minor release, the change of the cron jobs on the server
   is ready:

   ```bash
   gh pr list --repo OSGeo/grass-addons --search "cronjobs in:title"
   ```

   Expected: an open PR which switches the stable and the preview jobs
   (see _Cron jobs_).

### Tag release

Some time was needed to run the checks, so before getting back to creating the tag,
confirm that you are on the right branch which is up to date:

```bash
git status
git log --max-count=5
```

Create an annotated tag (a lightweight tag is okay too, but there is more metadata
stored for annotated tags including a date; message is suggested by the
`./utils/update_version.py` script):

```bash
git tag $TAG -a -m "GRASS $VERSION"
```

List all tags (annotated will be at the top of both lists):

```bash
git tag -n --sort=-creatordate
git tag -n --sort=-taggerdate
```

Now push the tag upstream - this will trigger the
[automated workflows](https://github.com/OSGeo/grass/actions) linked to tags:

```bash
git push upstream $TAG
```

If any of the tag-related jobs fails, open an issue and see what you can do manually
so that you can continue in the release process.

### Create release branch and update main

For a major or minor release, immediately create the release branch from the
tag and increase the version on main, as described in
`doc/development/branching_how-to.md`. The addon and server steps below use
the branch and the new version on main.

### Create release notes

Generate a draft of release notes using a script. The script needs to be
run from the top directory and will expect its configuration files
to be in the _utils_ directory.

The script needs the branch, the previous version (a tag) to compare against,
and the new version. The examples below take the branch from the `$BRANCH`
variable and the new version from the `$VERSION` variable created above.
The previous version is determined from the existing tags and differs for
each case, so check it before generating the notes:

```bash
echo "$PREVIOUS"
```

#### Major and minor releases or their first RC

For a major (X.y.z) or minor (x.Y.z) release or its first RC, the GitHub API gives
good results because it contains contributor handles
and can identify new contributors, so use the _api_ backend. The notes are
relative to the first release of the previous series (e.g., 8.5.0 for 8.6.0),
which is the latest x.y.0 tag before the new one:

```bash
PREVIOUS=$(git tag --list --sort=-v:refname "[0-9]*.[0-9]*.0" \
    | grep -v -x -F "$TAG" | head -n 1)
python ./utils/generate_release_notes.py api $BRANCH $PREVIOUS $VERSION
```

Note that new contributors are the unknown authors, so update the authors,
but also manually create a new contributors section from the original
output of the script.

#### Micro releases

For micro releases (x.y.Z), GitHub API does not give good results because it uses
PRs while the backports are usually direct commits without PRs (cherry-picks).
The _git log_ command operates on commits, so use the _log_ backend. The notes
are relative to the previous final release on the branch (e.g., 8.4.1 for 8.4.2):

```bash
PREVIOUS=$(git describe --tags --abbrev=0 --exclude "*RC*" "$TAG^")
python ./utils/generate_release_notes.py log $BRANCH $PREVIOUS $VERSION
```

#### Between RCs and from last RC to final release

In between RCs and between last RC and final release, the _log_ backend is useful
for showing updates since the last RC, which is the previous tag on the branch
(e.g., 8.4.0RC1 for 8.4.0RC2):

```bash
PREVIOUS=$(git describe --tags --abbrev=0 "$TAG^")
python ./utils/generate_release_notes.py log $BRANCH $PREVIOUS $VERSION
```

#### Edit the release notes

For the final release, the changes accumulated since the first RC need to be
added manually to the result from the _api_ backend.

The script sorts them into categories defined in _utils/release.yml_.
However, these notes need to be manually edited to collapse related items into
one. The commit messages in the local repository usually say enough about
a change to do that. Based on the number and importance of the changes, merge
small sections into a related one, e.g., _Windows_ and _macOS_ into packaging.

Fill in or delete these sections prepared by the script:

- _Highlights_: The most important new features, or critical fixes for micro
  releases. Merge related items and keep related topics next to each
  other. Include new or raised requirements on dependencies only when they bring
  an important feature or break something.
- _Changes in Behavior_: Changes which users need to know about when updating,
  including breaking changes. Say why the behavior changed.
- _Errata_: Fixes of wrongly computed results. Start with the PRs which have the
  [errata label](https://github.com/OSGeo/grass/pulls?q=is%3Apr+is%3Amerged+label%3Aerrata+sort%3Aupdated-desc)
  and then look for other such fixes in the list of changes.

### Modify the release draft

After the automated release job completes, a new release draft will be available
in the GitHub web interface. You can copy-paste the created release notes to
GitHub, replacing the notes generated there, and further modify as needed.

Older release description may or may not be a good inspiration:
<https://github.com/OSGeo/grass/releases>.

To see a list of new add-ons since the last release, filter the merged pull
requests in the
[GRASS addons repository](https://github.com/OSGeo/grass-addons/pulls?q=sort%3Aupdated-desc+is%3Apr+is%3Aopen+sort%3Aupdated-desc+is%3Apr+is%3Aclosed+label%3A%22new+addon%22+).
To filter the list by date, enter the release date of the previous release in
the search field (e.g., `closed:>2025-11-21`).

If RC, mark it as a pre-release, check:

```text
[x] This is a pre-release
```

Other people may edit the draft on GitHub in the meantime. If you prepare the
text elsewhere, compare it with the current draft right before you replace it.

Save the modified draft, but do not publish the release yet.

## Update include/VERSION file

Use the dedicated `update_version.py` script to edit the VERSION file.

After a RC, update to development version:

```bash
./utils/update_version.py dev
```

After a final release, update to the next micro (x.y.Z), minor (x.Y.z),
or major (X.y.y) version. E.g., for micro version, use:

```bash
./utils/update_version.py micro
```

Use _major_ and _minor_ operations for the other version updates.
Use `--help` for details about the options.

After a major or minor release, update the new release branch to the next micro
version (e.g., 8.6.1dev). Main already has the next minor or major version,
see `doc/development/branching_how-to.md`.

Eventually, commit with the suggested commit message and push, e.g.:

```bash
git diff
eval $(./utils/update_version.py status --bash)
./utils/update_version.py suggest
git commit include/VERSION -m "..."
git show
git push upstream
```

A precise message was suggested by the script when switching the version,
but if you lost that output, the _suggest_ subcommand can get the same or
similar message again, although the message provided this way is not
precise after RCs (the script lacks the context about the change unless
it is doing it).

## Publish the release on GitHub

To finish the GitHub-part of the release, find the draft at
<https://github.com/OSGeo/grass/releases>.
Edit the draft of the release again,
reviewing the section about editing the release notes above.
To publish it, use the "Publish release" button.

## Close milestone

For a final release (not release candidate), close the related milestone at
<https://github.com/OSGeo/grass/milestones>.
If there are any open issues or PRs, move them to another milestone
in the milestone view (all can be moved at once by selecting the open
issues and PRs and reassigning the next milestone).

## Upload to OSGeo servers

This part requires extra permissions and needs to be done by one of the
development coordinators.

### Get the tagged version

For the automation, the tagged version of the source code is needed.
First, update the repo to get the tag locally:

```bash
git fetch upstream
```

Get the tagged source code. With the `$BRANCH` variable set as at the
beginning of the procedure, the following gives the latest tag on the branch:

```bash
git checkout $(git describe --tags --abbrev=0 upstream/$BRANCH)
```

Create the Bash variables for version numbers:

```bash
eval $(./utils/update_version.py status --bash)
```

Confirm the version (it should match exactly the tag specified above):

```bash
echo "$VERSION"
```

### Get changelog file for upload

There is also a large changelog file we produce and publish,
fetch the file from the release which was generated by a workflow
linked to the tag:

```bash
wget https://github.com/OSGeo/grass/releases/download/${VERSION}/ChangeLog.gz \
    -O ChangeLog_${VERSION}.gz
```

### Get the source code tarball

Fetch a tarball from GitHub we also publish on OSGeo servers:

```bash
wget https://github.com/OSGeo/grass/releases/download/${VERSION}/grass-${VERSION}.tar.gz \
    -O grass-${VERSION}.tar.gz
wget https://github.com/OSGeo/grass/releases/download/${VERSION}/grass-${VERSION}.tar.gz.sha256 \
    -O grass-${VERSION}.tar.gz.sha256
sha256sum -c grass-${VERSION}.tar.gz.sha256
md5sum grass-${VERSION}.tar.gz > grass-${VERSION}.md5sum
```

### Upload source code tarball to OSGeo servers

Note: servers 'osgeo10-grass' and 'osgeo7-download' only reachable via
jumphost (managed by OSGeo-SAC) - see <https://wiki.osgeo.org/wiki/SAC_Service_Status#grass>

```bash
# Store the source tarball (twice) in (use scp -p FILES grass:):
USER=neteler
SERVER1=osgeo10-grass
SERVER1DIR=/var/www/code_and_data/grass$MAJOR$MINOR/source/
SERVER2=osgeo7-download
SERVER2DIR=/osgeo/download/grass/grass$MAJOR$MINOR/source/
echo $SERVER1:$SERVER1DIR
echo $SERVER2:$SERVER2DIR
eval $(ssh-agent) && ssh-add

# upload along with associated files, creating target dir if still needed
ssh $USER@$SERVER1 "mkdir -p $SERVER1DIR"
scp -p grass-$VERSION.* AUTHORS COPYING ChangeLog_$VERSION.gz \
  INSTALL.md REQUIREMENTS.md CONTRIBUTING.md $USER@$SERVER1:$SERVER1DIR

ssh $USER@$SERVER2 "mkdir -p $SERVER2DIR"
scp -p grass-$VERSION.* AUTHORS COPYING ChangeLog_$VERSION.gz \
  INSTALL.md REQUIREMENTS.md CONTRIBUTING.md $USER@$SERVER2:$SERVER2DIR

# Only at full release (i.e., not for RCs)!
# generate link to "latest" source code
ssh $USER@$SERVER1 "cd $SERVER1DIR ; rm -f grass-$MAJOR.$MINOR-latest.tar.gz"
ssh $USER@$SERVER1 "cd $SERVER1DIR ; ln -s grass-$VERSION.tar.gz grass-$MAJOR.$MINOR-latest.tar.gz"
ssh $USER@$SERVER1 "cd $SERVER1DIR ; rm -f grass-$MAJOR.$MINOR-latest.md5sum"
ssh $USER@$SERVER1 "cd $SERVER1DIR ; ln -s grass-$VERSION.md5sum grass-$MAJOR.$MINOR-latest.md5sum"

# verify
echo "https://grass.osgeo.org/grass$MAJOR$MINOR/source/"
```

### Update redirects

For final minor and major releases (not release candidates and micro releases),
update `grass-stable` redirect at `osgeo10-grass`:

```bash
sudo vim /etc/apache2/sites-enabled/000-default.conf
```

Load the new configuration:

```bash
sudo systemctl reload apache2
```

For new branches: Update `grass-devel` using the steps above.

## Update winGRASS related files

Update the GRASS version at <https://github.com/landam/wingrass-maintenance-scripts>:

- On major or minor version change (on release branch creation) update
  [dev_packages.csv](https://github.com/landam/wingrass-maintenance-scripts/blob/master/dev_packages.csv)
- On release (including RC) update
  [releases.csv](https://github.com/landam/wingrass-maintenance-scripts/blob/master/releases.csv)
  and
  [grass_packager_release.bat](https://github.com/landam/wingrass-maintenance-scripts/blob/fffcd91fb3d1c99854e6e64d1c0361622c7eb83b/grass_packager_release.bat#L12)

Example for 8.3.0RC1: [commit](https://github.com/landam/wingrass-maintenance-scripts/commit/c47b0f30051108bd2e8b52d183e97930c24dfafd)

## Update binary and addon builders

Add the new version to repos which build or test addons:

- <https://github.com/OSGeo/grass-addons/blob/grass8/.github/workflows/ci.yml>
  (currently, for new branches only)

### Addons for Windows

On Windows, _g.extension_ downloads addons compiled for exactly the GRASS
version in use, so a release has no addons on Windows until the CI of the
addons repo builds them for its tag. Do the following for each release which
has binaries for Windows (for a release candidate only if its binaries are
distributed):

1. After the tag is created, add it to the `grass-ref` list in
   [ci-windows.yml](https://github.com/OSGeo/grass-addons/blob/grass8/.github/workflows/ci-windows.yml)
   in the addons repo, e.g., `"8.5.1"` next to `"8.5.0"`. For a final release,
   also put it in the `grass-version` list, which is for GRASS from conda-forge.
2. After that change is merged, start the _Build and test on Windows_ workflow
   manually on the `grass8` branch, or wait for the nightly build. Only these
   two publish the addons, builds for pushes and pull requests do not.
   Avoid merging other changes of workflow files until the build is finished,
   because publishing can then fail. If it does, start the workflow again.
   The addons for the conda package are built by the first nightly or manually
   started build after the release is on conda-forge.
3. Check that the addons are on the server. The cronjob there takes a new
   build within a few hours:

   ```bash
   curl -I "https://grass.osgeo.org/addons/grass8/binaries/osgeo4w-x86_64/$VERSION/build-info.txt"
   ```

Keep the latest final release and its predecessor in the list, plus the current
release candidate if there is one. Remove everything else, e.g., when adding
8.5.2, remove 8.5.0, and when adding 8.6.0, remove 8.6.0RC2 and keep 8.5.2.
Each version in the list adds a Windows build to every pull request in the
addons repo. Addons of a removed version stay on the server, but are no longer
updated.

Nothing needs to be done for a new release branch: `main` is always built and
its addons are published under the new development version (e.g., 8.7.0dev).
On a major version change, review the workflow, which publishes only from the
`grass8` branch.

## Improve release description

For final releases only, go to [Zenodo](https://doi.org/10.5281/zenodo.5176030)
and get a Markdown badge for the release which Zenodo creates with a DOI
for the published release.

For all releases, click the Binder badge to get Binder to build. Use it to test
it and to cache the built image. Add more links to (or badges for) more notebooks
if there are any which show well specific features added or updated in the release.

## Create various entries for the new release

### Cron jobs

For major and minor releases, switch the
[cronjobs](https://github.com/OSGeo/grass-addons/tree/grass8/utils/cronjobs_osgeo_lxd/)
on grass.osgeo.org: the stable jobs to the new release branch and the preview
jobs to the next version. Prepare the change as a PR in the addons repo before
the tag is created, because main gets the next version immediately after the
tag. Until the change is deployed, the manual of main is published as
the manual of the release:

1. Wait for a successful documentation workflow run for the new release
   branch and for main with the next version. The manual script takes the
   latest successful run for a branch name, so check the commit of the run.
2. On the server, clone the new release branch into `~/src/`.
3. Merge the PR and copy the scripts to `~/cronjobs/`.
4. Run `fetch_unpack_manual_GHA.sh` and check the manuals of both versions
   and the `grass-stable` and `grass-devel` redirects, e.g.:

   ```bash
   curl -I "https://grass.osgeo.org/grass86/manuals/index.html"
   ```

5. Load the job list with `crontab cron_job_list_grass`.

Do steps 3 and 4 together. The preview jobs publish into the directory of the
next version, which is empty until the manual script runs.

### Update Hugo web site

Update website only for final releases (not release candidates). Submit the changes
in a single PR.

Software pages:

- Linux: <https://github.com/OSGeo/grass-website/blob/master/content/download/linux.en.md>
- Windows: <https://github.com/OSGeo/grass-website/blob/master/content/download/windows.en.md>
- Mac: <https://github.com/OSGeo/grass-website/blob/master/content/download/mac.en.md>
- Releases: <https://github.com/OSGeo/grass-website/blob/master/content/about/history/releases.md>
- Website variables: <https://github.com/OSGeo/grass-website/blob/master/data/grass.json>

Write announcement and publish it:

- News section: <https://github.com/OSGeo/grass-website/tree/master/content/news>

### GRASS Wiki

For final releases (not release candidates), update the last version
on the main page:

- Wiki: <https://grasswiki.osgeo.org/wiki/GRASS-Wiki>

- For major release only:
  - {{cmd|xxxx}} macro: <https://grasswiki.osgeo.org/wiki/Template:Cmd>

### Trac wiki

For all releases:

- Add link to GitHub release page to <https://trac.osgeo.org/grass/wiki/Release>

For major and minor releases:

- Add trac Wiki Macro definitions for manual pages G8X:modulename
  - Edit: <https://trac.osgeo.org/grass/wiki/InterMapTxt>

## WinGRASS notes

For new branches and final releases (see additional instructions in the repo):

- Go to <https://github.com/landam/wingrass-maintenance-scripts/>
- Update grass_packager_release.bat, eg.

```bash
     set MAJOR=8
     set MINOR=4
     set PATCH=0RC1
```

Addons for Windows are no longer built there, see _Addons for Windows_ above.

### Update grass.osgeo.org

These updates are for final releases only.

Update version:

- <https://github.com/OSGeo/grass-website/blob/master/data/grass.json>

Add release article to news section:

- <https://github.com/OSGeo/grass-website/tree/master/content/news>

Add release to history page:

- <https://github.com/OSGeo/grass-website/blob/master/content/about/history/releases.md>

### Other notes

- <https://trac.osgeo.org/grass/wiki/BuildHints>
  - <https://trac.osgeo.org/grass/wiki/DebianUbuntuPackaging>
  - <https://trac.osgeo.org/grass/wiki/CompileOnWindows>

## Tell others about release

- If release candidate (just a short invitation to test it):
  - [GRASS developer community on Discourse](https://discourse.osgeo.org/c/grass/developer/61)
  - [GRASS user community on Discourse](https://discourse.osgeo.org/c/grass/grass-user/70)

If final release, send out an announcement (press release)
which is a shortened version of release description and website news item.
Note: Do not use relative links.

- Our main mailing list and forums:
  - <https://lists.osgeo.org/mailman/listinfo/grass-announce> | <grass-announce@lists.osgeo.org>
    (ask a development coordinator to be added)
  - [GRASS developer community on Discourse](https://discourse.osgeo.org/c/grass/developer/61)
  - [GRASS user community on Discourse](https://discourse.osgeo.org/c/grass/grass-user/70)
- OSGeo.org: <news_item@osgeo.org>, <info@osgeo.org>
  (send an email, then it will be approved)

Via web and social media:

- See: <https://grass.osgeo.org/wiki/Contact_Databases>
