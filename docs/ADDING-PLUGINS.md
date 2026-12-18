# Plugin onboarding and release standard

Every new plugin needs a source repository, an immutable release archive, a source
feed, an entry in `sources.json`, and an explicit entry in `release-policies.json`.
An unregistered plugin is rejected by central feed validation. Existing
`source-managed` entries are retained for established plugin release pipelines;
new maintained forks should follow the automatic routine-update contract below.

## Routine updates

Classify the complete upstream change with a conservative allow-list. Any changes
to fork customizations, dependencies, configuration, native activation code,
publishing, automation or unknown areas require manual review. Test the proposed
merge, verify both branch tips, and merge only the exact tested commit. Preserve
upstream ancestry and never force-push the default branch.

After a routine merge, explicitly dispatch the source release workflow with the
source, original base and upstream commit IDs. Bot pushes alone do not start
ordinary push workflows. Re-check eligibility in the release workflow. Keep a
machine-readable receipt on the merged PR and retry missed dispatches on the next
scheduled run. Sensitive/manual merges do not automatically queue releases.

## Shared publishing actions

Use the actions from a reviewed commit of this repository. ExpandedHotbars is the
working implementation to follow, including recovery of failed publication.

1. Check out the exact merged source and initialise pinned submodules.
2. Call `kaldigo/DalamudPlugins/.github/actions/plan-release` with `internal-name`,
   `minimum-version` and `source-commit`. An optional `tag` supports reviewed manual
   releases. Supply the source repository's token through `GH_TOKEN`.
3. Build with the returned four-part `version`, including the actual DLL assembly
   version. This revision is independent of the upstream project's version field.
4. Run plugin-specific regression checks, configuration compatibility checks,
   merge-policy tests and release packaging checks. Native game/UI acceptance
   testing must remain explicit where it cannot run in CI.
5. Package into `artifacts/<InternalName>.zip`, plus `artifacts/pluginmaster.json`
   containing exactly one entry and `artifacts/SHA256SUMS.txt` containing the ZIP
   checksum. The archive must include the matching DLL/manifest, runtime
   dependencies, icons and required license notices. Feed URLs must use the planned
   immutable GitHub release tag and archive name.
6. Call `kaldigo/DalamudPlugins/.github/actions/publish-release` with the source
   `default-branch`. It validates the package, creates/verifies the exact tag,
   uploads to a draft, checks uploaded asset digests, publishes the preview, and
   updates only the source feed. It never force-pushes or replaces published assets.
7. If planning returns `skip=true`, skip the build and packaging but still call
   the publisher: it verifies the existing release and repairs a missed feed update.

Serialise source releases with one concurrency group. Release jobs require only
source `contents: write`; dispatching the workflow requires source `actions: write`.
No cross-repository personal access token is required. The central feed refresh
reads public source feeds and verifies new automatically released archives and
checksums before advertising them. It rejects version downgrades.

The shared publisher defaults to development-preview distribution. Its optional
`prerelease: false` input publishes a stable GitHub release after explicit owner
authorization; consumers must pin the reviewed action version.
Promoting a plugin to a stable channel is an explicit reviewed publishing change.
Enabling automatic publication for a new plugin also requires a reviewed source
workflow; adding a feed entry by itself does not authorise arbitrary source builds.

## Owned source releases

`reviewed-source-release` is explicitly enabled for Accord and Aetherworks. Updates committed to their main branches run the same exact-source build, regression, package, checksum and immutable-release checks. They do not merge external upstream changes automatically. Wrath Combo uses `routine-auto-release` for untouched upstream documentation only; rotation, configuration, dependencies and native hooks require review. Human-reviewed main updates publish through its source workflow. Both policies receive central archive verification before feed replacement.

## Native opt-in testing channels

`testing-sources.json` registers verified immutable candidates. `sync_feed.py` overlays them into the same main feed entry using `TestingAssemblyVersion`, `TestingDalamudApiLevel` and `DownloadLinkTesting`. Stable source feeds remain independent. Missing/invalid candidates do not block stable refreshes.

RotationSolver has an explicitly approved `testing-only` policy and no stable source. It is advertised with `IsTestingExclusive: true` and its existing identity, only after verifying the fork's testing archive. Its upstream project/icon metadata is retained; download links must point to the fork. This does not enable automatic upstream merging or stable publication for RSR.

XivSyncManager is an explicitly approved testing-only maintained fork. Its testing
branch uses the reviewed shared release actions and conservative routine-documentation
merges. The central registration follows its public source feed only after verifying
the exact immutable release manifest, archive, and checksum; candidates never downgrade.
Its v-prefixed pluginmaster.json release assets remain testing-exclusive. No stable
source or stable promotion is authorized. Other integrations and conflicting updates
remain manual review items in the fork, not upstream contribution PRs.

AetherSync is an owner-approved stable rebrand of LightlessClient. The owner
explicitly promoted its distribution on 2026-12-05 and authorized automatic
upstream stable source and dependency updates,
rather than the default documentation-only merge policy. Its workflow preserves
upstream history and the wire API, generates the isolated client identity, tests
transformation boundaries, and uses pinned shared immutable release actions. Merge
conflicts, changed transformation contexts or failed builds stop publication. This
exception applies only to kaldigo/AetherSync. Central registration follows its
verified immutable v-prefixed stable source releases through `sources.json`.
Its feed and packaged manifest must both permit normal installation. Automatic
upstream updates remain authorized and continue in the stable channel. The
internal source branch remains named `testing`; installation does not require
Dalamud testing mode. XivSyncManager remains testing-only.
Native in-game coexistence acceptance remains explicit and cannot be proven by CI.


HUDManagerFork is an owner-approved internal-ID exception (2026-12-18). Dalamud
filters custom feeds using the official HUDManager ID, so the fork's DLL,
manifest and archive use HUDManagerFork while its visible HUD Manager name,
/hudman commands, public namespaces and settings format remain upstream-compatible.
First load copies official settings into the independent HUDManagerFork.json;
subsequent loads preserve the fork's own settings. The original is untouched.
Central registration replaces the blocked HUDManager entry, follows the verified
kaldigo/HUDManager source feed and retains its checked routine-preview release
policy. Existing immutable releases are preserved. This exception does not
rename other plugins or promote a testing-only candidate to stable.
