# Revision notebooks and scripts

The revised notebooks and Python runners retain the experimental logic. Workspace paths were made configurable in the revised notebooks and E10 runner; notebook outputs were cleared during portability preparation. E14R supersedes the earlier E14 implementation.

Activate the Python environment and set `EDT_WORKSPACE` to the prepared experimental workspace. Set `EDT_DATA_DIR` to the extracted source CSV directory. Restore the expected input graphs, metadata, SHACL shapes and runner files according to each notebook's input declarations. Some runners or notebooks expect files in the workspace root. Inspect those declarations before execution; the repository is not a standalone runnable distribution.

Use a separate workspace and output directory for reproduction tests. E10 has been rerun locally with seven archived CSV outputs matching byte-for-byte. Other revised experiments have not yet been retested after the portability changes. See the root README for the tested E10 command.
