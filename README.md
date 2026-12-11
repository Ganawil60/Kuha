# Kuha

Paste. Pick. Download. A video and audio downloader for Windows 10 and 11, written in Python.

- Formats: MP4 (Best to 360p), MP3 (128 to 320 kbps), M4A
- Links: YouTube, Facebook, X, Instagram
- Images page: list the photos in an Instagram post and save the ones you pick
- Saves to `Downloads\Kuha` (This PC > Downloads), sorted into `Videos`, `Music` (MP3 and M4A) and `Images` folders. You can change the main folder.
- Preview before downloading (thumbnail, title, uploader, length) in a resizable right pane
- Download queue with progress, cancel and retry
- Optional title tags and cover art
- Never overwrites a file you already have

## Build the .exe

1. Install Python 3.11 or newer (64-bit) from https://www.python.org/downloads/ and tick **Add python.exe to PATH**.
2. Unzip the project and double-click `build.bat`. It needs internet and takes several minutes.
3. Your app is `dist\Kuha.exe`. FFmpeg and Deno are packed inside, so the PC that runs it needs nothing else. The file is large because of them.

## How to use

1. Paste a link and click **Preview** (or press Enter). Nothing is downloaded yet.
2. Check the video on the right. Drag the divider to resize the two sides.
3. Choose the format and quality, then click **Download** in the preview pane.

**Open in browser** lets you watch the video first.

## Stories and photos

1. Open **Stories & photos** at the top.
2. Choose a Sign-in option. Stories always need one.
3. Paste a link and click **Get items**. Kuha lists every photo and video it finds (videos show a play icon).
4. Click the ones you want (or **Select all**), then **Download selected**.

Photos are saved in `Images` and videos in `Videos`, inside your Kuha folder.

Works with: an Instagram post, a user's current story (`instagram.com/stories/name/`), one story, highlights, and Facebook stories. Stories expire after 24 hours. Profiles are not supported.

**Facebook stories (experimental):** paste a `facebook.com/stories/...` link. Kuha reads the story page itself, because no download engine supports it. It needs a sign-in for friends' stories and may stop working when Facebook changes its page. If it fails, click **Copy error** and share the report.

## The installer

`build.bat` also makes `dist\KuhaSetup.exe`. If Inno Setup is missing, it installs it for you with winget (Windows 10/11 App Installer). If that fails, install [Inno Setup 6](https://jrsoftware.org/isdl.php) and run `build.bat` again.

`KuhaSetup.exe` is a normal setup wizard: installs Kuha for the current user (no admin needed), adds a Start menu entry, an optional desktop shortcut, and an uninstaller. Settings and downloads are kept when you uninstall. Windows SmartScreen may warn because the installer is not code-signed.

### Build it online with GitHub (no Python on your PC)

Push this folder to GitHub, open **Actions > Build Windows installer > Run workflow**, then download `KuhaSetup` from the finished run. Pushing a tag such as `v1.1.0` also attaches it to a Release.

## Run from source

    py -m pip install -r requirements.txt
    py kuha.py

The first download from source fetches FFmpeg once.

## If downloads stop working

Sites change often and the downloader engine (yt-dlp) is updated to keep up.
Run `build.bat` again: it installs the latest version and rebuilds the app.

## Reporting a failure

Right after something fails, click **Copy error** at the top and paste the report where you ask for help. Link tokens and your user folder name are removed, but read it before posting it publicly: it includes the post link. The log is at `%APPDATA%\Kuha\error.log`.

`build.bat` installs the nightly version of yt-dlp, which gets site fixes sooner but is less tested than the stable one.

## Sign-in (private or restricted posts)

Instagram and Facebook often refuse requests without a sign-in.

- **Firefox:** sign in to the site in Firefox, then pick Firefox under Sign-in.
- **Chrome, Edge, Brave:** Windows often blocks apps from reading their cookies. Try Firefox or a cookies.txt file instead.
- **cookies.txt file:** a cookie export in Netscape format.

A cookies file works like your password. Never share it or upload it to GitHub.
Heavy downloading while signed in can get an account restricted.

## Limits

- Single videos only, no YouTube playlists. A post with several videos saves all of them.
- Above 1080p, a video may use a codec that older Windows players cannot open. Use VLC.
- Choosing 320 kbps cannot make audio better than the source.
- DRM-protected content is not supported.
- The .exe is not code-signed, so Windows SmartScreen may warn on first run.

## Fair use

Download only videos you own or have permission to save. Each site's terms of service still apply.

## License note before publishing

gallery-dl is licensed GPL-2.0-only. If you share the `.exe` with it packed inside, you must follow the GPL, including making the source code available under compatible terms. Check the licenses of all bundled parts before publishing a release.

## Credits

yt-dlp, gallery-dl, FFmpeg, Deno, CustomTkinter. Geist fonts under the SIL Open Font License (see `assets/fonts`).
The interface is inspired by Vercel's design language. This project is not affiliated with Vercel.
