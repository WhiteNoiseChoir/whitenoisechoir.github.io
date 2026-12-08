# Storage separation QA snapshot — NOT DEPLOYABLE

Source branch: main
Source commit: 9c6f4b69a59a21a72f540bf361804913f57e249a

This isolated candidate intentionally excludes legacy MP3/TS/M3U8 files in audio/ and signature/, GitHub Actions workflow definitions, and the custom domain CNAME. All other source blobs are preserved at their original paths. The source commit retains all excluded files. No production routing, media URLs or behavior have been changed or certified. Do not merge, publish Pages, or deploy this snapshot until R2 object verification, independent fallback replacement, reference audit, workflow reconfiguration, and browser/runtime QA are complete. This does not reclaim shared Git history storage.
