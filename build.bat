@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "VENV=.venv-accountpro"
set "ACCOUNT_PY=%VENV%\Scripts\python.exe"
set PYTHONNOUSERSITE=1

if exist "%ACCOUNT_PY%" goto dependencies
py -3.12 -m venv "%VENV%"
if not errorlevel 1 goto dependencies
where uv >nul 2>&1
if errorlevel 1 goto missingpython
uv venv --python 3.12 --seed "%VENV%"
if errorlevel 1 goto failed

:dependencies
"%ACCOUNT_PY%" -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))"
if errorlevel 1 goto missingpython
"%ACCOUNT_PY%" -m pip --version >nul 2>&1
if not errorlevel 1 goto install
"%ACCOUNT_PY%" -m ensurepip --upgrade
if errorlevel 1 goto failed

:install
"%ACCOUNT_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

"%ACCOUNT_PY%" -m pytest -q -p no:cacheprovider
if errorlevel 1 goto failed
"%ACCOUNT_PY%" -m PyInstaller --noconfirm --clean AccountPro.spec
if errorlevel 1 goto failed
if not exist "dist\AccountPro.exe" goto failed
for %%I in ("dist\AccountPro.exe") do echo Built %%~fI
popd
exit /b 0

:missingpython
echo Python 3.12 is required to build AccountPro. Install it or make it available through uv.
:failed
echo AccountPro build failed.
popd
exit /b 1
