# Filevoryn security policy

## Report a problem privately

If the repository offers **Security → Report a vulnerability**, use that private form. Otherwise, ask the maintainer for a private reporting channel without posting sensitive details. Include the affected commit, Windows and Python versions, expected behaviour and a minimal example using disposable files.

Keep real file paths, database copies, authentication keys, recovery codes and personal documents out of reports. Review screenshots for visible account names and unrelated windows.

## Trust assumptions

Register only files you already trust. Filevoryn detects differences from a local baseline. It cannot establish who changed a file, identify malware, prevent writes or recover an earlier version. Maintain independent backups.

The application authenticates baseline records with HMAC and protects the local key with Windows DPAPI. An attacker controlling the same Windows account or the application can undermine these checks. A valid older database can also contain outdated records. If authentication fails, investigate before registering anything again. Preserve the original files, database and key.

## Local data

| Location | Data and handling |
| --- | --- |
| `data/filevoryn.db` in the project | SQLite records include paths and fingerprints. Treat the database and recovery files as private. |
| `%LOCALAPPDATA%\Filevoryn\main` | Windows-protected authentication key. Losing access can prevent verification of existing records. |
| Optional activity history | Up to 200 unencrypted time and count summaries across folders. |
| Export destination | Unencrypted CSV totals. Deleting history leaves previously exported files in place. |

Avoid sharing the entire working directory. A Git ignore rule cannot protect files copied into a ZIP manually.

## Coverage limits

Linked and protected paths may be excluded. A file can change after a check completes. Review skipped entries and scan errors individually. Folder monitoring can miss activity between polls. Use content verification for decisions about a registered file.

## Dashboard artwork

The dashboard loads bundled PNGs with Tkinter. File verification hashes bytes without decoding the selected file as an image.

Earlier builds used Pillow 13.0.0, affected by [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The dashboard no longer imports Pillow. Use a fresh virtual environment when upgrading because installing the current requirements does not remove old packages. Reassess exposure before adding previews or image processing.
