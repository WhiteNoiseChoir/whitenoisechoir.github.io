# Storage separation QA snapshot — NOT DEPLOYABLE

Source branch: private-studio
Source commit: 0929394b2122ad8b606ca10a963455f9d09a1136

This isolated candidate intentionally excludes legacy MP3/TS/M3U8 files in audio/ and signature/, GitHub Actions workflow definitions, and the custom domain CNAME. All other source blobs are preserved at their original paths. The source commit retains all excluded files. No production routing, media URLs or behavior have been changed or certified. Do not merge, publish Pages, or deploy this snapshot until R2 object verification, independent fallback replacement, reference audit, workflow reconfiguration, and browser/runtime QA are complete. This does not reclaim shared Git history storage.
