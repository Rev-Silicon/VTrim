# results/

Run directories are created here by `vtrim run` as `results/<EXX>-<UTC>-<id>/`. They are git-ignored.

To keep a selected reference manifest in version control, force-add it (`git add -f results/<run>/manifest.json`) and mention it in the PR. Attach large bundles to a GitHub Release with their SHA-256 hashes.
