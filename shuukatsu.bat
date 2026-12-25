@echo off
rem Mo app bang mot cu dup. Trong PowerShell phai go: .\shuukatsu.bat
cd /d "%~dp0"
where uv >nul 2>&1 || goto nouv
if not exist ".venv\Scripts\pythonw.exe" goto first
echo Dang mo app shuukatsu...
rem --locked: chi cai dung ban ghi trong uv.lock, khong tu doi phien ban
rem Moi truong da du thi uv sync chi mat vai phan tram giay. Khong co mang ma khong thieu gi thi van qua
uv sync -q --locked && goto run
goto check
:first
echo First start: downloading Python and libraries, this can take a few minutes.
echo Lan dau chay: dang tai Python va thu vien, co the mat vai phut...
uv sync --locked && goto run
goto broken
:nouv
if not exist ".venv\Scripts\pythonw.exe" goto needuv
:check
rem Khong co uv, hoac uv loi: thu xem moi truong dang co con dung duoc khong
".venv\Scripts\python.exe" -c "import shuukatsu.__main__" && goto run
:broken
echo.
echo The app could not start. Take a screenshot of this window to report it.
echo KHONG MO DUOC APP. Chup lai man hinh nay de tim loi.
pause
exit /b 1
:needuv
echo.
echo uv is not installed. Run this in PowerShell, then double-click this file again:
echo May nay chua co uv. Mo PowerShell, chay lenh sau, roi bam dup lai file nay:
echo     winget install --id=astral-sh.uv -e
pause
exit /b 1
:run
start "" ".venv\Scripts\pythonw.exe" -m shuukatsu.launch %*
