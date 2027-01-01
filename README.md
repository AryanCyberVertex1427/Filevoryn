# Filevoryn

**Local file integrity checks for Windows 11**

Filevoryn answers a specific question. Does a file still match the copy you trusted when you registered it? It saves a SHA-256 fingerprint and authenticates the stored record before comparing it with the current file.

Use **Verify folder** to check file contents. Use **Monitor folder** to notice activity while you work. Monitoring checks metadata every three seconds and can miss brief changes or edits that preserve metadata.

![Filevoryn dashboard with local storage connected and no file selected](assets/gallery/dashboard.webp)

[Run from source](#run-from-source) · [Try a two-file check](#try-a-two-file-check) · [Security policy](SECURITY.md)

## See the results

Select a screenshot to view it at full size. These examples use disposable test files.

| Matching fingerprint | Changed fingerprint |
| --- | --- |
| [![Unchanged file with matching SHA-256 values](assets/gallery/unchanged.webp)](assets/gallery/unchanged.webp) | [![Modified file with differing SHA-256 values](assets/gallery/modified.webp)](assets/gallery/modified.webp) |
| **Folder verification** | **Folder monitoring** |
| [![Two unchanged files and one modified file](assets/gallery/folder.webp)](assets/gallery/folder.webp) | [![Monitor showing a new file and its subsequent edit](assets/gallery/monitor.webp)](assets/gallery/monitor.webp) |

A modified file can still show **Baseline authentication • Verified**. That label refers to the saved record. The **Modified** result means the current bytes differ from that record.

## Run from source

The development environment used Windows 11 and Python 3.15.2 with Tk support. Start in a writable, private copy of the project. Review the [security notes and Pillow advisory](SECURITY.md) before installing.

Run these commands in PowerShell from the folder containing `main.py`. Package installation requires access to a package index.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe main.py
```

For later launches, run only the last command.

## Try a two-file check

1. Create a separate test folder with two disposable text files. Save different text in each.
2. Choose **Select → Register folder** and confirm the folder. Registration records the versions you trust.
3. Edit one file and save it. Leave the other untouched.
4. Choose **Select → Verify folder** and select the same folder. Expect one **Modified** and one **Unchanged** result.

| Result | What to do |
| --- | --- |
| Unchanged | The bytes match the registered fingerprint. The original file could still have been unsafe. |
| Modified | Investigate the change and compare with a trusted backup. |
| Not Registered | No baseline exists for this path. Check the source before registering. |
| Already Registered | Registration kept the existing baseline. Use Verify to check the file. |
| Missing or skipped | Check the path, permissions and scan limits before drawing conclusions. |

For one file, choose **Select single file**, then **Register file** or **Verify integrity**. The **Register files** and **Verify files** options accept multiple selections. Folder scans recurse into subfolders. Batches have a 1,000-entry limit and an interrupted registration can leave some files registered.

## Monitoring and reports

The monitor keeps up to 200 recent events in memory. A rename can appear as **No longer seen** followed by **Added**. A disappearance alone does not establish deletion.

**History → Save this session** enables local summaries for the current monitoring session. Stopping monitoring ends recording. Saved summaries remain until removed or displaced by newer entries. **Export CSV** writes aggregate counts. Keep exports in a private folder outside the project and Git repositories.

## Development checks

From the project root, run the test suite and inspect the Git index and current branch history.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tools/review_release.py --history
```

The release check looks for selected indicators. Review artwork, commit metadata, documentation and screenshots manually before sharing. Other refs and untracked files are outside this scan.
