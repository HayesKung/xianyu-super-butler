@echo off
rem ASCII-only comments for Windows cmd compatibility.
rem Launch an isolated Chrome profile with CDP port 9222 for first manual Xianyu login.
rem Run once, scan the QR code on goofish.com, then keep this Chrome window open.
set "ROOT=%~dp0..\.."
set "PROFILE=%ROOT%\data\watcher_chrome"
if not exist "%PROFILE%" mkdir "%PROFILE%"
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%PROFILE%" --no-first-run --no-default-browser-check "https://www.goofish.com/im"
